"""Local demo of the detector prototype: replay recorded flows through a fixed bundle.

    python scripts/demo_detector.py --bundle models/NF-UNSW-NB15-v2__rf \
        --replay data/processed/NF-UNSW-NB15-v2__test_replay.parquet

Labels are removed from every record before it reaches the detector; they are used only
afterwards to summarise what the alerts correspond to. A few deliberately corrupted
records are injected to show validation and the rejection log. Timings are indicative
(demo), not the Stage 4 benchmark.
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from nids.detector import Detector, load_bundle  # noqa: E402
from nids.metrics import evaluate  # noqa: E402
from nids.models import score  # noqa: E402
from nids.runinfo import run_meta, save_json  # noqa: E402
from nids.schema import FAMILY_COL, LABEL_COL  # noqa: E402


def corrupt(records: list[dict], k: int, features: list[str], seed: int) -> list[int]:
    """Damage ``k`` records in place (missing field, text value, negative counter)."""
    rng = np.random.default_rng(seed)
    idx = sorted(rng.choice(len(records), size=min(k, len(records)), replace=False).tolist())
    for j, i in enumerate(idx):
        f = features[(j * 7) % len(features)]
        if j % 3 == 0:
            records[i].pop(f, None)
        elif j % 3 == 1:
            records[i][f] = "n/a"
        else:
            records[i][f] = -1
    return idx


def pct_ms(values: list[float]) -> dict:
    if not values:
        return {}
    a = np.asarray(values) * 1000
    return {"n": len(a), "p50_ms": float(np.percentile(a, 50)),
            "p95_ms": float(np.percentile(a, 95)), "p99_ms": float(np.percentile(a, 99)),
            "mean_ms": float(a.mean())}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bundle", type=Path, required=True)
    ap.add_argument("--replay", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=ROOT / "experiments" / "demo_detector")
    ap.add_argument("--n", type=int, default=2_000, help="records to replay")
    ap.add_argument("--corrupt", type=int, default=10)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    bundle = load_bundle(args.bundle)
    df = pd.read_parquet(args.replay).head(args.n)
    labels = df[LABEL_COL].to_numpy().astype(int)
    families = df[FAMILY_COL].astype(str).to_numpy()
    records = df.drop(columns=[LABEL_COL, FAMILY_COL]).to_dict("records")
    bad = corrupt(records, args.corrupt, bundle.features, args.seed)

    if args.out.exists():
        shutil.rmtree(args.out)
    args.out.mkdir(parents=True)
    scores = np.full(len(records), np.nan)
    with Detector(bundle, args.out / "alerts.jsonl", args.out / "rejects.jsonl") as det:
        for i, rec in enumerate(records):
            alert = det.process(rec, record_id=str(i))
            if alert is not None:
                scores[i] = alert.score

    alerted = ~np.isnan(scores)
    ok = np.setdiff1d(np.arange(len(records)), bad)
    # Offline check: batch scoring of the same valid records must give the same alerts.
    X_ok = df.iloc[ok][bundle.features].to_numpy(dtype=np.float32)
    offline_alert = score(bundle.pipeline, X_ok) >= bundle.threshold
    agreement = float((offline_alert == alerted[ok]).mean())
    stream = evaluate(labels[ok], alerted[ok].astype(float), 0.5, families[ok])
    summary = {
        "meta": run_meta("demo_detector", args.seed, bundle=str(args.bundle.name),
                         replay=args.replay.name),
        "bundle": {"model_version": bundle.model_version, "model_kind": bundle.model_kind,
                   "threshold": bundle.threshold, "target_fpr": bundle.target_fpr,
                   "schema_hash": bundle.schema_hash, "info": bundle.info},
        "counters": det.counters,
        "injected_corrupt_records": len(bad),
        "alert_agreement_with_offline_batch_scoring": agreement,
        "alerts_vs_hidden_labels": {k: stream[k] for k in
                                    ("n", "attack_rate", "confusion", "precision", "recall",
                                     "fpr", "per_family_recall")},
        "timing_demo": {"inference": pct_ms(det.timings_s["inference"]),
                        "end_to_end": pct_ms(det.timings_s["end_to_end"]),
                        "note": "indicative single-record timings of the demo run; "
                                "the formal benchmark is Stage 4"},
    }
    save_json(summary, args.out / "summary.json")
    c = det.counters
    print(f"processed={c['processed']} valid={c['valid']} rejected={c['rejected']} "
          f"alerts={c['alerts']}")
    print(f"alert agreement with offline batch scoring: {agreement:.4f}")
    print(f"hidden-label check: recall={stream['recall']:.3f} fpr={stream['fpr']:.3f} "
          f"confusion={stream['confusion']}")
    print(f"e2e p50={summary['timing_demo']['end_to_end']['p50_ms']:.2f} ms  "
          f"logs: {args.out}")


if __name__ == "__main__":
    main()
