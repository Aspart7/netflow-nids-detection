"""Shared experiment steps for the Kaggle stages (Stage 2 internal, Stage 3 transfer).

One code path prepares a dataset (load -> dedup with multiplicity -> group split -> train
cap), so the internal baseline and the zero-shot transfer use identical rows, splits and
models. Metrics are always reported in two units:

* ``volume_weighted`` (primary, team decision 03.12.2026): every unique row weighted by its
  duplicate multiplicity ``count`` = metrics over the original traffic;
* ``unique_vectors`` (secondary): every deduplicated row counts once.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Sequence

import numpy as np
import pandas as pd

from .data import DATASET_FILES, find_file, load_parquet, split_xy
from .metrics import evaluate
from .portable import export_pipeline
from .schema import COMMON_FEATURES, FAMILY_COL, LABEL_COL, feature_hash
from .split import (COUNT_COL, drop_duplicates, make_split, overlap_report, row_hash,
                    split_summary, subsample)  # noqa: F401
from .threshold import ThresholdResult

UNITS = ("volume_weighted", "unique_vectors")


@dataclass
class Prepared:
    name: str
    features: list[str]
    X: np.ndarray                 # float32, deduplicated rows x features
    y: np.ndarray                 # int8
    fam: np.ndarray               # str
    w: np.ndarray                 # int64 multiplicity
    conflict: np.ndarray          # bool: feature vector occurs with both labels
    split: dict[str, np.ndarray]
    train_idx: np.ndarray
    extra: np.ndarray | None = None       # float32 extra columns of the representative row
    extra_cols: list[str] = field(default_factory=list)
    info: dict = field(default_factory=dict)
    replay: pd.DataFrame | None = None
    fhash: np.ndarray | None = None       # feature-vector hash (split groups)
    seed: int = 0


def resplit(fam: np.ndarray, fhash: np.ndarray, seed: int, ratios: Sequence[float],
            train_cap: int) -> tuple[dict[str, np.ndarray], np.ndarray]:
    """Group split (D1) + stratified train cap for one seed."""
    split = make_split(fam, seed, tuple(ratios), groups=fhash)
    return split, subsample(split["train"], fam, train_cap, seed)


def with_seed(P: "Prepared", seed: int, ratios: Sequence[float], train_cap: int) -> "Prepared":
    """Same deduplicated data, another split seed (robustness of the split / threshold)."""
    split, train_idx = resplit(P.fam, P.fhash, seed, ratios, train_cap)
    return replace(P, split=split, train_idx=train_idx, seed=seed, replay=None)


def representative_consistency(df: pd.DataFrame, h: np.ndarray, cols: Sequence[str]) -> dict:
    """Share of traffic whose value in ``cols`` equals the value of its dedup group's first row.

    Dedup keeps one representative row per (features, Label, Attack) group; extra columns
    (ports) of that row stand for the whole group. This quantifies how faithful that is.
    """
    out = {}
    lab = df[LABEL_COL].to_numpy().astype(bool)
    for c in cols:
        v = pd.Series(df[c].to_numpy())
        same = v.to_numpy() == v.groupby(h).transform("first").to_numpy()
        out[c] = {"all": float(same.mean()),
                  "benign": float(same[~lab].mean()) if (~lab).any() else None,
                  "attack": float(same[lab].mean()) if lab.any() else None}
    return out


def prepare_dataset(name: str, seed: int, ratios: Sequence[float], train_cap: int,
                    input_root: str | Path, extra_cols: Sequence[str] = (),
                    replay_n: int = 0) -> Prepared:
    feats = list(COMMON_FEATURES)
    cols = feats + [c for c in extra_cols if c not in feats] + [LABEL_COL, FAMILY_COL]
    df = load_parquet(find_file(DATASET_FILES[name], input_root), columns=cols)
    consistency = None
    if extra_cols:
        consistency = representative_consistency(
            df, row_hash(df, feats + [LABEL_COL, FAMILY_COL]), extra_cols)
    df, dedup_info = drop_duplicates(df, feats)
    X_df, y, fam = split_xy(df, feats)
    X = X_df.to_numpy()
    w = df[COUNT_COL].to_numpy().astype(np.int64)
    fhash = row_hash(df, feats)
    g = pd.Series(y).groupby(fhash)
    conflict = (g.transform("min") != g.transform("max")).to_numpy()
    split, train_idx = resplit(fam, fhash, seed, ratios, train_cap)
    extra = df[list(extra_cols)].to_numpy(dtype=np.float32) if extra_cols else None
    replay = None
    if replay_n:
        rng = np.random.default_rng(seed)
        pick = rng.choice(split["test"], size=min(replay_n, len(split["test"])), replace=False)
        replay = df.iloc[np.sort(pick)].drop(columns=[COUNT_COL]).reset_index(drop=True)
    info = {
        "dataset": name, "feature_hash": feature_hash(feats), "dedup": dedup_info,
        "split_strategy": "group split by exact feature vector, stratified by family of the "
                          "group's first row (D1, D2)",
        "split": split_summary(split, y, fam, w),
        "feature_vector_overlap_with_train": overlap_report(split, fhash),
        "train_used": {"n": int(len(train_idx)), "cap": train_cap,
                       "method": "stratified_by_family", "seed": seed},
        "label_conflicting_vectors": {
            "unique_rows": int(conflict.sum()), "share_unique": float(conflict.mean()),
            "volume": int(w[conflict].sum()), "share_volume": float(w[conflict].sum() / w.sum())},
    }
    if extra_cols:
        info["extra_columns"] = {"cols": list(extra_cols),
                                 "source": "value of the first row of each dedup group",
                                 "volume_share_equal_to_representative": consistency}
    return Prepared(name=name, features=feats, X=X, y=y, fam=fam, w=w, conflict=conflict,
                    split=split, train_idx=train_idx, extra=extra,
                    extra_cols=list(extra_cols), info=info, replay=replay, fhash=fhash,
                    seed=seed)


def evaluate_units(y: np.ndarray, s: np.ndarray, threshold: float, fam: np.ndarray,
                   w: np.ndarray, conflict: np.ndarray | None = None) -> dict:
    """Same scores and threshold, metrics in both units (volume-weighted is primary)."""
    out = {"volume_weighted": evaluate(y, s, threshold, fam, w),
           "unique_vectors": evaluate(y, s, threshold, fam)}
    if conflict is not None:
        pred = s >= threshold
        neg, pos = ~y.astype(bool), y.astype(bool)
        fp_w = w[pred & neg].sum()
        out["label_conflicting_vectors"] = {
            "volume_share_of_FP": float(w[pred & neg & conflict].sum() / fp_w) if fp_w else None,
            "volume_share_of_benign": float(w[neg & conflict].sum() / w[neg].sum())
            if neg.any() else None,
            "volume_share_of_attacks": float(w[pos & conflict].sum() / w[pos].sum())
            if pos.any() else None,
        }
    return out


def threshold_sweep(y: np.ndarray, s: np.ndarray, w: np.ndarray,
                    extra_thresholds: Sequence[float] = (), n_grid: int = 400) -> pd.DataFrame:
    """Recall / FPR / Precision in both units over a threshold grid (for PR / FPR curves)."""
    y = np.asarray(y).astype(bool)
    s = np.asarray(s, dtype=np.float64)
    grid = np.unique(np.r_[np.quantile(s, np.linspace(0, 1, n_grid + 1)),
                           np.linspace(0, 1, 201), np.asarray(extra_thresholds, float)])
    rows = {"threshold": grid}
    for unit, ww in (("vw", np.asarray(w, np.float64)), ("u", np.ones(len(s)))):
        stats = {}
        for cls, m in (("pos", y), ("neg", ~y)):
            ss = s[m]
            order = np.argsort(ss)
            ss, cw = ss[order], np.r_[0.0, np.cumsum(ww[m][order])]
            idx = np.searchsorted(ss, grid, side="left")  # rows with score >= t: idx..end
            stats[cls] = (cw[-1] - cw[idx], cw[-1])
        tp, P = stats["pos"]
        fp, N = stats["neg"]
        with np.errstate(invalid="ignore", divide="ignore"):
            rows[f"recall_{unit}"] = tp / P if P else np.nan
            rows[f"fpr_{unit}"] = fp / N if N else np.nan
            rows[f"precision_{unit}"] = np.where(tp + fp > 0, tp / (tp + fp), np.nan)
    return pd.DataFrame(rows)


def pipeline_fingerprint(pipe) -> str:
    """sha256 over every fitted parameter (portable export): proves nothing was refitted."""
    h = hashlib.sha256()
    for k, v in sorted(export_pipeline(pipe).items()):
        a = np.ascontiguousarray(np.asarray(v))
        h.update(k.encode())
        h.update(str(a.dtype).encode())
        h.update(a.tobytes())
    return h.hexdigest()[:16]


def summary_row(run_id: str, src: str, eval_name: str, split_name: str, model: str,
                variant: str, thr: ThresholdResult, metrics: dict) -> dict:
    """Flat CSV row: volume-weighted columns (``*_vw``) first, unique-vector (``*_u``) second."""
    row = {"run_id": run_id, "dataset_src": src, "dataset_eval": eval_name, "split": split_name,
           "model": model, "variant": variant, "target_fpr": thr.target_fpr,
           "threshold": thr.threshold, "threshold_weighting": thr.weighting}
    for unit, sfx in (("volume_weighted", "vw"), ("unique_vectors", "u")):
        m = metrics[unit]
        for k in ("n", "attack_rate", "precision", "recall", "f1", "fpr", "ap", "roc_auc"):
            row[f"{k}_{sfx}"] = m[k]
        for k, v in m["confusion"].items():
            row[f"{k}_{sfx}"] = v
    return row
