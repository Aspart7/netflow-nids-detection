"""Deduplication, group-aware train/val/test split and deterministic subsampling.

Stage 1 audit facts that drive this module (experiments/stage1_data_audit.json):
the model-feature vectors are massively repeated (most rows are exact copies of another
row), so a plain random split would put identical vectors into train and test. Policy (D1, D2):

1. drop exact repeats of (features, Label, Attack), keeping their multiplicity as ``count``
   (``fit()`` stays unweighted; ``count`` weights the threshold rule and the primary,
   volume-weighted metrics, while unique-vector metrics are secondary);
2. split *groups* of identical feature vectors (so label-conflicting copies stay together),
   stratified by attack family of the group's first row; ratios 60/20/20.

Everything here works on row indices and hashes; no transformer is fitted.
"""
from __future__ import annotations

from typing import Sequence

import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split

from .schema import FAMILY_COL, LABEL_COL

MIN_STRATUM = 10  # families rarer than this share one stratum
COUNT_COL = "count"


def row_hash(df: pd.DataFrame, cols: Sequence[str]) -> np.ndarray:
    return pd.util.hash_pandas_object(df.loc[:, list(cols)], index=False).to_numpy()


def drop_duplicates(df: pd.DataFrame, features: Sequence[str]) -> tuple[pd.DataFrame, dict]:
    """Keep the first of each exact (features, Label, Attack) repeat; add ``count`` column.

    Identical vectors with different labels are kept (genuine ambiguity, not copies).
    """
    h = pd.Series(row_hash(df, list(features) + [LABEL_COL, FAMILY_COL]))
    first = ~h.duplicated().to_numpy()
    counts = h.map(h.value_counts()).to_numpy()[first]
    out = df.loc[first].reset_index(drop=True)
    out[COUNT_COL] = counts.astype(np.int64)
    info = {"policy": "drop_exact_duplicates(features+Label+Attack), keep multiplicity",
            "n_before": len(df), "n_dropped": int((~first).sum()), "n_after": int(first.sum())}
    return out, info


def strata(family: np.ndarray, min_count: int = MIN_STRATUM) -> np.ndarray:
    """Family labels with rare families merged, usable for stratified splitting."""
    s = pd.Series(np.asarray(family).astype(str))
    counts = s.value_counts()
    rare = counts.index[counts < min_count]
    s = s.where(~s.isin(rare), "__rare__")
    if 0 < (s == "__rare__").sum() < 2:  # a single leftover row joins the largest stratum
        s = s.replace("__rare__", counts.index[0])
    return s.to_numpy()


def _three_way(idx: np.ndarray, st: np.ndarray, seed: int,
               ratios: tuple[float, float, float]) -> tuple[np.ndarray, ...]:
    train, rest, _, st_rest = train_test_split(idx, st, train_size=ratios[0],
                                               random_state=seed, stratify=strata(st))
    val, test = train_test_split(rest, train_size=ratios[1] / (ratios[1] + ratios[2]),
                                 random_state=seed, stratify=strata(st_rest, 2))
    return train, val, test


def make_split(family: np.ndarray, seed: int,
               ratios: tuple[float, float, float] = (0.6, 0.2, 0.2),
               groups: np.ndarray | None = None) -> dict[str, np.ndarray]:
    """Stratified (by family) split into train / val / test row indices.

    With ``groups`` (e.g. feature-vector hashes) whole groups are assigned to one part,
    stratified by the family of each group's first row.
    """
    if not np.isclose(sum(ratios), 1.0):
        raise ValueError("ratios must sum to 1")
    family = np.asarray(family)
    if groups is None:
        parts = _three_way(np.arange(len(family)), family, seed, ratios)
    else:
        g = pd.Series(groups)
        first = ~g.duplicated().to_numpy()
        reps = np.flatnonzero(first)
        tr, va, te = _three_way(reps, family[reps], seed, ratios)
        part_of_group = pd.Series(
            np.r_[np.zeros(len(tr)), np.ones(len(va)), np.full(len(te), 2)].astype(np.int8),
            index=g.iloc[np.r_[tr, va, te]].to_numpy())
        assign = g.map(part_of_group).to_numpy()
        parts = tuple(np.flatnonzero(assign == k) for k in range(3))
    return {name: np.sort(p) for name, p in zip(("train", "val", "test"), parts)}


def overlap_report(split: dict[str, np.ndarray], feature_hash: np.ndarray) -> dict:
    """Share of val/test rows whose exact feature vector also occurs in train (should be 0)."""
    train_h = feature_hash[split["train"]]
    return {k: float(np.isin(feature_hash[split[k]], train_h).mean())
            if len(split[k]) else None for k in ("val", "test")}


def subsample(idx: np.ndarray, family: np.ndarray, n_max: int, seed: int) -> np.ndarray:
    """Deterministic stratified subsample of ``idx`` (family proportions preserved)."""
    if len(idx) <= n_max:
        return idx
    keep, _ = train_test_split(idx, train_size=n_max, random_state=seed,
                               stratify=strata(np.asarray(family)[idx]))
    return np.sort(keep)


def split_summary(split: dict[str, np.ndarray], y: np.ndarray, family: np.ndarray,
                  weights: np.ndarray | None = None) -> dict:
    out = {}
    for name, idx in split.items():
        fam = pd.Series(family[idx].astype(str)).value_counts()
        d = {"n": int(len(idx)), "attack_rate": float(y[idx].mean()) if len(idx) else None,
             "family_counts": {str(k): int(v) for k, v in fam.items()}}
        if weights is not None:
            w = weights[idx]
            d["n_weighted"] = int(w.sum())
            d["attack_rate_weighted"] = float((w * y[idx]).sum() / w.sum()) if len(idx) else None
        out[name] = d
    return out
