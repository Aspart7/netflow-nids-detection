# NetFlow NIDS Project Architecture

> Status (Dec 7, 2026): **implemented**. The design was approved in Session 0 (Dec 3, 2026); protocol decisions in §8 were validated via `experiments/stage1_data_audit.json` and executed across Stages 1–4 (data audit, internal baselines, bidirectional zero-shot transfer, prototype & local benchmark). 1st pre-defense materials: `docs/predefense1_en.pptx` / `.pdf`, `docs/predefense1_theses_en.md`.
> Related docs: [`predefense_criteria.md`](./predefense_criteria.md), [`lit_review.md`](./lit_review.md), [`ROADMAP.md`](./ROADMAP.md).

## 1. Core Thesis Message, Goal, and Tasks

**Thesis Thread.** High in-domain scores of an ML-NIDS do not show how the detector behaves in a different network. This project measures whether a nonlinear model retains its advantage over a linear baseline and where the actual false positive rate shifts when the alert threshold is tuned on source validation data and transferred to an external traffic source **without retraining**, in both directions.

**Goal.** Build a reproducible evaluation protocol and a binary NIDS prototype operating on NetFlow v2 metadata, and use them to quantitatively evaluate bidirectional zero-shot transfer of `Logistic Regression` and `Random Forest` between `NF-UNSW-NB15-v2` and `NF-CSE-CIC-IDS2018-v2`.

**Tasks:**
1. Audit both datasets and lock a harmonized schema of transferable flow features.
2. Implement a leakage-free protocol: `train / val / test` split prior to fitting any transform; threshold selected to maximize `Recall` at `FPR <= 0.05` on source `val`.
3. Obtain internal `LR` and `RF` baselines on each dataset.
4. Execute bidirectional zero-shot transfer, test hypotheses `H1` and `H2`, and analyze per-family `Recall`.
5. Implement the detector prototype: record validation → scoring → threshold comparison → alert logging.
6. Benchmark prototype performance (inference latency, end-to-end latency, `records/sec`) and compile the thesis report.

**Hypotheses** (tested separately for each transfer direction):
- **H1:** `RF`'s internal performance advantage over `LR` may not hold when transferred to an external traffic source.
- **H2:** Actual external `FPR` under the transferred threshold may drift substantially beyond the target limit — upward (false-alarm flood) or downward (missed attacks).

Reporting `AP` (threshold-independent ranking quality) alongside threshold-dependent metrics (`Recall`, `FPR`) separates ranking degradation from threshold shift.

## 2. 1st Pre-Defense Requirements Mapping (Dec 14–19, 2026)

| Requirement | Deliverable Shown | Target Status |
|---|---|---|
| 1. Relevance, goal, tasks | Slides 1–2; §1 of this doc | complete |
| 2. Literature review | Method comparison table from `docs/lit_review.md` (45 sources) | complete |
| 3. Methodology | Protocol diagram (§3.1), stack justification (§9) | complete |
| 4. Initial implementation | `experiments/stage1_data_audit.json`; `schema`, `data`, `split` in `src/nids/`; baselines & `src/nids/detector/` JSONL alert log demo | complete (Stages 1–4 finished ahead of schedule) |
| 5. Hypotheses & metrics | Slide with `H1`/`H2` and evaluation metrics | complete |
| 6. Timeline | `docs/ROADMAP.md` | complete; 2nd pre-defense & defense dates to be agreed with supervisor |
| Checklist: `ARCHITECTURE.md`, `ROADMAP.md` | These documents | complete |
| Checklist: `stage1_data_audit.json` | Kaggle audit run | complete |
| Checklist: code / prototype in `src/` | Core modules + JSONL alert log + local benchmark | complete |
| Checklist: slides + script | `docs/predefense1_en.pptx` + `docs/predefense1_en.pdf` (`scripts/make_predefense_slides_en.py`), `docs/predefense1_theses_en.md` | complete (Dec 7, 2026) |

## 3. System Diagrams

### 3.1. Experiment Pipeline

