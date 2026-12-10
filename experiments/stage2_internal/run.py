"""Stage 2: internal baseline (LR and RF) with the fixed-threshold protocol.

For each source dataset in CONFIG:
  load -> drop exact duplicates, keep multiplicity (D2) -> group split 60/20/20 (D1)
  -> fit pipeline on train only -> threshold on val: max Recall at volume-weighted
  FPR <= target (team decision 03.12.2026) -> evaluate val and test in both units
  (volume-weighted primary, unique vectors secondary) -> metrics JSON, bundle, replay sample.

Runs on Kaggle (code from dataset nids-src) or locally with NIDS_INPUT_ROOT / NIDS_OUT.
"""
from __future__ import annotations

import gc
import os
import sys
import time
import zipfile
from pathlib import Path

CONFIG = {
    "seed": 42,
    "datasets": ["NF-UNSW-NB15-v2", "NF-CSE-CIC-IDS2018-v2"],
    "bundle_datasets": ["NF-UNSW-NB15-v2"],  # bundles + replay sample for the local prototype
    "models": ["lr", "rf"],
    "target_fprs": [0.05, 0.01],
    "threshold_weighting": "volume",  # val rows weighted by duplicate multiplicity
    "split_ratios": [0.6, 0.2, 0.2],
    "train_cap": 3_000_000,      # stratified cap on training rows (D7)
    "model_params": {"lr": {}, "rf": {}},
    "replay_sample": 5_000,      # held-out test rows exported for the local detector
    "meta_cols": ["L4_SRC_PORT", "L4_DST_PORT"],  # kept for alert metadata only, not in X
}


def _bootstrap_nids() -> None:
    if os.environ.get("NIDS_SRC"):
        sys.path.insert(0, os.environ["NIDS_SRC"])
        return
    kaggle_input = Path("/kaggle/input")
    if kaggle_input.is_dir():
        builds = sorted(kaggle_input.rglob("BUILD.json"))
        if not builds:
            raise RuntimeError("nids-src dataset (BUILD.json) is not attached")
        root = builds[0].parent
        if not (root / "nids" / "__init__.py").exists():
            target = Path("/kaggle/working/_nids_src")
            for z in root.glob("*.zip"):
                zipfile.ZipFile(z).extractall(target)
            (target / "BUILD.json").write_bytes(builds[0].read_bytes())
            root = target
        sys.path.insert(0, str(root))
        return
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


_bootstrap_nids()

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from nids.detector import Bundle, save_bundle  # noqa: E402
from nids.experiment import evaluate_units, prepare_dataset, summary_row  # noqa: E402
from nids.models import build_pipeline, score  # noqa: E402
from nids.runinfo import peak_rss_mb, run_meta, save_json  # noqa: E402
from nids.schema import feature_hash  # noqa: E402
from nids.threshold import pick_threshold  # noqa: E402

INPUT_ROOT = Path(os.environ.get("NIDS_INPUT_ROOT", "/kaggle/input"))
OUT = Path(os.environ.get("NIDS_OUT", "/kaggle/working"))
STAGE = "stage2_internal"


def run_dataset(name: str, seed: int, rows: list[dict]) -> None:
    P = prepare_dataset(name, seed, CONFIG["split_ratios"], CONFIG["train_cap"], INPUT_ROOT,
                        extra_cols=CONFIG["meta_cols"], replay_n=CONFIG["replay_sample"])
    feats, X, y, fam, w, sp = P.features, P.X, P.y, P.fam, P.w, P.split
    save_json({"meta": run_meta(STAGE, seed, config=CONFIG), **P.info}, OUT / f"{name}__split.json")
    print(f"[{name}] dedup {P.info['dedup']}; overlap "
          f"{P.info['feature_vector_overlap_with_train']}", flush=True)
    (OUT / "replay").mkdir(parents=True, exist_ok=True)
    P.replay.to_parquet(OUT / "replay" / f"{name}__test_replay.parquet", index=False)

    for kind in CONFIG["models"]:
        t0 = time.perf_counter()
        pipe = build_pipeline(kind, seed, **CONFIG["model_params"].get(kind, {}))
        pipe.fit(X[P.train_idx], y[P.train_idx])
        fit_s = time.perf_counter() - t0
        t0 = time.perf_counter()
        s_val = score(pipe, X[sp["val"]])
        s_test = score(pipe, X[sp["test"]])
        pred_s = time.perf_counter() - t0
        print(f"[{name}/{kind}] fit {fit_s:.1f}s, predict {pred_s:.1f}s, "
              f"rss={peak_rss_mb()} MB", flush=True)
        v, t = sp["val"], sp["test"]
        for target in CONFIG["target_fprs"]:
            thr = pick_threshold(y[v], s_val, target, weights=w[v])
            run_id = f"{name}__internal__{kind}__fpr{target}__seed{seed}"
            res = {
                "meta": run_meta(STAGE, seed, config=CONFIG),
                "run": {"run_id": run_id, "model": kind, "dataset_src": name,
                        "dataset_eval": name, "feature_hash": feature_hash(feats),
                        "features": feats, "threshold_source": "src_val",
                        "threshold_weighting": CONFIG["threshold_weighting"],
                        "primary_unit": "volume_weighted",
                        "fit_seconds": round(fit_s, 1),
                        "predict_seconds_val_test": round(pred_s, 1)},
                "threshold": thr.to_dict(),
                "val": evaluate_units(y[v], s_val, thr.threshold, fam[v], w[v], P.conflict[v]),
                "test": evaluate_units(y[t], s_test, thr.threshold, fam[t], w[t],
                                       P.conflict[t]),
            }
            save_json(res, OUT / f"{run_id}.json")
            rows.append(summary_row(run_id, name, name, "test", kind, "base", thr, res["test"]))
            if target == CONFIG["target_fprs"][0] and name in CONFIG["bundle_datasets"]:
                b = Bundle(pipeline=pipe, threshold=thr.threshold, features=feats,
                           model_kind=kind,
                           model_version=f"{name}-{kind}-fpr{target}vw-seed{seed}",
                           target_fpr=target,
                           info={"dataset_src": name, "git_commit": res["meta"]["git_commit"],
                                 "train_n": int(len(P.train_idx)),
                                 "threshold_weighting": CONFIG["threshold_weighting"],
                                 "val_recall": thr.val_recall, "val_fpr": thr.val_fpr})
                save_bundle(b, OUT / "bundles" / f"{name}__{kind}",
                            check_X=X[np.r_[v, t]])
        del pipe
        gc.collect()
    del P
    gc.collect()


def main() -> None:
    seed = CONFIG["seed"]
    rows: list[dict] = []
    for name in CONFIG["datasets"]:
        run_dataset(name, seed, rows)
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "summary.csv", index=False)
    save_json({"meta": run_meta(STAGE, seed, config=CONFIG, peak_rss_mb=peak_rss_mb()),
               "runs": rows}, OUT / "stage2_summary.json")
    print(df[["run_id", "threshold", "recall_vw", "fpr_vw", "ap_vw", "recall_u", "fpr_u",
              "ap_u"]].to_string(), flush=True)


if __name__ == "__main__":
    main()
