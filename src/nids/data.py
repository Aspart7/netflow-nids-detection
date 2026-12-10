"""Loading NetFlow v2 parquet files with compact dtypes."""
from __future__ import annotations

from pathlib import Path
from typing import Sequence

import numpy as np
import pandas as pd

from .schema import BENIGN_FAMILY, FAMILY_COL, LABEL_COL

DATASET_FILES: dict[str, str] = {
    "NF-UNSW-NB15-v2": "NF-UNSW-NB15-V2.parquet",
    "NF-CSE-CIC-IDS2018-v2": "NF-CSE-CIC-IDS2018-V2.parquet",
}


def find_file(name: str, root: str | Path = "/kaggle/input") -> Path:
    """Locate a file by exact name anywhere under ``root`` (Kaggle mount layouts vary)."""
    matches = sorted(Path(root).rglob(name))
    if not matches:
        raise FileNotFoundError(f"{name} not found under {root}")
    return matches[0]


def load_parquet(path: str | Path, columns: Sequence[str] | None = None) -> pd.DataFrame:
    """Read a parquet file (optionally a subset of columns), normalise labels, downcast."""
    df = pd.read_parquet(path, columns=list(columns) if columns is not None else None,
                         engine="pyarrow")
    return downcast(normalize_labels(df))


def normalize_labels(df: pd.DataFrame) -> pd.DataFrame:
    """``Label`` -> int8 {0, 1}; ``Attack`` -> plain string category names."""
    if LABEL_COL in df.columns:
        df[LABEL_COL] = pd.to_numeric(df[LABEL_COL].astype("int64"), downcast="integer")
        bad = set(pd.unique(df[LABEL_COL])) - {0, 1}
        if bad:
            raise ValueError(f"unexpected {LABEL_COL} values: {sorted(bad)}")
        df[LABEL_COL] = df[LABEL_COL].astype(np.int8)
    if FAMILY_COL in df.columns:
        df[FAMILY_COL] = df[FAMILY_COL].astype(str).str.strip().astype("category")
    return df


def downcast(df: pd.DataFrame) -> pd.DataFrame:
    """float64 -> float32, integers -> smallest signed/unsigned type that holds the range."""
    for col in df.columns:
        s = df[col]
        if pd.api.types.is_float_dtype(s) and s.dtype != np.float32:
            df[col] = s.astype(np.float32)
        elif pd.api.types.is_integer_dtype(s):
            kind = "unsigned" if len(s) and s.min() >= 0 else "integer"
            df[col] = pd.to_numeric(s, downcast=kind)
    return df


def split_xy(
    df: pd.DataFrame, features: Sequence[str]
) -> tuple[pd.DataFrame, np.ndarray, np.ndarray]:
    """Return feature matrix (float32), binary label (int8) and attack family (str).

    The family column never enters ``X``; it is returned only for per-family analysis.
    """
    missing = [c for c in features if c not in df.columns]
    if missing:
        raise KeyError(f"missing feature columns: {missing}")
    X = df.loc[:, list(features)].astype(np.float32)
    y = df[LABEL_COL].to_numpy().astype(np.int8)
    if FAMILY_COL in df.columns:
        family = df[FAMILY_COL].astype(str).to_numpy()
    else:
        family = np.where(y == 1, "Attack", BENIGN_FAMILY)
    return X, y, family
