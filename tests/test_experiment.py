import numpy as np
import pandas as pd
import pytest

from nids import schema
from nids.data import downcast, normalize_labels
from nids.experiment import (evaluate_units, pipeline_fingerprint, prepare_dataset,
                             threshold_sweep)
from nids.metrics import evaluate
from nids.models import build_pipeline
from nids.threshold import pick_threshold
from synthetic import make_netflow

FEATS = list(schema.COMMON_FEATURES)


# --- volume-weighted threshold --------------------------------------------------------

def test_weighted_threshold_equals_threshold_on_expanded_rows():
    rng = np.random.default_rng(3)
    y = (rng.random(400) < 0.3).astype(int)
    s = np.round(np.where(y == 1, 0.3 + 0.7 * rng.random(400), 0.8 * rng.random(400)), 2)
    w = rng.integers(1, 20, 400)
    for target in (0.01, 0.05, 0.2):
        rw = pick_threshold(y, s, target, weights=w)
        re = pick_threshold(np.repeat(y, w), np.repeat(s, w), target)
        assert (s >= rw.threshold).tolist() == (s >= re.threshold).tolist()
        assert rw.val_fpr == pytest.approx(re.val_fpr) and rw.val_fpr <= target
        assert rw.val_recall == pytest.approx(re.val_recall)
        assert rw.weighting == "volume" and rw.w_val_neg == int(w[y == 0].sum())


def test_unit_weights_reproduce_unweighted_threshold():
    rng = np.random.default_rng(0)
    y = np.r_[np.zeros(1000), np.ones(200)].astype(int)
    s = np.r_[rng.random(1000) * 0.7, 0.3 + rng.random(200) * 0.7]
    for target in (0.01, 0.05):
        a = pick_threshold(y, s, target)
        b = pick_threshold(y, s, target, weights=np.ones(len(y)))
        assert a.threshold == b.threshold and a.val_fpr == b.val_fpr
        assert a.weighting == "unique" and b.weighting == "volume"


def test_heavy_benign_vector_forces_threshold_above_it():
    # one benign vector carries 90% of benign traffic: volume FPR <= 5% must exclude it,
    # although it is only 1 of 11 unique benign vectors (unique FPR would allow it at 10%).
    y = np.array([0] * 11 + [1] * 3)
    s = np.array([0.9] + [0.1] * 10 + [0.95, 0.9, 0.5])
    w = np.array([90] + [1] * 10 + [1, 1, 1])
    r = pick_threshold(y, s, 0.05, weights=w)
    assert r.threshold > 0.9 and r.val_fpr == 0.0
    assert pick_threshold(y, s, 0.10).threshold <= 0.9  # unique unit admits it


def test_bad_weights_rejected():
    with pytest.raises(ValueError):
        pick_threshold(np.array([0, 1]), np.array([0.1, 0.9]), 0.05, weights=np.array([1, 0]))


# --- helpers ---------------------------------------------------------------------------

def test_threshold_sweep_matches_evaluate():
    rng = np.random.default_rng(1)
    y = (rng.random(500) < 0.4).astype(int)
    s = rng.random(500)
    w = rng.integers(1, 9, 500)
    sw = threshold_sweep(y, s, w, extra_thresholds=[0.37])
    row = sw[sw["threshold"] == 0.37].iloc[0]
    m = evaluate(y, s, 0.37, weights=w)
    u = evaluate(y, s, 0.37)
    assert row["recall_vw"] == pytest.approx(m["recall"]) and row["fpr_vw"] == pytest.approx(m["fpr"])
    assert row["precision_vw"] == pytest.approx(m["precision"])
    assert row["recall_u"] == pytest.approx(u["recall"]) and row["fpr_u"] == pytest.approx(u["fpr"])
    assert sw["recall_vw"].is_monotonic_decreasing


def test_evaluate_units_and_conflict_share():
    y = np.array([0, 0, 1, 1]); s = np.array([0.9, 0.1, 0.8, 0.2]); w = np.array([5, 5, 1, 1])
    fam = np.array(["Benign", "Benign", "DoS", "DoS"]); conflict = np.array([1, 0, 1, 0], bool)
    out = evaluate_units(y, s, 0.5, fam, w, conflict)
    assert out["volume_weighted"]["fpr"] == 0.5 and out["unique_vectors"]["fpr"] == 0.5
    assert out["volume_weighted"]["n"] == 12 and out["unique_vectors"]["n"] == 4
    assert out["label_conflicting_vectors"]["volume_share_of_FP"] == 1.0


@pytest.mark.parametrize("kind", ["lr", "rf"])
def test_pipeline_fingerprint_detects_refit(kind):
    df = downcast(normalize_labels(make_netflow(n=600, n_dup=0)))
    X, y = df[FEATS].to_numpy(np.float32), df["Label"].to_numpy()
    params = {"n_estimators": 5} if kind == "rf" else {}
    pipe = build_pipeline(kind, 0, **params).fit(X, y)
    fp = pipeline_fingerprint(pipe)
    pipe.predict_proba(X)
    assert pipeline_fingerprint(pipe) == fp
    pipe.fit(X[:300], y[:300])
    assert pipeline_fingerprint(pipe) != fp


def test_prepare_dataset_keeps_ports_out_of_X(tmp_path):
    df = make_netflow(n=3_000, n_dup=200)
    df.to_parquet(tmp_path / "NF-UNSW-NB15-V2.parquet", index=False)
    P = prepare_dataset("NF-UNSW-NB15-v2", 0, (0.6, 0.2, 0.2), 10_000, tmp_path,
                        extra_cols=["L4_SRC_PORT", "L4_DST_PORT"], replay_n=50)
    assert P.X.shape == (len(P.y), len(FEATS)) and P.extra.shape == (len(P.y), 2)
    assert int(P.w.sum()) == 3_000 and P.info["feature_vector_overlap_with_train"] == {
        "val": 0.0, "test": 0.0}
    cons = P.info["extra_columns"]["volume_share_equal_to_representative"]
    assert set(cons) == {"L4_SRC_PORT", "L4_DST_PORT"}
    assert all(0 < v[k] <= 1 for v in cons.values() for k in ("all", "benign", "attack"))
    assert P.conflict.sum() == 2  # the synthetic label-conflicting pair
    assert len(P.replay) == 50 and "L4_DST_PORT" in P.replay.columns
    assert isinstance(P.replay, pd.DataFrame)
