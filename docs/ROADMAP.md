# NetFlow NIDS Project Roadmap

> Created Dec 3, 2026 (Session 0). Architecture and protocol decisions are in [`ARCHITECTURE.md`](./ARCHITECTURE.md); pre-defense criteria in [`predefense_criteria.md`](./predefense_criteria.md).
> Dates for the 2nd pre-defense and final defense are **tentative milestones to be agreed with the supervisor.**

## 0. Current Status (Updated Dec 7, 2026; technical core Stages 1–4 complete; 1st pre-defense package finalized in `main`: `docs/predefense1_en.pptx` + `docs/predefense1_en.pdf`)

The calendar in §2 serves as a planning reference for the commission; work proceeds as soon as each gate is passed. All numbers below come strictly from the referenced artifacts.

- [x] **Stage 1 — Data Audit** → [`experiments/stage1_data_audit.json`](../experiments/stage1_data_audit.json) (commit `a295296`, Kaggle, `293 s`, peak RAM `6.5 GB`).
  - `NF-UNSW-NB15-v2`: `1,986,745` flows, `attack_rate = 0.0378`, 9 attack families; `NF-CSE-CIC-IDS2018-v2`: `17,129,715` flows, `attack_rate = 0.1184`, 14 families. Both `dhoogla` Parquet releases omit IP addresses and have virtually zero exact full-row duplicates (`0` and `12`).
  - No timestamp columns exist and row order is shuffled → group-aware stratified split (D1).
  - Final schema: **32 features** (`feature_hash d070076af60d`); excluded ports, `DNS_QUERY_ID`, and 6 unreliable/testbed fields (TTL, ICMP×2, FTP return code, `FLOW_DURATION_MILLISECONDS`) — numeric rationale in `ARCHITECTURE.md` §8.
  - Massive vector repetition: `103,512` unique feature vectors in UNSW, `1,811,347` in CIC; in CIC `12,630` vectors appear with both `Benign` and `Attack` labels and account for `7.61M` rows (`44%` of volume).
- [x] **`src/nids/` Foundation** + 25 initial unit tests (`tests/`), one-command Kaggle execution (`scripts/kaggle_run.py`), private `nids-src` code dataset.
- [x] **Detector Prototype** `src/nids/detector/`: validation → scoring → threshold → JSONL logs; pickle-free portable `.npz` bundle.
  - Demo on `5,000` held-out UNSW test records (RF, volume-weighted threshold at `FPR = 0.05`, commit `1e7c448`) → [`experiments/demo_detector/summary.json`](../experiments/demo_detector/summary.json): `10` of `10` injected corrupt rows rejected, `2,176` alerts raised, `100%` agreement with offline batch scoring. Against hidden labels (unique test vectors, unweighted): `Recall = 1.000`, `FPR = 0.130`; demo end-to-end `p50 = 0.26 ms` (formal benchmark in Stage 4).
- [x] **Team Decision (Dec 3, 2026):** primary FPR unit for H2 is **traffic volume**. Thresholds are selected on source `val` using multiplicity weights `count` (`src/nids/threshold.py`); all JSON/CSV artifacts store both `volume_weighted` (primary, `*_vw`) and `unique_vectors` (secondary, `*_u`). `ARCHITECTURE.md` D2 updated.
- [x] **Stage 2 v2 — Internal Baselines with Volume-Weighted Thresholds** → [`experiments/stage2_internal/results/`](../experiments/stage2_internal/results/) (Kaggle, commit `1e7c448`, peak RAM `5.1 GB`). Models match v1 (identical data, split, and seed); only threshold selection changed. Test set, seed 42:

