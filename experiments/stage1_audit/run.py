"""Stage 1: audit of NF-UNSW-NB15-v2 and NF-CSE-CIC-IDS2018-v2.

Runs as a Kaggle script kernel (code from the private dataset ``nids-src``) or locally:
    NIDS_INPUT_ROOT=<dir with parquet files> NIDS_OUT=<out dir> python run.py
Output: ``stage1_data_audit.json`` and small per-family samples in ``samples/``.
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
    "auc_sample": 1_000_000,       # rows per dataset for univariate label AUC
    "domain_sample": 200_000,      # rows per dataset for dataset-separability checks
    "domain_rf_trees": 100,
    "sample_per_family": 300,      # demo / test sample: rows per attack family
    "sample_benign": 3_000,
}


def _bootstrap_nids() -> None:
    """Make ``import nids`` work on Kaggle (dataset nids-src) and locally (repo/src)."""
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
    here = Path(__file__).resolve()
    sys.path.insert(0, str(here.parents[2] / "src"))


_bootstrap_nids()

from nids.audit import (  # noqa: E402
    audit_dataset, compare_distributions, domain_separability, sample_rows,
    stratified_family_sample,
)
from nids.data import DATASET_FILES, find_file, load_parquet  # noqa: E402
from nids.runinfo import peak_rss_mb, run_meta, save_json  # noqa: E402
from nids.schema import (  # noqa: E402
    AUDIT_EXCLUDED, CANDIDATE_FEATURES, COMMON_FEATURES, FAMILY_COL, LABEL_COL, feature_hash,
)

INPUT_ROOT = Path(os.environ.get("NIDS_INPUT_ROOT", "/kaggle/input"))
OUT = Path(os.environ.get("NIDS_OUT", "/kaggle/working"))


def main() -> None:
    seed = CONFIG["seed"]
    report: dict = {"meta": run_meta("stage1_audit", seed, config=CONFIG,
                                     candidate_features=list(CANDIDATE_FEATURES),
                                     final_features=list(COMMON_FEATURES),
                                     feature_hash=feature_hash(COMMON_FEATURES),
                                     audit_excluded=AUDIT_EXCLUDED),
                    "datasets": {}, "alignment": {}}
    keep = {}
    for name, fname in DATASET_FILES.items():
        t0 = time.perf_counter()
        path = find_file(fname, INPUT_ROOT)
        df = load_parquet(path)
        t_load = time.perf_counter() - t0
        print(f"[{name}] loaded {df.shape} in {t_load:.1f}s, rss={peak_rss_mb()} MB", flush=True)

        audit = audit_dataset(df, name, CANDIDATE_FEATURES, seed, CONFIG["auc_sample"],
                              final_features=COMMON_FEATURES)
        audit.update(file=path.name, file_size_mb=round(path.stat().st_size / 1024 ** 2, 1),
                     load_seconds=round(t_load, 1),
                     audit_seconds=round(time.perf_counter() - t0 - t_load, 1),
                     peak_rss_mb_after=peak_rss_mb())
        report["datasets"][name] = audit
        print(f"[{name}] audited in {audit['audit_seconds']}s", flush=True)

        feats = [c for c in CANDIDATE_FEATURES if c in df.columns]
        keep[name] = sample_rows(df[feats + [LABEL_COL, FAMILY_COL]],
                                 CONFIG["domain_sample"], seed).copy()
        sample = stratified_family_sample(df, CONFIG["sample_per_family"],
                                          CONFIG["sample_benign"], seed)
        (OUT / "samples").mkdir(parents=True, exist_ok=True)
        sample.to_parquet(OUT / "samples" / f"{name}_sample.parquet", index=False)
        del df, sample
        gc.collect()

    (a_name, a), (b_name, b) = list(report["datasets"].items())
    cols_a, cols_b = set(a["columns"]), set(b["columns"])
    common = [c for c in CANDIDATE_FEATURES if c in cols_a and c in cols_b]
    pa, pb = a["columns_profile"], b["columns_profile"]
    report["alignment"] = {
        "datasets": [a_name, b_name],
        "common_columns": sorted(cols_a & cols_b),
        f"only_in_{a_name}": sorted(cols_a - cols_b),
        f"only_in_{b_name}": sorted(cols_b - cols_a),
        "common_candidate_features": common,
        "dtype_mismatch": {c: [pa[c]["dtype"], pb[c]["dtype"]] for c in common
                           if pa[c]["dtype"] != pb[c]["dtype"]},
        "distributions": compare_distributions(pa, pb, common),
        "domain_separability": domain_separability(
            keep[a_name], keep[b_name], common, seed,
            drop_sets={"no_ttl": ["MIN_TTL", "MAX_TTL"]},
            n_estimators=CONFIG["domain_rf_trees"]),
    }
    report["meta"]["peak_rss_mb"] = peak_rss_mb()
    report["meta"]["total_seconds"] = round(time.perf_counter() - T_START, 1)
    out = save_json(report, OUT / "stage1_data_audit.json")
    print(f"saved {out}", flush=True)


if __name__ == "__main__":
    T_START = time.perf_counter()
    main()
