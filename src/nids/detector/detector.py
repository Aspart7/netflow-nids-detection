"""Per-record detection loop with JSONL alert and rejection logs."""
from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

import numpy as np

from ..runinfo import to_jsonable
from ..schema import META_FIELDS
from .bundle import Bundle
from .validate import validate_record


@dataclass
class Alert:
    ts: str
    record_id: str
    score: float
    threshold: float
    model_version: str
    model_kind: str
    schema_hash: str
    meta: dict


class JsonlLog:
    """Append-only JSON Lines file, flushed after every line."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._fh = open(self.path, "a", encoding="utf-8")

    def write(self, obj: Mapping[str, Any]) -> None:
        self._fh.write(json.dumps(to_jsonable(dict(obj)), ensure_ascii=False) + "\n")
        self._fh.flush()

    def close(self) -> None:
        self._fh.close()


class Detector:
    """validate -> score -> compare with the fixed threshold -> log alert.

    The threshold, preprocessing and model come from the bundle and are never changed here.
    Invalid records are counted and written to the rejection log; they never crash the loop.
    """

    def __init__(self, bundle: Bundle, alert_log: str | Path, reject_log: str | Path):
        self.bundle = bundle
        # One record at a time: a parallel pool per call only adds overhead (scores unchanged).
        for _, est in getattr(bundle.pipeline, "steps", []):
            if hasattr(est, "n_jobs"):
                est.n_jobs = 1
        self.alerts = JsonlLog(alert_log)
        self.rejects = JsonlLog(reject_log)
        self.counters = {"processed": 0, "valid": 0, "rejected": 0, "alerts": 0,
                         "nonfinite_values": 0}
        self.timings_s: dict[str, list[float]] = {"inference": [], "end_to_end": []}

    def score_vector(self, vec: np.ndarray) -> float:
        t0 = time.perf_counter()
        s = float(self.bundle.pipeline.predict_proba(vec.reshape(1, -1))[0, 1])
        self.timings_s["inference"].append(time.perf_counter() - t0)
        return s

    def process(self, record: Mapping[str, Any], record_id: str | None = None) -> Alert | None:
        t0 = time.perf_counter()
        self.counters["processed"] += 1
        rid = record_id if record_id is not None else str(self.counters["processed"])
        res = validate_record(record, self.bundle.features)
        if not res.ok:
            self.counters["rejected"] += 1
            self.rejects.write({"ts": _now(), "record_id": rid, "errors": res.errors})
            self.timings_s["end_to_end"].append(time.perf_counter() - t0)
            return None
        self.counters["valid"] += 1
        self.counters["nonfinite_values"] += res.n_nonfinite
        score = self.score_vector(res.vector)
        alert = None
        if score >= self.bundle.threshold:
            b = self.bundle
            alert = Alert(ts=_now(), record_id=rid, score=score, threshold=b.threshold,
                          model_version=b.model_version, model_kind=b.model_kind,
                          schema_hash=b.schema_hash,
                          meta={k: record[k] for k in META_FIELDS if k in record})
            self.alerts.write(asdict(alert))
            self.counters["alerts"] += 1
        self.timings_s["end_to_end"].append(time.perf_counter() - t0)
        return alert

    def close(self) -> None:
        self.alerts.close()
        self.rejects.close()

    def __enter__(self) -> "Detector":
        return self

    def __exit__(self, *exc) -> None:
        self.close()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")
