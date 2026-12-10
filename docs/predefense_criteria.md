# 1st Pre-Defense Requirements

- **Format:** offline
- **Target Window:** **December 14–19, 2026** *(originally December 7–12, shifted by 1 week)*
- **Presentation Time Limit:** **5–7 minutes** (8–10 concise slides)

## Mandatory Presentation Sections

1. **Relevance, Goal, and Tasks**
   - Justification of problem relevance (ML-NIDS degradation under traffic-source shift and alert-threshold drift).
   - Clearly formulated project goal.
   - Concrete tasks required to achieve the goal.
2. **Literature Review**
   - Review of existing solutions and methods (based on `docs/lit_review.md` and `docs/literature_matrix.csv`, 45 publications).
   - Identified strengths and limitations of each method family for our project (summary comparison table).
3. **Research Methodology**
   - Selected methods, technologies, and tools (`NF-UNSW-NB15-v2` ↔ `NF-CSE-CIC-IDS2018-v2`, `Logistic Regression` vs `Random Forest`, zero-shot transfer with a frozen threshold, Python / scikit-learn / Parquet / Kaggle 30 GB RAM).
   - Justification of the technology stack and experimental protocol (leakage-free design, separating ranking metric `AP` from threshold-dependent metrics `Recall / FPR`).
4. **Initial Implementation Demo**
   - System architecture (experiment pipeline + NIDS detector prototype), diagrams, and repository structure.
   - Work already completed by pre-defense (production code, Stage 1 dataset audit on Kaggle, baselines, and working detector prototype with alert logging).
5. **Expected Results (Hypotheses)**
   - Two testable hypotheses (`H1`: whether RF's internal advantage survives cross-dataset transfer; `H2`: whether frozen-threshold external FPR drifts outside the source validation target).
   - Planned evaluation metrics (`Confusion Matrix`, `Precision`, `Recall`, `F1`, `FPR`, `AP`, `attack_rate`, `per-family Recall`, `latency / throughput`) and practical value.
6. **Timeline**
   - Phased work plan with dates through the 2nd pre-defense and final defense *(final dates to be agreed with the academic supervisor)*.

## 1st Pre-Defense Readiness Checklist
*Status as of Dec 7, 2026: all items complete.*

- [x] `docs/ARCHITECTURE.md` — finalized thesis core message, architecture diagrams, protocol decisions, and stack justification.
- [x] `docs/ROADMAP.md` — phased timeline with target milestones through the 2nd pre-defense and final defense.
- [x] `experiments/stage1_data_audit.json` — completed Kaggle audit of `NF-UNSW-NB15-v2` and `NF-CSE-CIC-IDS2018-v2` (copy in `experiments/stage1_audit/output/stage1_data_audit.json`).
- [x] Working pipeline and detector prototype in `src/` (reproducible demo and logs): `src/nids/`, demo `experiments/demo_detector/`, formal benchmark `experiments/stage4_bench/`, `34/34` unit tests passing.
- [x] 5–7 minute presentation — `docs/predefense1_en.pptx` + PDF backup `docs/predefense1_en.pdf` (built via `scripts/make_predefense_slides_en.py`) + 3-speaker script `docs/predefense1_theses_en.md`.
