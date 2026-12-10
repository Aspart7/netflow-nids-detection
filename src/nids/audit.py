"""Stage 1 data audit: facts about each dataset and about their alignment.

Every function returns plain dictionaries of measured facts; decisions are taken
from these facts and recorded in ``schema.py`` / ``docs/ARCHITECTURE.md``.
"""
from __future__ import annotations

import re
from typing import Sequence

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import train_test_split

from .schema import BENIGN_FAMILY, FAMILY_COL, LABEL_COL, NETFLOW_V2_FEATURES

_TIME_PATTERN = re.compile(r"TIME|STAMP|START|END|FIRST|LAST|DATE", re.IGNORECASE)


def column_profile(df: pd.DataFrame, cols: Sequence[str]) -> dict[str, dict]:
    """dtype, NaN / inf counts, range, quantiles, share of zeros and cardinality."""
    out: dict[str, dict] = {}
    for c in cols:
        s = df[c]
        info: dict = {"dtype": str(s.dtype), "n_nan": int(s.isna().sum())}
        if pd.api.types.is_numeric_dtype(s):
            v = s.to_numpy()
            if np.issubdtype(v.dtype, np.floating):
                info["n_inf"] = int(np.isinf(v).sum())
                finite = v[np.isfinite(v)]
            else:
                info["n_inf"] = 0
                finite = v
            if finite.size:
                q = np.percentile(finite, [1, 50, 99])
                info.update(min=finite.min(), p01=q[0], p50=q[1], p99=q[2],
                            max=finite.max(), mean=finite.astype(np.float64).mean(),
                            frac_zero=float((finite == 0).mean()))
        info["n_unique"] = int(s.nunique(dropna=True))
        out[c] = info
    return out


def label_profile(df: pd.DataFrame) -> dict:
    """Class balance, attack families and Label/Attack consistency."""
    y = df[LABEL_COL]
    fam = df[FAMILY_COL].astype(str)
    is_benign_fam = fam == BENIGN_FAMILY
    fam_counts = fam.value_counts()
    fam_attack = df.groupby(fam, observed=True)[LABEL_COL].mean()
    return {
        "n_rows": len(df),
        "label_counts": {str(k): int(v) for k, v in y.value_counts().sort_index().items()},
        "attack_rate": float(y.mean()),
        "family_counts": {str(k): int(v) for k, v in fam_counts.items()},
        "family_label_mean": {str(k): float(v) for k, v in fam_attack.items()},
        "inconsistent_label1_benign_family": int(((y == 1) & is_benign_fam).sum()),
        "inconsistent_label0_attack_family": int(((y == 0) & ~is_benign_fam).sum()),
    }


def _row_hash(df: pd.DataFrame, cols: Sequence[str]) -> np.ndarray:
    return pd.util.hash_pandas_object(df.loc[:, list(cols)], index=False).to_numpy()


def duplicate_profile(df: pd.DataFrame, features: Sequence[str]) -> dict:
    """Exact duplicates over all columns, over model features (+labels), and label conflicts.

    ``features`` is the candidate model feature set; duplicates there decide whether a
    random split leaks identical vectors between train and test.
    """
    n = len(df)
    all_cols = list(df.columns)
    h_all = _row_hash(df, all_cols)
    h_feat = _row_hash(df, features)
    h_feat_lab = _row_hash(df, list(features) + [LABEL_COL, FAMILY_COL])

    dup_all = pd.Series(h_all).duplicated().to_numpy()
    del h_all
    dup_feat = pd.Series(h_feat).duplicated().to_numpy()
    dup_feat_lab = pd.Series(h_feat_lab).duplicated().to_numpy()
    del h_feat_lab

    grp = pd.DataFrame({"h": h_feat, "y": df[LABEL_COL].to_numpy()}).groupby("h")["y"]
    span = grp.agg(["min", "max", "size"])
    conflict = span[span["min"] != span["max"]]

    fam = df[FAMILY_COL].astype(str).to_numpy()
    per_family = (
        pd.DataFrame({"fam": fam, "dup": dup_feat_lab})
        .groupby("fam")["dup"].agg(["size", "mean"])
    )
    return {
        "n_rows": n,
        "dup_all_columns": int(dup_all.sum()),
        "dup_features": int(dup_feat.sum()),
        "dup_features_and_labels": int(dup_feat_lab.sum()),
        "unique_feature_vectors": int(n - dup_feat.sum()),
        "label_conflict_vectors": int(len(conflict)),
        "label_conflict_rows": int(conflict["size"].sum()),
        "dup_rate_features_and_labels_by_family": {
            str(k): {"n": int(r["size"]), "dup_rate": float(r["mean"])}
            for k, r in per_family.iterrows()
        },
    }


