"""Mandatory evaluation metrics for one scored sample."""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score

from .schema import BENIGN_FAMILY


def _ratio(a: int, b: int) -> float | None:
    return a / b if b else None


def evaluate(y: np.ndarray, s: np.ndarray, threshold: float,
             family: np.ndarray | None = None, weights: np.ndarray | None = None) -> dict:
    """Confusion matrix, Precision, Recall, F1, FPR, AP, ROC-AUC, attack_rate, per-family recall.

    Alerts are ``s >= threshold``. Ratios with an empty denominator are ``None``.
    ``weights`` (e.g. duplicate multiplicity) turn every count into a weighted sum, giving
    volume-weighted metrics over the original traffic.
    """
    y = np.asarray(y).astype(bool)
    s = np.asarray(s, dtype=np.float64)
    w = np.ones(len(y), dtype=np.int64) if weights is None else np.asarray(weights)
    pred = s >= threshold
    tp = int(w[pred & y].sum()); fp = int(w[pred & ~y].sum())
    fn = int(w[~pred & y].sum()); tn = int(w[~pred & ~y].sum())
    n = tp + fp + fn + tn
    precision, recall = _ratio(tp, tp + fp), _ratio(tp, tp + fn)
    f1 = (2 * precision * recall / (precision + recall)
          if precision is not None and recall is not None and precision + recall > 0 else None)
    both = 0 < y.sum() < len(y)
    sw = None if weights is None else w
    out = {
        "n": n, "attack_rate": _ratio(tp + fn, n),
        "weighted": weights is not None,
        "threshold": float(threshold),
        "confusion": {"TN": tn, "FP": fp, "FN": fn, "TP": tp},
        "precision": precision, "recall": recall, "f1": f1, "fpr": _ratio(fp, fp + tn),
        "alert_rate": _ratio(tp + fp, n),
        "ap": float(average_precision_score(y, s, sample_weight=sw)) if both else None,
        "roc_auc": float(roc_auc_score(y, s, sample_weight=sw)) if both else None,
    }
    if family is not None:
        df = pd.DataFrame({"fam": np.asarray(family).astype(str), "y": y, "pred": pred, "w": w})
        df["hit"] = df["w"] * df["pred"]
        per = {}
        for fam, g in df[df["y"]].groupby("fam"):
            if fam == BENIGN_FAMILY:
                continue
            nf, det = int(g["w"].sum()), int(g["hit"].sum())
            per[str(fam)] = {"n": nf, "detected": det, "recall": det / nf}
        out["per_family_recall"] = dict(sorted(per.items(), key=lambda kv: -kv[1]["n"]))
    return out
