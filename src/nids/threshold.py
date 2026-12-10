"""Operating threshold: maximum Recall subject to FPR <= target on source validation.

Team decision (03.12.2026): the primary unit for FPR is traffic volume, so the threshold is
chosen with duplicate-multiplicity weights (``weights = count``); unweighted selection
(unique feature vectors) remains available for comparison and unit tests.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np


@dataclass(frozen=True)
class ThresholdResult:
    threshold: float
    target_fpr: float
    val_fpr: float           # in the selection unit (volume if weighted)
    val_recall: float        # in the selection unit
    n_val_neg: int           # unique rows
    n_val_pos: int
    weighting: str = "unique"  # "volume" when chosen with multiplicity weights
    w_val_neg: int | None = None  # weighted totals (traffic volume) when weighted
    w_val_pos: int | None = None
    # granularity diagnostics of the benign side of val (volume concentration)
    top1_benign_share: float | None = None   # weight share of the heaviest benign row
    effective_n_benign: float | None = None  # Kish effective size (sum w)^2 / sum w^2
    no_val_alerts: bool = False              # threshold above every val score

    def to_dict(self) -> dict:
        return asdict(self)


def pick_threshold(y_val: np.ndarray, s_val: np.ndarray, target_fpr: float,
                   weights: np.ndarray | None = None) -> ThresholdResult:
    """Smallest threshold ``t`` (alert if ``score >= t``) with FPR(t) <= ``target_fpr``.

    FPR(t) is the (optionally ``weights``-weighted) share of benign rows with score >= t.
    Recall is non-increasing in ``t``, so the smallest admissible ``t`` maximises Recall.
    Benign rows are sorted by descending score; the first row whose cumulative weight
    exceeds the budget ``target_fpr * W_benign`` fixes a score that ``t`` must exceed (ties at
    that score are therefore all below ``t``). With unit weights this is the (k+1)-th largest
    benign score, ``k = floor(target_fpr * n_neg)``.
    ``t`` is placed midway to the next larger validation score (any class): the alert set on
    validation is identical to ``nextafter``, but tiny float differences between batch and
    per-record scoring cannot flip a decision at the boundary.
    """
    y_val = np.asarray(y_val).astype(bool)
    s_val = np.asarray(s_val, dtype=np.float64)
    w = (np.ones(len(y_val), dtype=np.float64) if weights is None
         else np.asarray(weights, dtype=np.float64))
    if len(w) != len(y_val) or np.any(w <= 0):
        raise ValueError("weights must be positive and aligned with y_val")
    if not y_val.any() or y_val.all():
        raise ValueError("validation set needs both classes")
    order = np.argsort(-s_val[~y_val], kind="stable")
    neg_s, neg_w = s_val[~y_val][order], w[~y_val][order]
    w_neg, w_pos = float(neg_w.sum()), float(w[y_val].sum())
    budget = target_fpr * w_neg * (1 + 1e-12) + 1e-9
    over = np.flatnonzero(np.cumsum(neg_w) > budget)
    if over.size == 0:
        t = float(s_val.min())
    else:
        level = neg_s[over[0]]
        above = s_val[s_val > level]
        t = float((level + above.min()) / 2) if above.size else float(np.nextafter(level, np.inf))
        if not t > level:  # adjacent floats: fall back to the next representable value
            t = float(np.nextafter(level, np.inf))
    pos = y_val
    return ThresholdResult(
        threshold=t, target_fpr=float(target_fpr),
        val_fpr=float(neg_w[neg_s >= t].sum() / w_neg),
        val_recall=float(w[pos & (s_val >= t)].sum() / w_pos),
        n_val_neg=int((~y_val).sum()), n_val_pos=int(y_val.sum()),
        weighting="unique" if weights is None else "volume",
        w_val_neg=None if weights is None else int(round(w_neg)),
        w_val_pos=None if weights is None else int(round(w_pos)),
        top1_benign_share=float(neg_w.max() / w_neg),
        effective_n_benign=float(w_neg ** 2 / np.square(neg_w).sum()),
        no_val_alerts=bool(t > s_val.max()),
    )