def order_profile(df: pd.DataFrame) -> dict:
    """Is row order informative (time-ordered blocks) or shuffled?

    Compares the number of attack-family changes between consecutive rows with the number
    expected under a random order: ratio ~1 means shuffled, ratio << 1 means ordered blocks.
    """
    fam = df[FAMILY_COL].astype(str).to_numpy()
    n = len(fam)
    observed = int((fam[1:] != fam[:-1]).sum()) if n > 1 else 0
    p = pd.Series(fam).value_counts(normalize=True).to_numpy()
    expected = (n - 1) * (1.0 - float((p ** 2).sum()))
    return {
        "time_like_columns": [c for c in df.columns if _TIME_PATTERN.search(c)],
        "family_changes_observed": observed,
        "family_changes_expected_if_shuffled": expected,
        "family_change_ratio": observed / expected if expected > 0 else None,
    }


def host_profile(df: pd.DataFrame) -> dict:
    cols = ["IPV4_SRC_ADDR", "IPV4_DST_ADDR", "L4_SRC_PORT", "L4_DST_PORT"]
    return {c: int(df[c].nunique()) for c in cols if c in df.columns}


def univariate_auc(X: pd.DataFrame, target: np.ndarray) -> dict[str, float]:
    """Separability of ``target`` by each single feature: max(AUC, 1 - AUC)."""
    out: dict[str, float] = {}
    if len(np.unique(target)) < 2:
        return out
    for c in X.columns:
        v = X[c].to_numpy(dtype=np.float64)
        v = np.where(np.isfinite(v), v, np.nan)
        if np.all(np.isnan(v)):
            out[c] = 0.5
            continue
        v = np.where(np.isnan(v), np.nanmedian(v), v)
        auc = roc_auc_score(target, v) if np.ptp(v) > 0 else 0.5
        out[c] = float(max(auc, 1.0 - auc))
    return out


def sample_rows(df: pd.DataFrame, n_max: int, seed: int) -> pd.DataFrame:
    return df if len(df) <= n_max else df.sample(n=n_max, random_state=seed)


def stratified_family_sample(df: pd.DataFrame, per_family: int, benign: int,
                             seed: int) -> pd.DataFrame:
    """Small sample covering every attack family (for local tests and the demo)."""
    parts = []
    for fam, g in df.groupby(df[FAMILY_COL].astype(str), observed=True):
        k = benign if fam == BENIGN_FAMILY else per_family
        parts.append(g.sample(n=min(k, len(g)), random_state=seed))
    return pd.concat(parts).sample(frac=1.0, random_state=seed).reset_index(drop=True)


DURATION_WRAP_MS = 4_000_000  # ~2**32 / 1000: values above are uint32 wrap-around


def _top_values_by_label(df: pd.DataFrame, col: str, k: int = 5) -> dict:
    out = {}
    for lab, g in df.groupby(LABEL_COL, observed=True)[col]:
        vc = g.value_counts(normalize=True).head(k)
        out[str(lab)] = {str(v): round(float(p), 4) for v, p in vc.items()}
    return out


def artifact_checks(df: pd.DataFrame) -> dict:
    """Targeted checks of suspected extraction artifacts (full data, exact shares)."""
    y = df[LABEL_COL].to_numpy()
    out: dict = {}
    if "FLOW_DURATION_MILLISECONDS" in df.columns:
        wrap = df["FLOW_DURATION_MILLISECONDS"].to_numpy() >= DURATION_WRAP_MS
        out["flow_duration_wraparound"] = {
            "rule": f"FLOW_DURATION_MILLISECONDS >= {DURATION_WRAP_MS}",
            "share": float(wrap.mean()),
            "share_benign": float(wrap[y == 0].mean()), "share_attack": float(wrap[y == 1].mean()),
            "max_DURATION_IN": float(df["DURATION_IN"].max()),
            "max_DURATION_OUT": float(df["DURATION_OUT"].max()),
        }
    if {"ICMP_TYPE", "PROTOCOL", "RETRANSMITTED_IN_BYTES"} <= set(df.columns):
        icmp = df["ICMP_TYPE"].to_numpy() > 0
        proto = df["PROTOCOL"].to_numpy()
        retr = (df["RETRANSMITTED_IN_BYTES"].to_numpy() > 0)
        out["icmp_fields"] = {
            "nonzero_share_by_protocol": {
                str(p): float(icmp[proto == p].mean()) for p in (1, 6, 17) if (proto == p).any()},
            "share_rows_icmp_nonzero_and_not_protocol_icmp": float((icmp & (proto != 1)).mean()),
            "agreement_icmp_nonzero_vs_retransmitted_in_nonzero": float((icmp == retr).mean()),
        }
    for col in ("MIN_TTL", "MAX_TTL", "MIN_IP_PKT_LEN", "SHORTEST_FLOW_PKT"):
        if col in df.columns:
            out.setdefault("top_values_by_label", {})[col] = _top_values_by_label(df, col)
    if "FTP_COMMAND_RET_CODE" in df.columns:
        ftp = df["FTP_COMMAND_RET_CODE"].to_numpy() > 0
        out["ftp_ret_code_nonzero"] = {"share": float(ftp.mean()),
                                       "share_benign": float(ftp[y == 0].mean()),
                                       "share_attack": float(ftp[y == 1].mean())}
    return out


