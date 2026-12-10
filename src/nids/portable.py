"""Version-independent export of fitted pipelines (no pickle) and pure-numpy scoring.

A pickled scikit-learn pipeline only loads with the exact library version it was trained
with (Kaggle and the laptop differ). The detector therefore scores with plain arrays:
imputer medians, LR coefficients / scaler moments, or the RF trees. ``export_pipeline``
produces the arrays; ``PortableModel.predict_proba`` reproduces ``Pipeline.predict_proba``
(equality is checked on Kaggle and stored in the bundle manifest).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from sklearn.pipeline import Pipeline


def export_pipeline(pipe: Pipeline) -> dict[str, np.ndarray]:
    steps = dict(pipe.steps)
    imputer, model = steps["impute"], steps["model"]
    arrays: dict[str, np.ndarray] = {"medians": np.asarray(imputer.statistics_, np.float64)}
    if list(model.classes_) != [0, 1]:
        raise ValueError(f"expected classes [0, 1], got {model.classes_}")
    if "scale" in steps:  # logistic regression
        arrays.update(kind=np.array("lr"), log1p=np.array("log1p" in steps),
                      mean=steps["scale"].mean_.astype(np.float64),
                      scale=steps["scale"].scale_.astype(np.float64),
                      coef=model.coef_[0].astype(np.float64),
                      intercept=np.array(model.intercept_[0], np.float64))
        return arrays
    trees = [est.tree_ for est in model.estimators_]  # random forest
    offsets = np.cumsum([0] + [t.node_count for t in trees])
    value = np.concatenate([t.value[:, 0, :] for t in trees]).astype(np.float64)
    p1 = value[:, 1] / value.sum(axis=1)
    left = np.concatenate([t.children_left for t in trees]).astype(np.int64)
    right = np.concatenate([t.children_right for t in trees]).astype(np.int64)
    arrays.update(kind=np.array("rf"), offsets=offsets.astype(np.int64),
                  left=left, right=right,
                  feature=np.concatenate([t.feature for t in trees]).astype(np.int64),
                  threshold=np.concatenate([t.threshold for t in trees]).astype(np.float64),
                  p1=p1)
    return arrays


class PortableModel:
    """Drop-in for ``Pipeline.predict_proba`` built from exported arrays."""

    def __init__(self, arrays: dict[str, np.ndarray]):
        self.a = {k: np.asarray(v) for k, v in arrays.items()}
        self.kind = str(self.a["kind"])

    @classmethod
    def load(cls, path: str | Path) -> "PortableModel":
        with np.load(path, allow_pickle=False) as z:
            return cls({k: z[k] for k in z.files})

    def save(self, path: str | Path) -> None:
        np.savez_compressed(path, **self.a)

    def _impute(self, X: np.ndarray) -> np.ndarray:
        X = np.array(X, dtype=np.float64)
        bad = ~np.isfinite(X)
        if bad.any():
            X[bad] = np.broadcast_to(self.a["medians"], X.shape)[bad]
        return X

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        X = self._impute(np.atleast_2d(np.asarray(X, dtype=np.float32)))
        p = self._lr(X) if self.kind == "lr" else self._rf(X)
        return np.column_stack([1.0 - p, p])

    def _lr(self, X: np.ndarray) -> np.ndarray:
        a = self.a
        if bool(a["log1p"]):
            X = np.sign(X) * np.log1p(np.abs(X))
        z = (X - a["mean"]) / a["scale"] @ a["coef"] + float(a["intercept"])
        return 1.0 / (1.0 + np.exp(-z))

    def _rf(self, X: np.ndarray, chunk: int = 20_000) -> np.ndarray:
        """All trees and records descend together (one numpy step per tree level).

        Per-tree probabilities are then added tree by tree in the fitted order, as in
        scikit-learn, so the result does not depend on the traversal strategy.
        """
        a = self.a
        X32 = X.astype(np.float32)  # sklearn trees compare float32 inputs
        offsets = a["offsets"]
        n_trees = len(offsets) - 1
        left, right, feat, thr, p1 = a["left"], a["right"], a["feature"], a["threshold"], a["p1"]
        total = np.zeros(len(X32))
        for start in range(0, len(X32), chunk):
            Xc = X32[start:start + chunk]
            m = len(Xc)
            off = np.tile(offsets[:-1], m)                 # tree offset of each (record, tree)
            row = np.repeat(np.arange(m), n_trees)         # record of each (record, tree)
            node = off.copy()                              # global node ids, start at roots
            active = np.flatnonzero(left[node] != -1)
            while active.size:
                n = node[active]
                go_left = Xc[row[active], feat[n]] <= thr[n]
                node[active] = np.where(go_left, left[n], right[n]) + off[active]
                active = active[left[node[active]] != -1]
            leaf_p = p1[node].reshape(m, n_trees)
            acc = np.zeros(m)
            for t in range(n_trees):
                acc += leaf_p[:, t]
            total[start:start + m] = acc
        return total / n_trees
