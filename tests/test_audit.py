import json

import numpy as np
import pandas as pd

from nids import audit, schema
from nids.data import downcast, normalize_labels, split_xy
from nids.runinfo import to_jsonable
from synthetic import make_netflow


def _df(**kw):
    return downcast(normalize_labels(make_netflow(**kw)))


def test_schema_has_43_features_and_excludes_identifiers():
    assert len(schema.NETFLOW_V2_FEATURES) == 43
    for c in ("IPV4_SRC_ADDR", "IPV4_DST_ADDR", "L4_SRC_PORT", "L4_DST_PORT",
              schema.LABEL_COL, schema.FAMILY_COL):
        assert c not in schema.COMMON_FEATURES
    assert schema.feature_hash(["a", "b"]) != schema.feature_hash(["b", "a"])


def test_split_xy_keeps_family_out_of_X():
    df = _df()
    X, y, fam = split_xy(df, schema.COMMON_FEATURES)
    assert schema.FAMILY_COL not in X.columns and schema.LABEL_COL not in X.columns
    assert X.dtypes.eq(np.float32).all()
    assert set(np.unique(y)) <= {0, 1} and len(fam) == len(y)


def test_normalize_labels_rejects_non_binary():
    df = make_netflow(n=50, n_dup=0)
    df.loc[0, schema.LABEL_COL] = 2
    try:
        normalize_labels(df)
    except ValueError:
        return
    raise AssertionError("expected ValueError")


def test_column_profile_counts_inf():
    df = _df(n_inf=5, n_dup=0)
    prof = audit.column_profile(df, ["SRC_TO_DST_SECOND_BYTES", "IN_BYTES"])
    assert prof["SRC_TO_DST_SECOND_BYTES"]["n_inf"] == 5
    assert prof["IN_BYTES"]["n_inf"] == 0


def test_duplicates_and_label_conflict_detected():
    df = _df(n=1_000, n_dup=50)
    d = audit.duplicate_profile(df, list(schema.CANDIDATE_FEATURES))
    assert d["dup_features"] >= 50
    assert d["dup_features_and_labels"] >= 49
    assert d["label_conflict_vectors"] >= 1


def test_label_profile_consistency():
    df = _df(n=500, n_dup=0)
    lp = audit.label_profile(df)
    assert lp["inconsistent_label1_benign_family"] == 0
    assert lp["inconsistent_label0_attack_family"] == 0
    assert abs(lp["attack_rate"] - df[schema.LABEL_COL].mean()) < 1e-12


def test_order_profile_shuffled_vs_sorted():
    df = _df(n=2_000, n_dup=0)
    shuffled = audit.order_profile(df)["family_change_ratio"]
    ordered = audit.order_profile(df.sort_values(schema.FAMILY_COL))["family_change_ratio"]
    assert shuffled > 0.8 and ordered < 0.05


def test_univariate_auc_finds_signal_and_handles_inf_constant():
    df = _df(n=2_000, n_dup=0)
    df["CONST"] = 1.0
    auc = audit.univariate_auc(df[["IN_BYTES", "SRC_TO_DST_SECOND_BYTES", "CONST"]],
                               df[schema.LABEL_COL].to_numpy())
    assert auc["IN_BYTES"] > 0.8
    assert auc["CONST"] == 0.5
    assert 0.5 <= auc["SRC_TO_DST_SECOND_BYTES"] <= 1.0


def test_audit_and_alignment_are_json_serialisable():
    a, b = _df(n=800, seed=1), _df(n=900, seed=2, shift=30)
    feats = list(schema.CANDIDATE_FEATURES)
    ra = audit.audit_dataset(a, "A", feats, seed=0, auc_sample=500,
                             final_features=list(schema.COMMON_FEATURES))
    assert ra["duplicates_final_features"]["dup_features"] >= 50
    assert ra["largest_groups_final_features"][0]["rows"] >= 2
    assert "flow_duration_wraparound" in ra["artifact_checks"]
    rb = audit.audit_dataset(b, "B", feats, seed=0, auc_sample=500)
    dom = audit.domain_separability(a, b, feats, seed=0, drop_sets={"no_ttl": ["MIN_TTL"]},
                                    n_estimators=10)
    assert dom["rf"]["all"]["auc"] > 0.9  # shifted synthetic domains are separable
    assert "MIN_TTL" not in dom["rf"]["no_ttl"]["features"]
    cmp = audit.compare_distributions(ra["columns_profile"], rb["columns_profile"], feats)
    json.dumps(to_jsonable({"a": ra, "b": rb, "dom": dom, "cmp": cmp}), allow_nan=False)


def test_stratified_sample_covers_all_families():
    df = _df(n=2_000, n_dup=0)
    s = audit.stratified_family_sample(df, per_family=10, benign=20, seed=0)
    assert set(s[schema.FAMILY_COL].astype(str)) == set(df[schema.FAMILY_COL].astype(str))
    assert (s[schema.FAMILY_COL].astype(str) == "Benign").sum() == 20
    assert isinstance(s, pd.DataFrame)
