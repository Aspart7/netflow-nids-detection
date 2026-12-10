# Development of a Malicious Network Traffic Detection System Based on Artificial Intelligence

A binary Network Intrusion Detection System (NIDS) prototype operating on NetFlow v2 metadata and an experimental study of bidirectional zero-shot cross-network transferability.

> **1st Pre-Defense Materials (Dec 14–19, 2026):**
> - Presentation: [`docs/predefense1_en.pptx`](docs/predefense1_en.pptx) ([PDF backup](docs/predefense1_en.pdf))
> - Three-Speaker Script & Q&A: [`docs/predefense1_theses_en.md`](docs/predefense1_theses_en.md)
> - Architecture & Roadmap: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md), [`docs/ROADMAP.md`](docs/ROADMAP.md)

## Project Goal

Build a reproducible, leakage-free evaluation protocol and a working NetFlow v2 binary NIDS prototype, and quantitatively measure how attack recall (`Recall`) and actual false positive rate (`FPR`) behave under **bidirectional zero-shot transfer** of `Logistic Regression` and `Random Forest` between `NF-UNSW-NB15-v2` and `NF-CSE-CIC-IDS2018-v2` with a frozen source-validation alert threshold — alongside inference latency, end-to-end latency, and streaming throughput.

## Study Parameters

- **Task:** binary classification of network flows (`0 = Benign`, `1 = Attack`) without payload inspection; original attack family labels (`Attack`) are retained separately for per-family miss analysis.
- **Datasets (Kaggle Parquet):** `dhoogla/nfunswnb15v2` (`NF-UNSW-NB15-V2.parquet`, 1.99M flows) ↔ `dhoogla/nfcsecicids2018v2` (`NF-CSE-CIC-IDS2018-V2.parquet`, 17.13M flows), harmonized to **32 clean shared features** (no IP addresses, ports, or testbed artifacts).
- **Models:** `Logistic Regression` (linear baseline) and `Random Forest` (nonlinear tree ensemble).
- **Evaluation Protocol:**
  - group-aware stratified `train / val / test` split (60/20/20) by unique feature vector *before* any preprocessing;
  - alert threshold selected on source `val` (maximum `Recall` at volume-weighted `FPR <= 0.05`, plus sensitivity at `0.01`);
  - bidirectional zero-shot external evaluation (`NF-UNSW-NB15-v2 -> NF-CSE-CIC-IDS2018-v2` and reverse) with frozen preprocessor, model, and threshold;
  - full reporting of confusion matrix, `Precision`, `Recall`, `F1`, `FPR`, `Average Precision (PR-AUC)`, `ROC-AUC`, `attack_rate`, and per-family `Recall` (both volume-weighted as the primary operational metric and unique-vector as secondary).
- **Detector Prototype:** validates incoming flow records (rejecting malformed inputs), scores via pickle-free `portable.npz` arrays, applies the frozen threshold, writes JSONL alerts (`score`, `threshold`, `model_version`), and benchmarks pure inference latency, end-to-end record latency, and throughput (`records/sec`).

## Key Verified Results (Stages 1–4)

- **Stage 1 Data Audit:** `19,116,460` total flows audited; `44%` of `NF-CSE-CIC-IDS2018-v2` traffic volume consists of feature vectors with conflicting `Benign`/`Attack` labels; `0%` train/test vector overlap.
- **Hypothesis H1 (Confirmed across 5/5 splits):** `RF` strongly outperforms `LR` in-domain (`AP vw`: `0.963` vs `0.349` on UNSW; `0.970` vs `0.866` on CIC), but loses its lead upon transfer as both models fall below the attack base rate (`AP vw`: `0.068` vs `0.076` UNSW→CIC; `0.021` vs `0.030` CIC→UNSW; external `ROC-AUC vw` `0.05–0.38`).
- **Hypothesis H2 (Confirmed across 5/5 splits):** Frozen source thresholds drift outside `[0.5 * target, 2 * target]` in both directions — `UNSW -> CIC (RF)` surges to `93.5%–100%` false alarms (`FPR vw`), while `CIC -> UNSW (RF)` collapses to `~0%` false alarms and `<= 0.05%` attacks caught.
- **Detector Prototype & Benchmark (Intel Core i5-11300H, 7.8 GB RAM):**
  - `LR`: `0.029 ms` median end-to-end latency, `30,314 records/sec` streaming (`911,943 records/sec` batch).
  - `RF` (vectorized across trees, bit-exact match with offline scoring): `0.280 ms` median end-to-end latency (`1.060 ms` p99), `2,680 records/sec` streaming (`14,637 records/sec` batch).
  - `34/34` automated unit tests passing (`pytest -q tests`).

## Quick Start

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest -q tests
```

Running an experiment stage on Kaggle (requires `kaggle` CLI credentials and clean committed code):

```powershell
.\.venv\Scripts\python.exe scripts\kaggle_run.py experiments/stage1_audit
.\.venv\Scripts\python.exe scripts\kaggle_run.py experiments/stage2_internal
.\.venv\Scripts\python.exe scripts\kaggle_run.py experiments/stage3_transfer
```

Raw Kaggle downloads go to `experiments/<stage>/output/` (git-ignored); curated artifacts live in `experiments/<stage>/results/`. Figures for the report and slides are generated strictly from saved artifacts:

```powershell
.\.venv\Scripts\python.exe scripts\make_figures.py --lang en
```

Local detector demo and Stage 4 benchmark on held-out test records (bundles and replay samples come from Stage 2 output):

```powershell
Copy-Item -Recurse -Force experiments\stage2_internal\output\bundles\* models\
Copy-Item -Force experiments\stage2_internal\output\replay\*.parquet data\processed\
.\.venv\Scripts\python.exe scripts\demo_detector.py --bundle models\NF-UNSW-NB15-v2__rf --replay data\processed\NF-UNSW-NB15-v2__test_replay.parquet --n 5000
.\.venv\Scripts\python.exe scripts\bench_detector.py --bundles models\NF-UNSW-NB15-v2__lr models\NF-UNSW-NB15-v2__rf --replay data\processed\NF-UNSW-NB15-v2__test_replay.parquet
```

Details are documented in [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md), and full stage results in [`docs/ROADMAP.md`](docs/ROADMAP.md).

## Repository Structure

```text
netflow-nids-detection/
├── data/
│   ├── raw/                     # Local raw data/samples (git-ignored)
│   └── processed/               # Prepared splits/replays (git-ignored)
├── src/nids/                    # Core ML pipeline and detector prototype package
├── scripts/                     # Kaggle runner, figure generator, demo, bench, slide builders
├── experiments/                 # Stage configs, curated JSON/CSV artifacts, figures
├── tests/                       # Synthetic unit test suite (pytest, 34 tests)
├── docs/
│   ├── ARCHITECTURE.md          # System architecture and protocol decisions (D1–D9)
│   ├── ROADMAP.md               # Milestone tracker and verified Stage 1–4 results
│   ├── lit_review.md            # Literature review (45 sources), research gap, hypotheses
│   ├── literature_matrix.csv    # Structured extraction table & URLs for sources [1..45]
│   ├── predefense_criteria.md   # 1st pre-defense requirements and readiness checklist
│   ├── predefense1_en.pptx      # 1st pre-defense presentation (10 slides)
│   ├── predefense1_en.pdf       # Font-safe PDF backup of the presentation
│   └── predefense1_theses_en.md # 3-speaker oral script and 12 Q&A defenses
├── .gitignore
├── requirements.txt
└── README.md
```