```mermaid
flowchart LR
    A[Source Parquet] --> B[Audit & Schema Alignment]
    B --> C[Split train / val / test<br/>before any transform]
    C -->|train| D[fit: Preprocessor + Model]
    C -->|val| E[Threshold Tuning:<br/>max Recall at FPR <= target]
    D --> E
    E --> F[Bundle: Preprocessor + Model + Threshold]
    F -->|Source test| G[Internal Evaluation]
    F -->|Full external dataset<br/>unchanged| H[Zero-Shot Transfer]
    G --> I[experiments/*.json, summary.csv, figures/]
    H --> I
```

Executed for both models (`LR`, `RF`) and both directions (`UNSW -> CIC`, `CIC -> UNSW`).

### 3.2. Detector Prototype Pipeline

```mermaid
flowchart LR
    R[Flow Record<br/>dict / CSV row] --> V[validate_record]
    V -->|invalid| X[Reject Log + Counter]
    V -->|valid| P[Feature Vector<br/>in Schema Order]
    P --> S[Preprocessor -> Model -> score]
    S --> T{score >= threshold?}
    T -->|yes| L[alerts.jsonl]
    T -->|no| N[Pass]
```

Live packet capture and flow aggregation are outside the scope of the prototype: inputs are pre-extracted NetFlow v2 records (held-out replay).

## 4. Repository and `src/nids/` Package Layout

```text
netflow-nids-detection/
├── src/nids/
│   ├── schema.py        # 43 NetFlow v2 fields, exclusions with rationale, COMMON_FEATURES, schema hash
│   ├── data.py          # Parquet loading, label normalization, downcasting, X / y / family split
│   ├── audit.py         # Dataset & alignment audit -> stage1_data_audit.json
│   ├── split.py         # Exact deduplication with counts, group split, subsampling
│   ├── models.py        # LR / RF pipelines (inf->NaN->median, signed log1p + StandardScaler for LR)
│   ├── threshold.py     # Threshold selection: max Recall at FPR <= target on val (volume-weighted)
│   ├── metrics.py       # Mandatory metrics (volume-weighted & unique-vector)
│   ├── experiment.py    # Shared Stages 2–3 runner: dataset prep, dual-unit metrics, PR/ROC curves
│   ├── portable.py      # Pickle-free numpy array export & vectorized inference
│   ├── runinfo.py       # Git commit, environment metadata, JSON persistence
│   └── detector/
│       ├── bundle.py    # Bundle: joblib + portable.npz + manifest with hashes
│       ├── validate.py  # Field presence, type, and non-negativity validation
│       └── detector.py  # Single-record processor, JSONL alert & reject logs
├── experiments/
│   ├── stage1_audit/    # run.py, kernel-metadata.json (output/ git-ignored)
│   ├── stage1_data_audit.json
│   ├── stage2_internal/ # run.py, kernel-metadata.json, results/
│   ├── stage3_transfer/ # run.py, kernel-metadata.json, results/ (+ curves/)
│   ├── stage4_bench/    # bench_lr.json, bench_rf.json, summary.csv (local PC)
│   ├── figures/         # RU figures (scripts/make_figures.py)
│   ├── figures_en/      # EN 300 DPI figures (scripts/make_figures.py --lang en)
│   └── demo_detector/   # Local demo alert log & summary
├── scripts/             # kaggle_run.py, demo_detector.py, bench_detector.py, make_figures.py, slide builders
├── tests/               # Synthetic unit tests (34 tests)
├── models/              # Local bundles (git-ignored)
└── docs/
```

Key public APIs:

