"""Synthetic NetFlow v2 frames for unit tests and local dry-runs (no real data)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from nids.schema import FAMILY_COL, LABEL_COL, NETFLOW_V2_FEATURES

FLOAT_COLS = ("SRC_TO_DST_SECOND_BYTES", "DST_TO_SRC_SECOND_BYTES", "L7_PROTO")


def make_netflow(n: int = 2_000, seed: int = 0, attack_rate: float = 0.2,
                 families: tuple[str, ...] = ("Exploits", "DoS", "Reconnaissance"),
                 shift: float = 0.0, n_dup: int = 50, n_inf: int = 5) -> pd.DataFrame:
    """Random flows where attacks have larger byte/packet counts (learnable signal).

    ``shift`` moves every numeric feature to mimic a different network (domain shift).
    The last ``n_dup`` rows duplicate earlier rows; one pair has conflicting labels.
    """
    rng = np.random.default_rng(seed)
    y = (rng.random(n) < attack_rate).astype(np.int8)
    df = pd.DataFrame(index=range(n))
    for c in NETFLOW_V2_FEATURES:
        if c in ("IPV4_SRC_ADDR", "IPV4_DST_ADDR"):
            df[c] = [f"10.0.{rng.integers(0, 4)}.{rng.integers(1, 255)}" for _ in range(n)]
        elif c in ("L4_SRC_PORT", "L4_DST_PORT"):
            df[c] = rng.integers(1, 65535, n).astype(np.int32)
        elif c in FLOAT_COLS:
            df[c] = (rng.gamma(2.0, 50.0, n) * (1 + 3 * y) + shift).astype(np.float64)
        else:
            df[c] = (rng.poisson(5, n) * (1 + 2 * y) + int(shift)).astype(np.int64)
    df[LABEL_COL] = y
    fam = np.where(y == 1, rng.choice(families, n), "Benign")
    df[FAMILY_COL] = fam
    if n_inf:
        df.loc[df.index[:n_inf], "SRC_TO_DST_SECOND_BYTES"] = np.inf
    if n_dup:
        df = pd.concat([df.iloc[: n - n_dup], df.iloc[: n_dup]], ignore_index=True)
        # one conflicting pair: same features, flipped label
        df.loc[n - 1, LABEL_COL] = 1 - df.loc[0, LABEL_COL]
        df.loc[n - 1, FAMILY_COL] = "Benign" if df.loc[n - 1, LABEL_COL] == 0 else families[0]
    df[LABEL_COL] = df[LABEL_COL].astype(np.int64)
    for c in NETFLOW_V2_FEATURES:
        if c not in ("IPV4_SRC_ADDR", "IPV4_DST_ADDR"):
            df[c] = pd.to_numeric(df[c])
    return df
