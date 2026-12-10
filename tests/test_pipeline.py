import json

import numpy as np
import pandas as pd
import pytest

from nids import schema
from nids.data import downcast, normalize_labels, split_xy
from nids.detector import Bundle, Detector, load_bundle, save_bundle, validate_record
from nids.metrics import evaluate
from nids.models import build_pipeline, score
from nids.split import drop_duplicates, make_split, overlap_report, row_hash, subsample
from nids.threshold import pick_threshold
from synthetic import make_netflow

FEATS = list(schema.COMMON_FEATURES)


def _df(**kw):
    return downcast(normalize_labels(make_netflow(**kw)))


# --- split -----------------------------------------------------------------------------

def test_split_is_disjoint_complete_stratified_and_deterministic():
    df = _df(n=3_000, n_dup=0)
    _, y, fam = split_xy(df, FEATS)
    s1, s2 = make_split(fam, seed=7), make_split(fam, seed=7)
    allidx = np.concatenate([s1["train"], s1["val"], s1["test"]])
    assert len(allidx) == len(df) == len(np.unique(allidx))
    for k in s1:
        assert np.array_equal(s1[k], s2[k])
    rates = [y[s1[k]].mean() for k in ("train", "val", "test")]
    assert max(rates) - min(rates) < 0.02
    assert abs(len(s1["train"]) / len(df) - 0.6) < 0.01


def test_drop_duplicates_keeps_label_conflicts_and_counts():
    df = _df(n=1_000, n_dup=50)
    out, info = drop_duplicates(df, FEATS)
    assert info["n_dropped"] == 49  # 50 copies, one of them has a flipped label
    assert info["n_after"] == len(out) and out["count"].sum() == len(df)
    assert (out["count"] == 2).sum() == 49


def test_group_split_never_shares_a_feature_vector():
    df = _df(n=3_000, n_dup=0)
    df = pd.concat([df, df.iloc[:300]], ignore_index=True)  # 300 vectors appear twice
    _, y, fam = split_xy(df, FEATS)
    h = row_hash(df, FEATS)
    sp = make_split(fam, seed=1, groups=h)
    assert overlap_report(sp, h) == {"val": 0.0, "test": 0.0}
    assert sum(len(v) for v in sp.values()) == len(df)
    assert abs(len(sp["train"]) / len(df) - 0.6) < 0.02


def test_weighted_metrics_equal_expanded_rows():
    y = np.array([0, 1, 1, 0]); s = np.array([0.9, 0.8, 0.1, 0.2]); w = np.array([3, 2, 1, 4])
    fam = np.array(["Benign", "DoS", "DoS", "Benign"])
    mw = evaluate(y, s, 0.5, fam, w)
    me = evaluate(np.repeat(y, w), np.repeat(s, w), 0.5, np.repeat(fam, w))
    for k in ("confusion", "precision", "recall", "fpr", "attack_rate", "per_family_recall"):
        assert mw[k] == me[k]
    assert mw["ap"] == pytest.approx(me["ap"]) and mw["n"] == 10


def test_subsample_preserves_rates():
    df = _df(n=5_000, n_dup=0)
    _, y, fam = split_xy(df, FEATS)
    idx = np.arange(len(df))
    sub = subsample(idx, fam, 1_000, seed=0)
    assert len(sub) == 1_000 and abs(y[sub].mean() - y.mean()) < 0.01
    assert np.array_equal(sub, subsample(idx, fam, 1_000, seed=0))


# --- threshold -------------------------------------------------------------------------

def test_threshold_respects_target_fpr_and_maximises_recall():
    rng = np.random.default_rng(0)
    y = np.r_[np.zeros(1000), np.ones(200)].astype(int)
    s = np.r_[rng.random(1000) * 0.7, 0.3 + rng.random(200) * 0.7]
    r = pick_threshold(y, s, 0.05)
    assert r.val_fpr <= 0.05
    neg = s[y == 0]
    below = neg[neg < r.threshold].max()  # lowering t to the next benign score breaks FPR
    assert (neg >= below).mean() > 0.05
    assert not np.any((s > below) & (s < r.threshold))  # same alert set as nextafter
    assert r.val_recall == pytest.approx((s[y == 1] >= r.threshold).mean())


def test_threshold_with_ties():
    y = np.array([0] * 10 + [1] * 5)
    s = np.array([0.9] * 3 + [0.1] * 7 + [0.9] * 5)
    r = pick_threshold(y, s, 0.2)  # 2 FP allowed, but 3 benign tie at 0.9
    assert r.val_fpr == 0.0 and r.threshold > 0.9 and r.val_recall == 0.0
    r = pick_threshold(y, s, 0.3)  # 3 FP allowed
    assert r.val_fpr == pytest.approx(0.3) and r.val_recall == 1.0