| Module | Signatures |
|---|---|
| `schema.py` | `COMMON_FEATURES`, `EXCLUDE_COLS`, `AUDIT_EXCLUDED`, `feature_hash(cols) -> str` |
| `data.py` | `load_parquet(path, columns=None)`, `split_xy(df, features) -> (X, y, family)` |
| `split.py` | `drop_duplicates(df, features) -> (df, info)`, `make_split(family, seed, ratios, groups=None)`, `overlap_report(split, hash)`, `subsample(idx, family, n_max, seed)` |
| `models.py` | `build_pipeline(kind, seed, **params) -> Pipeline`, `score(pipe, X) -> np.ndarray` |
| `threshold.py` | `pick_threshold(y_val, s_val, target_fpr) -> ThresholdResult` |
| `metrics.py` | `evaluate(y, s, threshold, family=None, weights=None) -> dict` |
| `portable.py` | `export_pipeline(pipe) -> dict`, `PortableModel.predict_proba(X)` |
| `detector/` | `save_bundle(bundle, dir, check_X)`, `load_bundle(dir) -> Bundle`, `validate_record(rec, features)`, `Detector.process(rec, record_id) -> Alert \| None` |

External transfer (Stage 3) reuses the exact frozen bundle: preprocessor, model, and threshold are untouched.

## 5. Kaggle Cloud Execution

- Local laptop (8 GB RAM) handles development, unit tests on synthetic samples, and prototype benchmarks. Heavy dataset audits and model training run on Kaggle Notebooks (30 GB RAM).
- Datasets: `dhoogla/nfunswnb15v2` (`NF-UNSW-NB15-V2.parquet`) and `dhoogla/nfcsecicids2018v2` (`NF-CSE-CIC-IDS2018-V2.parquet`).
- Each stage resides in `experiments/stageN_*/` with `run.py` (top-level `CONFIG`: seed, target FPR, limits) and `kernel-metadata.json`.
- `src/nids/` is packaged into a private Kaggle Dataset `nids-src` with `BUILD.json` (git commit, source SHA-256); `run.py` adds it to `sys.path`.
- Single-command execution: `python scripts/kaggle_run.py experiments/<stage>` verifies committed `src/` and `experiments/`, publishes `nids-src`, pushes the kernel, polls completion, downloads outputs to `experiments/<stage>/output/`, and checks `git_commit` integrity.
- `experiments/*/output/` (raw outputs, logs, models) stays git-ignored; curated artifacts are tracked in `experiments/stage1_data_audit.json` and `experiments/<stage>/results/`.

## 6. Detector Prototype

**Record Processing:** input (`dict` or CSV row) → `validate_record` (all 32 required features present, numeric, non-negative; NaN/inf passed through for `train` median imputation and counted) → ordered `COMMON_FEATURES` vector → preprocessor → `score` → `score >= threshold` → JSONL alert. Malformed records never crash the pipeline; they are counted and written to `rejects.jsonl`.

**Alert Schema (JSONL):**

```json
{"ts": "...", "record_id": "...", "score": 0.0, "threshold": 0.0,
 "model_version": "...", "model_kind": "rf", "schema_hash": "...",
 "meta": {"src_ip": "...", "dst_ip": "...", "src_port": 0, "dst_port": 0}}
```

Non-scoring fields (IPs, ports) are logged strictly under `meta` and never enter the feature vector.

**Bundle:** preprocessor + model + threshold + `target_fpr` + `model_version` + `schema_hash` + feature list. Stored both as `model.joblib` and `portable.npz` (raw numpy arrays of imputer medians, LR coefficients, or RF trees via `src/nids/portable.py`). The detector uses `portable.npz` by default because scikit-learn pickles do not load across library versions (Kaggle `1.6.1` vs local `1.9.1`). Bit-exact equivalence is verified inside the Kaggle kernel on `val+test` rows and recorded in `manifest.json` (`portable_check`: max score diff, decision mismatches). Bundles reside in `models/` (git-ignored); only `manifest.json` is tracked in git.

**Benchmark — three separate measurements on identical hardware** (hardware specs recorded in JSON):
1. Pure inference (`predict_proba`) — batch and single-record;
2. End-to-end record latency (validate + score + log), p50 / p95 / p99;
3. Streaming throughput (`records/sec`) on replayed flow records.

## 7. `experiments/` Artifact Format

