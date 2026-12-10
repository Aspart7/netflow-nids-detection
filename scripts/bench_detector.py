"""Stage 4: formal local benchmark of the detector prototype (ARCHITECTURE.md §6).

    python scripts/bench_detector.py --bundles models/NF-UNSW-NB15-v2__lr models/NF-UNSW-NB15-v2__rf \
        --replay data/processed/NF-UNSW-NB15-v2__test_replay.parquet

Three separate measurements per bundle, same machine, same replayed records
(held-out test flows; labels are dropped before the detector sees a record):

1. pure inference -- ``predict_proba`` of the bundle model on already validated vectors:
   (a) one record per call (latency distribution), (b) one call on the whole batch;
2. end-to-end latency per record -- ``Detector.process``: validation, vector assembly,
   scoring, threshold comparison and JSONL alert logging (flushed per line);
3. throughput -- wall-clock records/sec when the whole replay is streamed through
   ``Detector.process`` one record at a time.

Every measurement is repeated (``--repeats``) after a warm-up; percentiles are taken over
all per-record timings of all repeats, throughput is reported per repeat and as median.
Hardware, OS and library versions are written into each JSON.
"""
from __future__ import annotations

import argparse
import gc
import os
import platform
import statistics
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from nids.detector import Detector, load_bundle, validate_record  # noqa: E402
from nids.runinfo import run_meta, save_json  # noqa: E402
from nids.schema import FAMILY_COL, LABEL_COL  # noqa: E402


def hardware() -> dict:
    cpu = platform.processor()
    if sys.platform == "win32":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                                r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as k:
                cpu = winreg.QueryValueEx(k, "ProcessorNameString")[0].strip()
        except OSError:
            pass
    info = {"cpu": cpu, "machine": platform.machine(), "os": platform.platform(),
            "logical_cpus": os.cpu_count()}
    try:
        import psutil
        vm = psutil.virtual_memory()
        freq = psutil.cpu_freq()
        info.update(physical_cores=psutil.cpu_count(logical=False),
                    ram_total_gb=round(vm.total / 1024 ** 3, 1),
                    ram_available_gb_at_start=round(vm.available / 1024 ** 3, 1),
                    cpu_max_mhz=getattr(freq, "max", None),
                    on_battery=(None if psutil.sensors_battery() is None
                                else not psutil.sensors_battery().power_plugged))
    except ImportError:
        pass
    return info


def stats_ms(ns: list[int] | np.ndarray) -> dict:
    a = np.asarray(ns, dtype=np.float64) / 1e6
    return {"n": int(len(a)), "mean_ms": float(a.mean()), "p50_ms": float(np.percentile(a, 50)),
            "p95_ms": float(np.percentile(a, 95)), "p99_ms": float(np.percentile(a, 99)),
            "p99_9_ms": float(np.percentile(a, 99.9)),
            "max_ms": float(a.max()), "min_ms": float(a.min())}