def largest_groups(df: pd.DataFrame, features: Sequence[str], k: int = 5) -> list[dict]:
    """Biggest groups of identical model-feature vectors with their label composition."""
    h = _row_hash(df, features)
    g = pd.DataFrame({"h": h, "y": df[LABEL_COL].to_numpy()}).groupby("h")["y"]
    agg = g.agg(["size", "sum"]).sort_values("size", ascending=False).head(k)
    n = len(df)
    return [{"rows": int(r["size"]), "share_of_rows": float(r["size"] / n),
             "attack_rows": int(r["sum"])} for _, r in agg.iterrows()]


def audit_dataset(df: pd.DataFrame, name: str, features: Sequence[str], seed: int,
                  auc_sample: int = 1_000_000,
                  final_features: Sequence[str] | None = None) -> dict:
    """Full per-dataset audit (features = candidate model features)."""
    present = [c for c in NETFLOW_V2_FEATURES if c in df.columns]
    s = sample_rows(df, auc_sample, seed)
    feats = [c for c in features if c in df.columns]
    final = [c for c in (final_features or []) if c in df.columns]
    extra = {}
    if final:
        extra = {"duplicates_final_features": duplicate_profile(df, final),
                 "largest_groups_final_features": largest_groups(df, final)}
    return {
        "artifact_checks": artifact_checks(df),
        **extra,
        "name": name,
        "n_rows": len(df),
        "n_columns": df.shape[1],
        "columns": list(df.columns),
        "missing_netflow_v2_columns": [c for c in NETFLOW_V2_FEATURES if c not in df.columns],
        "extra_columns": [c for c in df.columns
                          if c not in NETFLOW_V2_FEATURES and c not in (LABEL_COL, FAMILY_COL)],
        "memory_mb": round(df.memory_usage(deep=True).sum() / 1024 ** 2, 1),
        "labels": label_profile(df),
        "duplicates": duplicate_profile(df, feats),
        "order": order_profile(df),
        "hosts": host_profile(df),
        "columns_profile": column_profile(df, present),
        "label_auc_univariate": {
            "n_sample": len(s),
            "auc": univariate_auc(s[feats], s[LABEL_COL].to_numpy()),
        },
    }


def domain_separability(a: pd.DataFrame, b: pd.DataFrame, features: Sequence[str],
                        seed: int, drop_sets: dict[str, Sequence[str]] | None = None,
                        n_estimators: int = 100) -> dict:
    """How easily a model tells which dataset a flow comes from.

    Equal-size samples of both datasets; single-feature AUC per feature and a held-out AUC
    of a Random Forest on all features and on ablated feature sets (``drop_sets``).
    """
    n = min(len(a), len(b))
    a, b = a.sample(n=n, random_state=seed), b.sample(n=n, random_state=seed)
    X = pd.concat([a[list(features)], b[list(features)]], ignore_index=True)
    X = X.astype(np.float32).replace([np.inf, -np.inf], np.nan).fillna(0)
    d = np.r_[np.zeros(n, dtype=np.int8), np.ones(n, dtype=np.int8)]
    result: dict = {"n_per_dataset": n, "univariate_auc": univariate_auc(X, d), "rf": {}}
    sets = {"all": list(features)}
    for key, drop in (drop_sets or {}).items():
        sets[key] = [c for c in features if c not in set(drop)]
    for key, cols in sets.items():
        Xtr, Xte, dtr, dte = train_test_split(X[cols], d, test_size=0.3, random_state=seed,
                                              stratify=d)
        rf = RandomForestClassifier(n_estimators=n_estimators, n_jobs=-1, random_state=seed,
                                    min_samples_leaf=5)
        rf.fit(Xtr, dtr)
        imp = sorted(zip(cols, rf.feature_importances_), key=lambda t: -t[1])[:10]
        result["rf"][key] = {
            "features": cols,
            "auc": float(roc_auc_score(dte, rf.predict_proba(Xte)[:, 1])),
            "top_importances": {k: float(v) for k, v in imp},
        }
    return result


def compare_distributions(prof_a: dict, prof_b: dict, features: Sequence[str]) -> dict:
    """Side-by-side quantiles to check units / semantics of shared columns."""
    keys = ("dtype", "p50", "p99", "max", "frac_zero", "n_unique")
    return {
        c: {k: [prof_a.get(c, {}).get(k), prof_b.get(c, {}).get(k)] for k in keys}
        for c in features
    }