| Dataset | Model | target FPR | Threshold | Recall vw | FPR vw | AP vw | Recall u | FPR u | AP u |
|---|---|---|---|---|---|---|---|---|---|
| UNSW | LR | 0.05 | 0.9984 | 0.183 | 0.0017 | 0.349 | 0.017 | 0.0029 | 0.821 |
| UNSW | RF | 0.05 | 0.0047 | 1.000 | 0.0756 | 0.963 | 1.000 | 0.134 | 0.958 |
| CIC | LR | 0.05 | 0.1263 | 0.829 | 0.0534 | 0.866 | 0.960 | 0.0433 | 0.982 |
| CIC | RF | 0.05 | 0.4652 | 0.959 | 0.0675 | 0.970 | 0.963 | 0.0012 | 0.994 |
| UNSW | LR | 0.01 | 0.9984 | 0.183 | 0.0017 | 0.349 | 0.017 | 0.0029 | 0.821 |
| UNSW | RF | 0.01 | 0.0159 | 1.000 | 0.0730 | 0.963 | 1.000 | 0.121 | 0.958 |
| CIC | LR | 0.01 | 0.2225 | 0.823 | 0.0097 | 0.866 | 0.955 | 0.0185 | 0.982 |
| CIC | RF | 0.01 | 0.5160 | 0.954 | 0.0144 | 0.970 | 0.961 | 0.0003 | 0.994 |

  Observations (from `*__internal__*__seed42.json`, `threshold` block: `top1_benign_share`, `effective_n_benign`):
  - **Volume granularity:** In UNSW `val`, the single heaviest benign vector carries `7.1%` of benign traffic volume (Kish effective `n ≈ 35`); in CIC, `2.9%` and `n ≈ 308`. Consequently, volume-weighted thresholds jump: in UNSW LR, one heavy benign vector with score `≈ 0.998` pushes the threshold to `0.9984` (`val Recall vw = 0.049`), while UNSW RF satisfies target FPR at `0.0047`. Thresholds at `0.05` and `0.01` coincide for UNSW LR.
  - **Even in-domain, volume-weighted test FPR can exceed target** (UNSW RF `0.0756`; CIC RF `0.0675` at target `0.05`) when heavy vectors land in a single group-split partition.
  - **Conflicting-label vectors** (CIC: `1.4%` of unique vectors, `44.4%` of volume) generate `96%` of CIC RF false-alarm volume at `0.05` and `99%` at `0.01`.
- [x] **Stage 3 — Bidirectional Zero-Shot Transfer** → [`experiments/stage3_transfer/results/`](../experiments/stage3_transfer/results/) (Kaggle, commit `1e7c448`, peak RAM `5.1 GB`). 2 directions × LR/RF × target FPR `0.05`/`0.01` × `base`/`ports` variants; external evaluation covers all rows of the target dataset weighted by multiplicity (`17.1M` / `2.0M` flows). Transfer integrity: trained parameter fingerprints match before `val` scoring and after external scoring, and every threshold matches `val` (`assert` in code; `transfer_integrity` block in every JSON). Internal metrics match Stage 2 v2 (identical confusion matrices; `<= 1e-7` floating-point differences in thresholds/AP from parallel RF tree summation under `n_jobs=-1`).
  - Identical thresholds at `0.05` and `0.01` across several seeds (UNSW LR; UNSW RF in seeds 1, 3, 4) reflect volume granularity: one heavy benign vector spans both FPR targets.
  - Robustness: base protocol repeated across 5 split/model seeds (`42, 1–4`) → `robustness_seeds.csv`, `robustness_seeds_agg.csv`.
  - Figures → [`experiments/figures/`](../experiments/figures/) (`--lang ru`) and [`experiments/figures_en/`](../experiments/figures_en/) (`--lang en`): `fig1_pr_curves`, `fig2_internal_vs_external`, `fig3_family_recall_external`, `fig4_port_ablation`, `fig5_robustness_seeds` (`scripts/make_figures.py`, generated strictly from saved artifacts).

  External evaluation, seed 42 (source home tests are in Stage 2 v2 above):