def bench_bundle(bundle_dir: Path, records: list[dict], repeats: int, warmup: int) -> dict:
    bundle = load_bundle(bundle_dir)  # portable model: the prototype's scoring path
    model = bundle.pipeline
    vecs = []
    for r in records:
        res = validate_record(r, bundle.features)
        if not res.ok:
            raise ValueError(f"replay record failed validation: {res.errors}")
        vecs.append(res.vector)
    X = np.vstack(vecs)
    n = len(records)

    # 1a. pure inference, one record per call
    for v in vecs[:warmup]:
        model.predict_proba(v.reshape(1, -1))
    single_ns = []
    gc.disable()
    try:
        for _ in range(repeats):
            for v in vecs:
                t0 = time.perf_counter_ns()
                model.predict_proba(v.reshape(1, -1))
                single_ns.append(time.perf_counter_ns() - t0)
    finally:
        gc.enable()

    # 1b. pure inference, whole batch in one call
    batch_s = []
    model.predict_proba(X[:warmup])
    for _ in range(repeats):
        t0 = time.perf_counter_ns()
        s_batch = model.predict_proba(X)[:, 1]
        batch_s.append((time.perf_counter_ns() - t0) / 1e9)
    offline_alerts = int((s_batch >= bundle.threshold).sum())

    # 2 + 3. end-to-end per record and streaming throughput through Detector.process
    e2e_ns, thr_rps, alerts = [], [], []
    with tempfile.TemporaryDirectory() as tmp:
        with Detector(bundle, Path(tmp) / "warm_alerts.jsonl", Path(tmp) / "warm_rej.jsonl") as d:
            for i, r in enumerate(records[:warmup]):
                d.process(r, str(i))
        for k in range(repeats):
            with Detector(bundle, Path(tmp) / f"alerts_{k}.jsonl",
                          Path(tmp) / f"rejects_{k}.jsonl") as det:
                gc.disable()
                try:
                    t0 = time.perf_counter_ns()
                    for i, r in enumerate(records):
                        det.process(r, str(i))
                    wall = (time.perf_counter_ns() - t0) / 1e9
                finally:
                    gc.enable()
            e2e_ns.extend(int(x * 1e9) for x in det.timings_s["end_to_end"])
            thr_rps.append(n / wall)
            alerts.append(det.counters["alerts"])
            if det.counters["rejected"]:
                raise RuntimeError("valid replay records were rejected")

    return {
        "bundle": {"dir": bundle_dir.name, "model_version": bundle.model_version,
                   "model_kind": bundle.model_kind, "threshold": bundle.threshold,
                   "target_fpr": bundle.target_fpr, "schema_hash": bundle.schema_hash,
                   "n_features": len(bundle.features), "scoring": "portable.npz (numpy)",
                   "info": bundle.info},
        "n_records": n, "repeats": repeats, "warmup_records": warmup,
        "inference_single_record": stats_ms(single_ns),
        "inference_batch": {
            "batch_size": n, "seconds_per_repeat": batch_s,
            "records_per_sec_median": float(n / statistics.median(batch_s)),
            "per_record_us_median": float(statistics.median(batch_s) / n * 1e6)},
        "end_to_end_per_record": stats_ms(e2e_ns),
        "throughput_streaming": {
            "records_per_sec_per_repeat": thr_rps,
            "records_per_sec_median": float(statistics.median(thr_rps)),
            "includes": "validation + scoring + threshold + JSONL alert write (flush per line)"},
        "consistency": {"alerts_per_repeat": alerts, "offline_batch_alerts": offline_alerts,
                        "alert_rate": offline_alerts / n,
                        "match": all(a == offline_alerts for a in alerts)},
        "limitations": [
            "replay = unique held-out test vectors: alert rate differs from live traffic",
            "JSONL is flushed per line without fsync (OS buffer, not disk durability)",
            "gc disabled inside timed loops; tails (p99) may be optimistic",
            "single process, no CPU pinning; laptop power management not controlled",
            "record parsing (parquet -> dict) is not timed; end_to_end is measured inside "
            "Detector.process, throughput by wall clock around the whole loop"],
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bundles", type=Path, nargs="+", required=True)
    ap.add_argument("--replay", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=ROOT / "experiments" / "stage4_bench")
    ap.add_argument("--n", type=int, default=5_000)
    ap.add_argument("--repeats", type=int, default=3)
    ap.add_argument("--warmup", type=int, default=200)
    args = ap.parse_args()

    df = pd.read_parquet(args.replay).head(args.n)
    records = df.drop(columns=[c for c in (LABEL_COL, FAMILY_COL) if c in df]).to_dict("records")
    hw = hardware()
    args.out.mkdir(parents=True, exist_ok=True)
    rows = []
    for b in args.bundles:
        res = bench_bundle(b, records, args.repeats, args.warmup)
        out = {"meta": run_meta("stage4_bench", None, replay=args.replay.name,
                                process="single Python process, one record at a time"),
               "hardware": hw, **res}
        kind = res["bundle"]["model_kind"]
        save_json(out, args.out / f"bench_{kind}.json")
        inf, e2e = res["inference_single_record"], res["end_to_end_per_record"]
        rows.append({"model": kind, "model_version": res["bundle"]["model_version"],
                     "n_records": res["n_records"], "repeats": res["repeats"],
                     **{f"inference_{k}": inf[k] for k in ("mean_ms", "p50_ms", "p95_ms",
                                                           "p99_ms")},
                     "inference_batch_rps": res["inference_batch"]["records_per_sec_median"],
                     **{f"e2e_{k}": e2e[k] for k in ("mean_ms", "p50_ms", "p95_ms", "p99_ms")},
                     "throughput_rps": res["throughput_streaming"]["records_per_sec_median"],
                     "alerts_match_offline": res["consistency"]["match"]})
        print(f"[{kind}] inference p50 {inf['p50_ms']:.3f} ms | e2e p50 {e2e['p50_ms']:.3f} / "
              f"p99 {e2e['p99_ms']:.3f} ms | {rows[-1]['throughput_rps']:.0f} rec/s | "
              f"batch {rows[-1]['inference_batch_rps']:.0f} rec/s", flush=True)
    pd.DataFrame(rows).to_csv(args.out / "summary.csv", index=False)
    save_json({"hardware": hw, "runs": rows}, args.out / "stage4_summary.json")


if __name__ == "__main__":
    main()