**Naming:** `experiments/<stage>/results/<src>__to__<tgt>__<model>[__ports]__fpr<target>__seed<seed>.json` for transfer runs and `<src>__internal__<model>__fpr<target>__seed<seed>.json` for internal runs; splits in `<src>__split.json` / `<src>__data.json`; summary in `summary.csv`; curves in `results/curves/`; plots in `experiments/figures/` (`figures_en/`). Every JSON records `meta` (git_commit, seed, config, env), `run`, `threshold` (`weighting: volume`), and evaluation blocks (`val`/`test` in Stage 2; `src_val`/`internal_test`/`external` and `transfer_integrity` in Stage 3). Every evaluation block stores `volume_weighted` (primary) and `unique_vectors` (secondary, same scores/threshold with weight 1 per unique vector), plus the share of false positives arising from conflicting-label vectors. `summary.csv` provides `*_vw` and `*_u` columns.

**Single-Run Metrics JSON Schema:**

```json
{
  "run_id": "...", "git_commit": "...", "nids_src_version": "...", "seed": 42,
  "stage": "stage3_transfer", "model": "rf",
  "dataset_src": "NF-UNSW-NB15-v2", "dataset_eval": "NF-CSE-CIC-IDS2018-v2",
  "split": "external", "n": 0, "attack_rate": 0.0,
  "threshold": 0.0, "target_fpr": 0.05, "threshold_source": "src_val",
  "feature_hash": "...",
  "confusion": {"TN": 0, "FP": 0, "FN": 0, "TP": 0},
  "precision": 0.0, "recall": 0.0, "f1": 0.0, "fpr": 0.0, "ap": 0.0,
  "per_family_recall": {"<family>": {"n": 0, "recall": 0.0}},
  "subsample": {"method": "...", "n_max": null, "seed": 42},
  "timestamp": "...", "env": {"platform": "kaggle", "ram_gb": 30}
}
```

`split` ∈ {`val`, `test`, `external`}. Cross-direction comparisons focus on `Recall`, `FPR`, and `AP`, since `Precision` and `F1` depend on `attack_rate`, which differs between datasets.

**`experiments/stage1_data_audit.json`** (per dataset): row count; columns and dtypes; NaN/inf fractions; exact duplicate counts (including feature-only duplicates); `Label` and `attack_rate`; `Attack` family counts; temporal/group column checks; IP and port cardinalities; peak RAM and read time. Shared `alignment` section: column intersection, semantics/unit check, final `COMMON_FEATURES`, and excluded columns with reasons.

## 8. Protocol Decisions

Decisions D1–D9 were approved in Session 0 and finalized using `experiments/stage1_data_audit.json` (commit `a295296`). Implemented in `src/nids/schema.py`, `src/nids/split.py`, and `src/nids/models.py`.

