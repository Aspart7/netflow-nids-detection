"""Preprocessing + model pipelines for Logistic Regression and Random Forest.

Every fitted statistic (imputer medians, scaler moments) is learned in ``Pipeline.fit``
on the training rows only (D5, D6). The same fitted pipeline is applied unchanged to
validation, test and the external dataset.
"""
from __future__ import annotations

from typing import Literal

import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer, StandardScaler

ModelKind = Literal["lr", "rf"]

DEFAULT_PARAMS: dict[str, dict] = {
    "lr": {"C": 1.0, "max_iter": 2000, "solver": "lbfgs"},
    "rf": {"n_estimators": 100, "min_samples_leaf": 2, "max_features": "sqrt",
           "n_jobs": -1},
}


def inf_to_nan(X: np.ndarray) -> np.ndarray:
    """Stateless: +/-inf become NaN so the imputer treats them as missing (D5)."""
    X = np.asarray(X, dtype=np.float64)
    return np.where(np.isfinite(X), X, np.nan)


def signed_log1p(X: np.ndarray) -> np.ndarray:
    """Stateless compression of heavy-tailed counters (bytes, packets, durations) for LR."""
    return np.sign(X) * np.log1p(np.abs(X))


def build_pipeline(kind: ModelKind, seed: int, **params) -> Pipeline:
    steps: list = [
        ("inf_to_nan", FunctionTransformer(inf_to_nan)),
        ("impute", SimpleImputer(strategy="median")),
    ]
    p = {**DEFAULT_PARAMS[kind], **params}
    if kind == "lr":
        steps += [("log1p", FunctionTransformer(signed_log1p)),
                  ("scale", StandardScaler()),
                  ("model", LogisticRegression(random_state=seed, **p))]
    elif kind == "rf":
        steps += [("model", RandomForestClassifier(random_state=seed, **p))]
    else:
        raise ValueError(f"unknown model kind: {kind}")
    return Pipeline(steps)


def score(pipe: Pipeline, X) -> np.ndarray:
    """Attack probability (class 1) as float64."""
    return pipe.predict_proba(np.asarray(X, dtype=np.float32))[:, 1].astype(np.float64)