| Direction | Model | target FPR | Recall vw | FPR vw | Precision vw | AP vw | ROC-AUC vw | Recall u | FPR u | AP u |
|---|---|---|---|---|---|---|---|---|---|---|
| UNSW→CIC | LR | 0.05 | 0.006 | 0.0025 | 0.234 | 0.076 | 0.206 | 0.009 | 0.0038 | 0.162 |
| UNSW→CIC | RF | 0.05 | 0.990 | 0.9996 | 0.117 | 0.068 | 0.091 | 0.981 | 0.998 | 0.157 |
| CIC→UNSW | LR | 0.05 | 0.119 | 0.161 | 0.028 | 0.030 | 0.376 | 0.124 | 0.376 | 0.258 |
| CIC→UNSW | RF | 0.05 | 0.00001 | 0.000005 | 0.100 | 0.021 | 0.099 | 0.000 | 0.0001 | 0.235 |
| UNSW→CIC | LR | 0.01 | 0.006 | 0.0025 | 0.234 | 0.076 | 0.206 | 0.009 | 0.0038 | 0.162 |
| UNSW→CIC | RF | 0.01 | 0.872 | 0.9994 | 0.105 | 0.068 | 0.091 | 0.679 | 0.997 | 0.157 |
| CIC→UNSW | LR | 0.01 | 0.066 | 0.090 | 0.028 | 0.030 | 0.376 | 0.074 | 0.253 | 0.258 |
| CIC→UNSW | RF | 0.01 | 0.00001 | 0 | 1.000 | 0.021 | 0.099 | 0.000 | 0 | 0.235 |

  Volume-weighted attack base rates: CIC `0.118`, UNSW `0.038` (`0.259` and `0.358` by unique vectors) — representing the random-ranking AP baseline. For CIC→UNSW RF, `TP = 1` of `75,079` attacks (`FP = 9` at `0.05`, `0` at `0.01`), making Precision `0.100` / `1.000` uninformative.

### Hypothesis Verdicts (from `experiments/stage3_transfer/results/`)