# --- metrics ---------------------------------------------------------------------------

def test_evaluate_confusion_and_per_family():
    y = np.array([0, 0, 1, 1, 1, 0])
    s = np.array([0.1, 0.8, 0.9, 0.2, 0.7, 0.3])
    fam = np.array(["Benign", "Benign", "DoS", "DoS", "Exploits", "Benign"])
    m = evaluate(y, s, 0.5, fam)
    assert m["confusion"] == {"TN": 2, "FP": 1, "FN": 1, "TP": 2}
    assert m["precision"] == pytest.approx(2 / 3) and m["recall"] == pytest.approx(2 / 3)
    assert m["fpr"] == pytest.approx(1 / 3) and m["attack_rate"] == 0.5
    assert m["per_family_recall"]["DoS"] == {"n": 2, "detected": 1, "recall": 0.5}
    assert "Benign" not in m["per_family_recall"]
    assert evaluate(np.zeros(3), np.zeros(3), 0.5)["precision"] is None


# --- models + detector -----------------------------------------------------------------

@pytest.mark.parametrize("kind", ["lr", "rf"])
def test_pipeline_learns_and_handles_inf(kind):
    df = _df(n=3_000, n_dup=0, n_inf=20)
    X, y, fam = split_xy(df, FEATS)
    sp = make_split(fam, seed=0)
    pipe = build_pipeline(kind, seed=0, **({"n_estimators": 20} if kind == "rf" else {}))
    pipe.fit(X.to_numpy()[sp["train"]], y[sp["train"]])
    s = score(pipe, X.to_numpy()[sp["test"]])
    assert np.isfinite(s).all()
    assert evaluate(y[sp["test"]], s, 0.5)["roc_auc"] > 0.8


def _bundle(tmp_path):
    df = _df(n=2_000, n_dup=0)
    X, y, fam = split_xy(df, FEATS)
    pipe = build_pipeline("lr", seed=0).fit(X.to_numpy(), y)
    thr = pick_threshold(y, score(pipe, X.to_numpy()), 0.05)
    b = Bundle(pipeline=pipe, threshold=thr.threshold, features=FEATS, model_kind="lr",
               model_version="test-lr", target_fpr=0.05, info={"source": "synthetic"})
    save_bundle(b, tmp_path / "bundle")
    return load_bundle(tmp_path / "bundle"), df


def test_bundle_roundtrip_and_tamper_detection(tmp_path):
    b, _ = _bundle(tmp_path)
    assert b.schema_hash == schema.feature_hash(FEATS)
    manifest = json.loads((tmp_path / "bundle" / "manifest.json").read_text())
    manifest["features"] = manifest["features"][::-1]
    (tmp_path / "bundle" / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(ValueError):
        load_bundle(tmp_path / "bundle")


def test_validate_record_rules():
    rec = {f: 1 for f in FEATS}
    assert validate_record(rec, FEATS).ok
    bad = dict(rec, IN_BYTES=-1, OUT_BYTES="abc", IN_PKTS=float("inf"), PROTOCOL=True)
    del bad["DURATION_IN"]
    res = validate_record(bad, FEATS)
    assert not res.ok and len(res.errors) == 4  # inf is passed on to the imputer
    inf_only = validate_record(dict(rec, IN_PKTS=float("inf")), FEATS)
    assert inf_only.ok and inf_only.n_nonfinite == 1
    assert validate_record(dict(rec, IN_BYTES="12"), FEATS).vector[FEATS.index("IN_BYTES")] == 12


def test_detector_matches_batch_scores_and_logs(tmp_path):
    b, df = _bundle(tmp_path)
    recs = df.head(200).to_dict("records")
    recs.append({"IN_BYTES": "garbage"})
    with Detector(b, tmp_path / "alerts.jsonl", tmp_path / "rejects.jsonl") as det:
        alerts = [det.process(r, str(i)) for i, r in enumerate(recs)]
    batch = score(b.pipeline, df.head(200)[FEATS].to_numpy())
    expected = int((batch >= b.threshold).sum())
    assert det.counters == {"processed": 201, "valid": 200, "rejected": 1, "alerts": expected,
                            "nonfinite_values": 5}
    lines = (tmp_path / "alerts.jsonl").read_text().splitlines()
    assert len(lines) == expected
    a = json.loads(lines[0])
    assert {"score", "threshold", "model_version", "schema_hash", "meta"} <= set(a)
    assert "IPV4_SRC_ADDR" in a["meta"] and a["score"] >= a["threshold"]
    first = next(x for x in alerts if x is not None)
    assert first.score == pytest.approx(batch[int(first.record_id)])
