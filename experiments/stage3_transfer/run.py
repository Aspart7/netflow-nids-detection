"""Stage 3: two-way zero-shot transfer (H1, H2) + port ablation (D3).

For each direction src -> tgt (UNSW -> CIC and CIC -> UNSW), each model (LR, RF) and each
target FPR (0.05, 0.01):
  * the source is prepared exactly as in Stage 2 (same dedup, group split, train cap, seed),
    the pipeline is fitted on source train only and the threshold is chosen on source val
    (max Recall at volume-weighted FPR <= target);
  * preprocessor + model + threshold are applied unchanged to the whole target dataset
    (every deduplicated row, weighted by multiplicity = all target traffic). Nothing is
    refitted: a fingerprint of all fitted parameters is taken before validation scoring
    and after external scoring and must be identical;
  * metrics are stored in both units: volume-weighted (primary) and unique vectors.

Ablation "ports": the same protocol with L4_SRC_PORT and L4_DST_PORT appended to the
32 features (port values of each dedup group's representative row; same rows, split and
weights as the base run), to quantify what D3 excluded.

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
    "models": ["lr", "rf"],
    "target_fprs": [0.05, 0.01],
    "threshold_weighting": "volume",
    "split_ratios": [0.6, 0.2, 0.2],
    "train_cap": 3_000_000,
    "model_params": {"lr": {}, "rf": {}},
    "variants": {"base": [], "ports": ["L4_SRC_PORT", "L4_DST_PORT"]},
    "curve_grid": 400,
    # robustness: the base protocol repeated with other split + model seeds (summary rows
    # only): volume-weighted thresholds hinge on a few heavy benign vectors (Stage 2 v2)
    "robustness_seeds": [1, 2, 3, 4],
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

from nids.experiment import (Prepared, evaluate_units, pipeline_fingerprint,  # noqa: E402
                             prepare_dataset, summary_row, threshold_sweep, with_seed)
from nids.models import build_pipeline, score  # noqa: E402
from nids.runinfo import peak_rss_mb, run_meta, save_json  # noqa: E402
from nids.schema import feature_hash  # noqa: E402
from nids.threshold import pick_threshold  # noqa: E402

INPUT_ROOT = Path(os.environ.get("NIDS_INPUT_ROOT", "/kaggle/input"))
OUT = Path(os.environ.get("NIDS_OUT", "/kaggle/working"))
STAGE = "stage3_transfer"


def matrix(P: Prepared, extra: list[str]) -> tuple[np.ndarray, list[str]]:
    if not extra:
        return P.X, list(P.features)
    cols = [P.extra_cols.index(c) for c in extra]
    return np.hstack([P.X, P.extra[:, cols]]), list(P.features) + list(extra)


def run_direction(S: Prepared, T: Prepared, variant: str, rows: list[dict],
                  full: bool = True) -> None:
    """``full``: per-run JSON + curves (main seed); else summary rows only (robustness)."""
    seed = S.seed
    Xs, feats = matrix(S, CONFIG["variants"][variant])
    Xt, feats_t = matrix(T, CONFIG["variants"][variant])
    assert feats == feats_t
    v, t = S.split["val"], S.split["test"]
    for kind in CONFIG["models"]:
        t0 = time.perf_counter()
        pipe = build_pipeline(kind, seed, **CONFIG["model_params"].get(kind, {}))
        pipe.fit(Xs[S.train_idx], S.y[S.train_idx])
        fit_s = time.perf_counter() - t0
        fp_before = pipeline_fingerprint(pipe)
        s_val, s_test = score(pipe, Xs[v]), score(pipe, Xs[t])
        t0 = time.perf_counter()
        s_ext = score(pipe, Xt)
        ext_s = time.perf_counter() - t0
        fp_after = pipeline_fingerprint(pipe)
        if fp_before != fp_after:
            raise RuntimeError("fitted parameters changed during scoring")
        print(f"[{S.name}->{T.name}/{kind}/{variant}] fit {fit_s:.1f}s, external scoring "
              f"{ext_s:.1f}s ({len(Xt)} rows), rss={peak_rss_mb()} MB", flush=True)
        thresholds = []
        for target in CONFIG["target_fprs"]:
            thr = pick_threshold(S.y[v], s_val, target, weights=S.w[v])
            thresholds.append(thr.threshold)
            tag = "" if variant == "base" else f"__{variant}"
            run_id = f"{S.name}__to__{T.name}__{kind}{tag}__fpr{target}__seed{seed}"
            res = {
                "meta": run_meta(STAGE, seed, config=CONFIG),
                "run": {"run_id": run_id, "model": kind, "variant": variant,
                        "dataset_src": S.name, "dataset_eval": T.name,
                        "feature_hash": feature_hash(feats), "features": feats,
                        "threshold_source": "src_val",
                        "threshold_weighting": CONFIG["threshold_weighting"],
                        "primary_unit": "volume_weighted",
                        "train_n": int(len(S.train_idx)),
                        "fit_seconds": round(fit_s, 1),
                        "external_score_seconds": round(ext_s, 1)},
                "transfer_integrity": {
                    "refit_on_target": False, "threshold_recomputed_on_target": False,
                    "fitted_params_fingerprint_before_val": fp_before,
                    "fitted_params_fingerprint_after_external": fp_after,
                    "external_rows": "all deduplicated target rows, weights = multiplicity",
                },
                "threshold": thr.to_dict(),
                "src_val": evaluate_units(S.y[v], s_val, thr.threshold, S.fam[v], S.w[v],
                                          S.conflict[v]),
                "internal_test": evaluate_units(S.y[t], s_test, thr.threshold, S.fam[t],
                                                S.w[t], S.conflict[t]),
                "external": evaluate_units(T.y, s_ext, thr.threshold, T.fam, T.w, T.conflict),
            }
            for block in ("src_val", "internal_test", "external"):  # threshold never re-tuned
                for unit in ("volume_weighted", "unique_vectors"):
                    assert res[block][unit]["threshold"] == thr.threshold
            if full:
                save_json(res, OUT / "results" / f"{run_id}.json")
            for split_name, ev in (("internal_test", S.name), ("external", T.name)):
                r = summary_row(run_id, S.name, ev, split_name, kind, variant, thr,
                                res[split_name])
                r.update(seed=seed, val_fpr_vw=thr.val_fpr, val_recall_vw=thr.val_recall,
                         val_top1_benign_share=thr.top1_benign_share,
                         val_no_alerts=thr.no_val_alerts)
                rows.append(r)
        if variant == "base" and full:
            cdir = OUT / "results" / "curves"
            cdir.mkdir(parents=True, exist_ok=True)
            for which, (yy, ss, ww) in {"internal_test": (S.y[t], s_test, S.w[t]),
                                        "external": (T.y, s_ext, T.w)}.items():
                threshold_sweep(yy, ss, ww, thresholds, CONFIG["curve_grid"]).to_csv(
                    cdir / f"{S.name}__to__{T.name}__{kind}__{which}.csv", index=False)
        del pipe, s_val, s_test, s_ext
        gc.collect()


def main() -> None:
    seed = CONFIG["seed"]
    extra = sorted({c for cols in CONFIG["variants"].values() for c in cols})
    data = {}
    for name in CONFIG["datasets"]:
        P = prepare_dataset(name, seed, CONFIG["split_ratios"], CONFIG["train_cap"], INPUT_ROOT,
                            extra_cols=extra)
        save_json({"meta": run_meta(STAGE, seed, config=CONFIG), **P.info},
                  OUT / "results" / f"{name}__data.json")
        print(f"[{name}] unique rows {len(P.y)}, volume {int(P.w.sum())}, "
              f"rss={peak_rss_mb()} MB", flush=True)
        data[name] = P
        gc.collect()
    rows: list[dict] = []
    a, b = CONFIG["datasets"]
    for variant in CONFIG["variants"]:
        for src, tgt in ((a, b), (b, a)):
            run_direction(data[src], data[tgt], variant, rows)
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "results" / "summary.csv", index=False)
    save_json({"meta": run_meta(STAGE, seed, config=CONFIG, peak_rss_mb=peak_rss_mb()),
               "runs": rows}, OUT / "results" / "stage3_summary.json")
    print(df[["run_id", "split", "recall_vw", "fpr_vw", "ap_vw", "recall_u", "fpr_u",
              "ap_u"]].to_string(), flush=True)

    rob: list[dict] = [r for r in rows if r["variant"] == "base"]  # main seed included
    for rs in CONFIG["robustness_seeds"]:
        S = {n: with_seed(data[n], rs, CONFIG["split_ratios"], CONFIG["train_cap"])
             for n in CONFIG["datasets"]}
        for src, tgt in ((a, b), (b, a)):
            run_direction(S[src], S[tgt], "base", rob, full=False)
        del S
        gc.collect()
    rdf = pd.DataFrame(rob)
    rdf.to_csv(OUT / "results" / "robustness_seeds.csv", index=False)
    agg = (rdf.groupby(["dataset_src", "dataset_eval", "split", "model", "target_fpr"])
           [["recall_vw", "fpr_vw", "ap_vw", "recall_u", "fpr_u", "ap_u"]]
           .agg(["mean", "std", "min", "max"]))
    agg.columns = ["_".join(c) for c in agg.columns]
    agg.reset_index().to_csv(OUT / "results" / "robustness_seeds_agg.csv", index=False)
    print(agg[["fpr_vw_min", "fpr_vw_max", "recall_vw_min", "recall_vw_max"]].to_string(),
          flush=True)


if __name__ == "__main__":
    main()