**H1 (RF's internal lead over LR may not survive transfer) — supported in both directions.**
- In-domain, `RF` beats `LR` in `AP vw` across all 5 seeds: `+0.51…+0.87` (UNSW) and `+0.05…+0.10` (CIC).
- Upon transfer, the sign flips: `AP vw (RF − LR) = −0.008…−0.005` (UNSW→CIC) and `−0.010…−0.008` (CIC→UNSW) in 5/5 seeds. On unique vectors: `−0.023…−0.020` (CIC→UNSW) and `−0.008…+0.013` (UNSW→CIC, seed-dependent).
- Interpretation note: LR's tiny external advantage is not useful detection, as both models collapse below the attack base rate (`ROC-AUC vw < 0.5`: `0.05–0.38` across 5 seeds), with RF scores strongly inverted.

**H2 (External FPR under a transferred threshold drifts substantially from target) — supported in both directions, upward and downward.**
Approved team criterion (Dec 3, 2026): substantial drift = `FPR vw` outside `[0.5 * target, 2 * target]`. Across 5 seeds:
- `UNSW→CIC, RF`: `FPR vw` `0.935–1.000` at both `0.05` and `0.01` (`5/5` upward — alerts on nearly all traffic).
- `CIC→UNSW, LR`: `0.135–0.189` at `0.05` and `0.087–0.113` at `0.01` (`5/5` upward).
- `CIC→UNSW, RF`: `0–0.0006` (`5/5` downward) at `Recall vw <= 0.0005` — misses nearly all attacks.
- `UNSW→CIC, LR`: `0.0025–0.362`; at `0.05`, `0/5` inside band (`3` upward, `2` downward); at `0.01`, `2/5` inside band (`Recall vw <= 0.07`).
- Home-test control: CIC stays inside the band in `5/5` (`LR 0.05/0.01`, `RF 0.05`) and `3/5` (`RF 0.01`). UNSW home volume FPR is itself volatile (`RF 1/5` inside band, `0.0045–0.174`) due to volume concentration, yet external `UNSW→CIC RF` (`>= 0.935`) is over 5× higher than the worst home run (`0.174`).
- Unique-vector metrics confirm the same failure (`UNSW→CIC RF FPR u = 0.998`; `CIC→UNSW LR = 0.376`).

**Per-Family Recall** (`external.*.per_family_recall`, `fig3`).
- `UNSW→CIC, LR`: `<= 0.03` across all 14 CIC families; `RF`: `0.82–1.00`, but only at `FPR ≈ 1`.
- `CIC→UNSW, RF`: `0` across 8 of 9 UNSW families (`DoS = 0.0002`); `LR`: `0.01–0.18` (`Exploits 0.18`, `DoS 0.14`).

**Port Ablation (D3), seed 42, target `0.05`** (`*__ports__*.json`, `fig4`).
- Adding ports barely shifts internal `AP vw` (`−0.02…+0.04`) and fails to rescue transfer.
  - In 3 of 4 model-direction pairs, external `AP vw` stays below attack base rate: `UNSW→CIC LR 0.078` and `RF 0.072` (base `0.118`); `CIC→UNSW RF 0.022` (base `0.038`).
  - Only `CIC→UNSW LR` nudges above base rate (`AP vw 0.030 → 0.061` vs base `0.038`; `ROC-AUC vw 0.376 → 0.633`; `Recall vw 0.214` at `FPR vw 0.075`) — still too weak for operation.
- External FPR shifts unpredictably (`UNSW→CIC LR 0.0025 → 0.117`).
- Excluding ports (`D3`) does not explain transfer failure and costs virtually no in-domain accuracy.
- Caveat: deduplication excludes ports, so representative-row ports enter the `ports` variant; exact traffic-volume match rates (`0.62` UNSW / `0.99` CIC for `L4_DST_PORT`; `0.06` / `0.11` for `L4_SRC_PORT`) are recorded in `*__data.json`.

- [x] **Stage 4 — Local Prototype Benchmark** → [`experiments/stage4_bench/`](../experiments/stage4_bench/) (`scripts/bench_detector.py`, commit `1e7c448`). Hardware: Intel Core i5-11300H (4 cores / 8 threads), `7.8 GB` RAM (`1.0 GB` free at start), Windows 10, Python 3.15, numpy 2.5.5, scikit-learn 1.9.1, AC power.
  - UNSW bundle (`0.05 vw` threshold), scored via `portable.npz`. `5,000` held-out test records × 3 repeats after warmup, single process, one record at a time.
  - Decisions match offline batch scoring across all repeats (`2,178` RF alerts and `48` LR alerts out of `5,000`).

| Model | Inference p50 / p99, ms | End-to-End p50 / p95 / p99, ms | End-to-End mean, ms | records/sec (stream) | records/sec (batch 5,000) |
|---|---|---|---|---|---|
| LR | 0.014 / 0.033 | 0.029 / 0.043 / 0.092 | 0.033 | 30,314 | 911,943 |
| RF | 0.247 / 0.926 | 0.280 / 0.723 / 1.060 | 0.378 | 2,680 | 14,637 |

  RF scoring in `portable.py` is vectorized across trees: bit-exact match with the original implementation (`max_abs_diff = 2.22e-16`), cutting per-record latency roughly `10×` (from `~4 ms` in the early demo). Measurement caveats (`limitations` in JSON): flush without fsync, `gc` disabled during timing, no core pinning, parsing excluded.

- [x] **Final Code & Artifact Audit.** `pytest`: `34` passing tests. Two independent code and artifact audits confirmed zero blocking issues.
  - Code audit: zero data leakage; threshold-granularity diagnostics, 5-seed robustness, threshold-immutability assertions, per-class port consistency, Kaggle poll interval, `p99.9`, and benchmark limitations added.
  - Artifact audit: consistent `git_commit 1e7c448`; parameter fingerprints match before and after transfer across all 16 runs; train/test vector overlap `= 0`; exact `32` base features without ports/IP/Label.

- [x] **1st Pre-Defense English Package** (Dec 5–14, 2026)
  - English figures: `scripts/make_figures.py --lang en` → `experiments/figures_en/` (5 charts at 300 DPI + `fig2_slide.png` and dark-slide `fig2_slide_dark.png`).
  - Presentation: `docs/predefense1_en.pptx` (10 slides on the official Astana IT University template structure, Swiss academic editorial design, `0` layout violations via `--check` and LibreOffice visual inspection) + font-safe PDF backup `docs/predefense1_en.pdf`.
  - Slide 1 metadata populated: official `aitu_logo.png` extracted via `scripts/extract_aitu_logo.py`, `School of Cybersecurity`, Group `CS-2408`, Supervisor `Kuanysh Syzdykbayev`, students `Petrova Anastassia Petrovna` (`240958`), `Rakhym Temirlan Zhalelovich` (`241649`), `Kurbanaliyev Asset Erbolovich` (`257007`). Slide 10 presents 10 IEEE references from `docs/literature_matrix.csv`.
  - Script & Q&A: `docs/predefense1_theses_en.md` (`~6:00` across 3 speakers: 1. Temirlan Rakhym Slides 1–4, 2. Anastassia Petrova Slides 5–7, 3. Asset Kurbanaliyev Slides 8–10; 12 Q&A responses grounded in verified artifacts, including `Q5` on `domain_separability AUC = 0.999992`, `MIN_IP_PKT_LEN` polarity flip `AUC = 0.989` / `coef = -6.16`, and inverted RF score-orientation `78.2%` / `72.2%` Recall; `Q9` on `43.6%` demo alerts; `Q12` on unweighted training vs volume-weighted evaluation).
  - Jin & Lee [5] `5%` target FPR confirmed in *Electronics* 2026, 15(17), 3761.

**Planned Scope for 2nd Pre-Defense (shown on Slide 9; exact scope & dates to be agreed with supervisor):**
- `LightGBM` as a third tabular model;
- few-shot adaptation on `1–5%` labeled target traffic + threshold recalibration to address the transfer failure;
- live network testbed: NetFlow collector → detector → alert log;
- per-family `Recall` and port ablation extended across all 5 seeds.

**Next Steps:**
1. [x] Approve H2 substantial-drift criterion (`FPR vw` outside `[0.5 * target, 2 * target]`). Align final H1/H2 wording for the thesis manuscript.
2. [x] Finalize 1st pre-defense slides, PDF backup, and 3-speaker script. Before Dec 14: run 2 timed rehearsals (`5:30–6:30`) and verify TAN-IDS [4] details directly in the PLOS ONE paper.
3. Draft the Experiments chapter from `experiments/` with full number/citation verification and a dedicated section on FPR measurement units and volume granularity.
4. Planned Stage 2 ablations: `sample_weight=count` training comparison and D4a `MIN_IP_PKT_LEN` / `SHORTEST_FLOW_PKT` ablation.

## 1. Team Workflow Rules

- **Gate-based:** Agree on a short plan before each stage; commit code before running Kaggle kernels.
- **Branches:** `feature/data-audit`, `feature/experiments`, `feature/prototype`, `docs/predefense`. Never commit `data/raw`, `data/processed`, `.parquet`, models, or `kaggle.json` / `access_token`.
- **Single Source of Truth:** Update this file after completing each stage (`[x]`, artifact paths in `experiments/`, verified numbers, next step).
- **No Invented Numbers:** Every figure and table in reports and slides comes strictly from `experiments/`.
- **Team Roles** (assigned for Stage 2 and final defense):

| Role | Branch | Scope | Owner |
|---|---|---|---|
| A (ML & Adaptation) | `feature/data-audit`, `feature/experiments` | Data audit, schema, splits, models, adaptation, Kaggle runs | Rakhym Temirlan Zhalelovich |
| B (Detector Engine) | `feature/prototype` | Detector engine, portable bundle, alert log, benchmark | Kurbanaliyev Asset Erbolovich |
| C (Live Network Testbed) | `feature/testbed`, `docs/predefense` | Live network testbed (collector → detector), docs & slides | Petrova Anastassia Petrovna |

## 2. Schedule Through 1st Pre-Defense (Dec 3 – Dec 19, 2026)

**Critical path:** Kaggle audit runs by Dec 6 and completes analysis by Dec 9 to unblock schema, split, and pre-defense demo *(completed ahead of schedule on Dec 3)*.

| Date | A (data-audit) | B (experiments) | C (prototype / docs) |
|---|---|---|---|
| Thu Dec 3 | Approve D1–D9 (`ARCHITECTURE.md` §8) | Artifact & metric schema (`ARCHITECTURE.md` §7) | `ARCHITECTURE.md`, `ROADMAP.md` |
| Fri Dec 4 | `data.py`, `audit.py` | `experiments/stage1_audit/` setup | `src/nids/detector/` skeleton |
| Sat–Sun Dec 5–6 | Run Kaggle audit (both datasets), fetch `stage1_data_audit.json` | Audit code review | Slides 1–4 (relevance, goal, lit review) |
| Mon Dec 7 | Audit analysis, `schema.py`, `split.py` | `preprocess.py`, `models.py` | `validate.py`, `alert_log.py` |
| Tue Dec 8 | Lock `COMMON_FEATURES` & split strategy | `threshold.py`, `metrics.py` | Slides 5 & 8 (methodology, hypotheses) |
| Wed Dec 9 | **Gate: audit & schema complete** | Internal `LR`/`RF` baseline on UNSW (Kaggle) | Alert-log demo on held-out records |
| Thu Dec 10 | CIC-2018 prep | Internal CIC baseline | Slides 6–7 & 9–10 (architecture, results, timeline) |
| Fri Dec 11 | Branch review & merge | `summary.csv` aggregation | `docs/predefense1_theses_en.md` |
| Sat Dec 12 | **Code freeze** | **Metrics freeze** | Rehearsal 1 |
| Sun Dec 13 | **Materials ready**, Rehearsal 2 | | |
| Dec 14–19 | Buffer for edits; **1st Pre-Defense** | | |

**Minimum Required for 1st Pre-Defense:**
- [x] `docs/ARCHITECTURE.md` and `docs/ROADMAP.md`
- [x] `experiments/stage1_data_audit.json` covering both datasets with `alignment`
- [x] `src/nids/` (`schema`, `data`, `split`, `audit`) and `detector/` with JSONL alert log
- [x] `docs/predefense1_en.pptx` + PDF `docs/predefense1_en.pdf` (10 slides, `~6:05`) and `docs/predefense1_theses_en.md` (3 speakers, 12 Q&A)

**Stretch Goal:** Internal `LR` / `RF` baselines on both datasets, Stage 3 zero-shot transfer, and Stage 4 benchmark — all completed ahead of schedule on Dec 3, 2026 (§0).

## 3. Post-Pre-Defense Milestones (Tentative)

| Stage | Target Date | Output Artifact | Readiness Gate |
|---|---|---|---|
| 2. Internal baselines (`LR`, `RF`, both datasets) | **Done Dec 3, 2026** (planned: Jan 15, 2027) | `experiments/stage2_internal/*.json`, `summary.csv` | Metrics match `ARCHITECTURE.md` §7; threshold tuned on `val`; zero leakage |
| 3. Bidirectional zero-shot transfer, H1 / H2 | **Done Dec 3, 2026** (planned: Feb 15, 2027) | `experiments/stage3_transfer/*.json`, figures, per-family table, `FPR = 0.01` check | Both directions × both models; frozen preprocessor/model/threshold; H1/H2 verdicts backed by artifacts |
| 4. Prototype & benchmark | **Done Dec 3, 2026** (planned: Mar 15, 2027) | `src/nids/detector/`, `experiments/stage4_bench/*.json` | Separate inference, end-to-end (`p50/p95/p99`), and `records/sec` on fixed hardware |
| 5. Thesis manuscript | By Apr 10, 2027 | Chapters in `docs/` | All numbers sourced from `experiments/`; `[1..45]` verified against sources |
| **2nd Pre-Defense** | Mar – Apr 2027 (**confirm**) | Slides, live prototype demo | Stages 2–4 + Stage 2 extensions complete |
| **Final Defense** | May – Jun 2027 (**confirm**) | Thesis manuscript, slides, reproducible repo | Full reproducibility from `experiments/` |

If the 2nd pre-defense date shifts, leave at least two weeks between technical completion and presentation/manuscript freeze.

## 4. Schedule Risks & Buffers

- **Kaggle audit delay** (queue, OOM) → read required columns only in `float32` *(resolved)*.
- **CIC baseline delay** → present UNSW first *(resolved: both completed)*.
- **Winter break** inside original Stage 2 window → ~3 effective work weeks *(mitigated ahead of schedule)*.
- **Buffers:** Dec 14–19 before 1st pre-defense; ~2 weeks before 2nd pre-defense; ~1 month between manuscript draft and final defense.
