"""Strict validation of one incoming flow record."""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence

import numpy as np


@dataclass
class ValidationResult:
    ok: bool
    errors: list[str] = field(default_factory=list)
    vector: np.ndarray | None = None  # float32, ordered as the bundle's feature list
    n_nonfinite: int = 0  # NaN / inf values passed on for the pipeline's imputer


def _to_number(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float, np.integer, np.floating)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value.strip())
        except ValueError:
            return None
    return None


def validate_record(record: Mapping[str, Any], features: Sequence[str]) -> ValidationResult:
    """Every model feature must be present, numeric and non-negative.

    NetFlow v2 counters, durations, codes and flags are non-negative by definition, so a
    negative value means a corrupted or foreign record. NaN / inf are accepted and passed
    on: the fitted pipeline maps them to the training median exactly as in the offline
    evaluation (D5), and they are counted. Extra fields are ignored.
    """
    errors: list[str] = []
    vec = np.empty(len(features), dtype=np.float32)
    nonfinite = 0
    for i, name in enumerate(features):
        if name not in record:
            errors.append(f"{name}: missing")
            continue
        v = _to_number(record[name])
        if v is None:
            errors.append(f"{name}: not numeric ({record[name]!r})")
        elif v < 0:
            errors.append(f"{name}: negative ({v})")
        else:
            vec[i] = v  # values beyond float32 range become inf here, as in training
            if not math.isfinite(float(vec[i])):
                nonfinite += 1
    if errors:
        return ValidationResult(ok=False, errors=errors)
    return ValidationResult(ok=True, vector=vec, n_nonfinite=nonfinite)