| # | Decision | Finalized Rule | Audit Evidence |
|---|---|---|---|
| D1 | Split strategy | Group-aware 60/20/20 split: all rows sharing an identical feature vector go to the same partition; stratified by the group's first `Attack` family; seed 42 | No timestamp columns exist; row order is shuffled (family-transition ratio vs random order: `0.92` and `1.00`) — temporal splitting is impossible |
| D2 | Duplicates & metric unit | Exact duplicates (32 features + `Label` + `Attack`) removed before split with multiplicity saved in `count`; conflicting-label vectors retained. **Team decision (Dec 3, 2026):** primary unit is traffic volume (`count`-weighted threshold tuning on `val` and `volume_weighted` metrics); `unique_vectors` metrics stored alongside in all JSON/CSV. Models are trained unweighted on unique rows | UNSW: `103,512` unique vectors across `1,986,745` rows; CIC: `1,811,347` across `17,129,715`, of which `12,630` vectors carry both `Benign` and `Attack` labels and span `7.61M` rows (`44%`) |
| D3 | Excluded identifiers | `L4_SRC_PORT`, `L4_DST_PORT`, `DNS_QUERY_ID` (random ID), `Label`, `Attack` excluded from `X`. `IPV4_*_ADDR` absent in `dhoogla` Parquet releases | Port ablation executed in Stage 3 (`ports` variant): identical rows, split, weights, and threshold protocol with representative-row ports added; share of traffic matching representative ports logged in `<dataset>__data.json` |
| D4 | Testbed & capture artifacts | Excluded `MIN_TTL`, `MAX_TTL`, `ICMP_TYPE`, `ICMP_IPV4_TYPE`, `FTP_COMMAND_RET_CODE`, `FLOW_DURATION_MILLISECONDS` → **32 features** (`feature_hash d070076af60d`) | TTL: `98.6%` of UNSW benign flows have `MIN_TTL=31` vs `254/62` for attacks (AUC `0.994`). ICMP fields are nonzero on `92.4%` of UNSW TCP flows and track nonzero retransmissions (`99.9%`). CIC FTP code is always `0`. Duration `>= 4e6 ms` (uint32 underflow) occurs in `87.3%` of CIC attacks vs `4.3%` benign |
| D4a | Retained with risk note | `MIN_IP_PKT_LEN`, `SHORTEST_FLOW_PKT` — genuine packet sizes that reflect host TCP stacks (`52 B` vs `40 B`) | UNSW: benign `52 B` (`88.7%`), attack `40 B` (`70%`); CIC: benign `40 B` (`46%`). Scheduled for Stage 2 ablation |
| D5 | inf / NaN | `inf` → `NaN` → `train` median imputation; identical behavior in portable detector bundle | Zero `NaN`s; `inf` only in CIC (`208` and `5` values in `*_SECOND_BYTES`); zero negative values |
| D6 | Feature scaling | `LR`: signed `log1p` (stateless) + `StandardScaler` fit on `train`; `RF`: unscaled | Heavy tails (`*_SECOND_BYTES` up to `7e33`) |
| D7 | CIC subsampling | After deduplication, `train` has `1,095,697` unique rows (< 3M cap) — no subsampling needed; external evaluation uses the full dataset | Peak RAM: audit `6.5 GB`, Stage 2 `5.6 GB` of `31.3 GB` |
| D8 | Target FPR | Primary `0.05`, sensitivity check `0.01` — separate thresholds | — |
| D9 | Kaggle code delivery | Private Kaggle Dataset `nids-src` (source + `BUILD.json` with git commit); runs blocked on dirty working tree | Created Dec 3, 2026 |

## 9. Stack Justification

- **Python + scikit-learn:** `LR` and `RF` inside a unified `Pipeline` interface with strict control over which partition fits every transform.
- **Parquet + `float32` / `int32`:** Fits ~18.8M-row CIC-2018 comfortably in Kaggle memory with columnar reads of required features only.
- **Kaggle Notebooks (30 GB RAM):** Offloads heavy runs from the 8 GB local laptop, free and reproducible by kernel version.
- **JSON/CSV Artifacts:** Every number reported in manuscripts and slides is read strictly from `experiments/`.
- **Two Contrasting Models:** Linear baseline vs nonlinear ensemble cleanly isolates model-complexity effects under domain shift; neural, graph, and adaptive methods are justified out of scope for Stage 1 (see `lit_review.md` summary table).

## 10. Risks

- **Audit schedule:** Without `stage1_data_audit.json`, feature schema and pre-defense demo are blocked *(mitigated: completed Dec 3)*.
- **Execution order:** Training before locking schema and splits invalidates results *(mitigated: locked in Stage 1)*.
- **Feature semantics:** Matching NetFlow v2 names does not guarantee identical units/semantics *(mitigated: audited in Stage 1)*.
- **Optimistic internal test:** Random splitting across correlated flows inflates internal metrics *(mitigated: group-aware split by unique vector; limitation documented)*.
- **Memory limits:** Uncompressed `RF` on raw 18.8M rows risks OOM *(mitigated: unique-vector deduplication + `float32` fits in `5.6 GB`)*.
- **Code/artifact drift:** Kaggle code version vs git commit *(mitigated: `BUILD.json` commit hash written to every artifact)*.
