# Speaker script: 1st pre-defense (14-19 December 2026), English version

Deck: `docs/predefense1_en.pptx`, PDF backup `docs/predefense1_en.pdf`.
- Built by `scripts/make_predefense_slides_en.py`.
- Figures come from `experiments/figures_en/`, built by `scripts/make_figures.py --lang en`.
- Slot: 5-7 minutes.

**Structure.** The deck follows the Astana IT University template: the title slide with the logo and "School of Cybersecurity", then the template's numbered sections in its order and wording:
1. Project Relevance, Goal, and Objectives;
2. Literature Review;
3. Research Methodology;
4. Initial Implementation Progress (three slides);
5. Expected Results;
6. Project Timeline.

A final "References" slide closes the deck. 10 slides in all.

**Layout of every slide.**
- The section title, a heavy rule and a quiet footer (university · school on the left, slide number on the right).
- The left column holds a big section number and the slide's one-sentence thesis. The right column holds the data.
- Blue always means Logistic Regression (LR) and structure. Terracotta red always means Random Forest (RF), alerts and the transfer failure.
- Slide 8, the transfer results, is the one dark slide.

**Speakers and timing.**
- Three speakers, three parts.
- The **Say** blocks are the spoken text: **792 words**, about 5:39 at 140 words per minute.
- With short pauses after each slide and the two handovers, the talk runs to the planned **6:00** (target range 5:30-6:30).
- Each Say block ends with its word count in brackets.

**How to use this script.**
- The Say blocks are written to be spoken, not read: short sentences mixed with longer ones, contractions, a question now and then. Learn the thought of each slide, not the exact words.
- The slides use plain words on purpose ("attacks caught", "false alarms", "ranking quality"). The exact metric names, units and ranges are in the **Key numbers** lines and in the Q&A: use them when the committee asks for detail.
- The **In plain words** lines are a crib for Q&A and are not spoken by default.

**Glossary (slide word = technical term).**
- Attacks caught = Recall.
- False alarms = FPR, the share of benign traffic that raises an alert.
- Ranking quality = AP, Average Precision (PR-AUC).
- Home network = internal test of the source dataset.
- New network = the external dataset, zero-shot.
- One split (seed 42) = the first of the 5 split seeds, shown on slides 6 and 8.
- Random splits = the 5 split seeds.
- Rates weighted by traffic volume = **vw**, the primary unit; the unique-vector unit is **u**.

**Abbreviations.**
- **UNSW** = NF-UNSW-NB15-v2.
- **CIC** = NF-CSE-CIC-IDS2018-v2. Never CIC-IDS2017, which appears only in the Cantone and Jin & Lee citations.
- Numbers use a decimal point, with thousands separated by commas.

Every number comes from `experiments/`; the source is given in brackets.

## Timing overview

| Part | Speaker | Slides | Content | Time |
|---|---|---|---|---|
| 1 | Speaker 1 · Temirlan | 1-4 | Why and how: relevance, literature and gap, methodology | 2:30 |
| 2 | Speaker 2 · Anastassia | 5-7 | Initial implementation: architecture, audit and baselines, prototype | 1:50 |
| 3 | Speaker 3 · Asset | 8-10 | Expected results: hypotheses and first transfer results, timeline, references | 1:40 |

| # | Slide | Speaker | Time, s | Cumulative | Say words |
|---|---|---|---|---|---|
| 1 | Title | 1 | 20 | 0:20 | 45 |
| 2 | 1. Relevance, goal, objectives | 1 | 40 | 1:00 | 83 |
| 3 | 2. Literature review and gap | 1 | 50 | 1:50 | 115 |
| 4 | 3. Research methodology | 1 | 40 | 2:30 | 91 |
| 5 | 4. Implementation: architecture | 2 | 40 | 3:10 | 83 |
| 6 | 4. Implementation: audit and home baselines | 2 | 35 | 3:45 | 80 |
| 7 | 4. Implementation: prototype and speed | 2 | 35 | 4:20 | 79 |
| 8 | 5. Expected results: hypotheses and first transfer results | 3 | 60 | 5:20 | 124 |
| 9 | 6. Project timeline | 3 | 40 | 6:00 | 92 |
| 10 | References | 3 | 0 | 6:00 | not spoken |

**Handovers.**
- Part 1 (Temirlan) ends with "Over to Anastassia."
- Part 2 (Anastassia) ends with a question ("But what happens when we move it? Over to Asset.") that Asset answers.
- Both lines are part of the Say blocks and of the timing.
- The next speaker starts with one word ("Thanks, Temirlan." / "Thanks, Anastassia.") and goes straight to the slide.
- Stand so that the next speaker can reach the clicker without crossing in front of the screen.

**After "Thank you!"** Asset clicks once more to the References slide (10) and leaves it on screen for the questions.

---

# Part 1 · Speaker 1: Temirlan (slides 1-4, about 2:30)

## Slide 1. Title (20 s, cumulative 0:20)

**Say.** "Good afternoon! I'm Temirlan, together with Anastassia and Asset, and our topic is developing an AI-based malicious network traffic detection system. In short: we built a working NetFlow detector. Then we asked a simple question. Does it still work on a network it has never seen?" [48 words]

Then name the three students, the group and the supervisor, or point at them on the slide. This part is not counted.

**In plain words.** We are not building one more accurate classifier. We check whether a smoke alarm calibrated in one building still works in another.

**Key numbers.** None. The slide follows the template fields:
- Full Name: the three students, Surname Firstname Patronymic, each with the student ID in brackets.
- Group: CS-2408 (`GROUP` in the build script).
- Scientific Supervisor: Kuanysh Syzdykbayev.
- Header: the university logo top left (`docs/assets/aitu_logo.png`, extracted from the template by `scripts/extract_aitu_logo.py`) and "School of Cybersecurity" top right.
- Subtitle: "NetFlow v2 Detector Prototype and Cross-Network Transferability Evaluation".

## Slide 2. 1. Project Relevance, Goal, and Objectives (40 s, cumulative 1:00, criterion 1)

**Say.** "Here's the problem. Intrusion detectors look great on the network they were trained on. Cantone and colleagues got an MCC above 99.6 percent in nine of sixteen home runs. On a different dataset? A mean of just over 40. So our goal is a NetFlow detector, plus an honest check of how its model and alert threshold travel between two networks. Both ways, no retraining. Three tasks: audit 19.1 million flows, move both models with a frozen threshold, and build a working detector." [83 words]

**On the slide.** The contrast ">99.6% → 40.24%" in big type, then the goal and three numbered objectives. The left column holds the thesis ("A detector that excels at home can fail in a new network") and the question ("what survives the move?").

**In plain words.** Zero-shot transfer means training on one network and then testing on the other with nothing re-fitted: not the model, not the scaler, not the alert threshold.

**Key numbers.**
- 19.1M flows = 1,986,745 + 17,129,715 (`stage1_data_audit.json`: `n_rows`).
- 32 features (`stage1_data_audit.json`: `final_features`).
- Cantone et al. [1]: MCC above 99.6% in 9 of 16 internal experiments; mean MCC 40.24% for CSE-CIC-IDS2018 to CIC-IDS2017 (`literature_matrix.csv`, row [1]).

## Slide 3. 2. Literature Review (50 s, cumulative 1:50, criteria 2 and 5)

**Say.** "We reviewed 45 papers in five method families. Sequence models need a sequence, and one flow record isn't one. Graph models need host IP addresses, which we drop on purpose. Multi-stage pipelines hide the effect of the move, and adaptive methods need labels from the new network. That leaves two simple tabular models: Logistic Regression, a linear baseline, and Random Forest, a nonlinear one. Closest to us, Jin and Lee froze the threshold at five percent false alarms. One way, false alarms hit almost nineteen percent; the other way, zero attacks caught. So, the gap: as far as we know, nobody has compared these two models both ways on these datasets with a frozen threshold." [115 words]

**On the slide.**
- A journal-style table of the five method families. Columns: family with its sources, strength, our decision, why. The filled blue square marks the selected family.
- Below the table: the closest work (Jin & Lee [5]) with its two numbers, 18.9% false alarms at a 5% target and 0% attacks caught in reverse.
- The research gap is in the left column.
- The full references for the numbers in brackets are on slide 10.

**In plain words.** Compare like with like: two simple models, one linear and one nonlinear, under one protocol show what the data shift does. Ten model families would mix the effect of the move with the effect of the model.

**Key numbers.**
- 45 publications.
- Jin & Lee [5]:
  - XGBoost on Rich-64 features, CIC-IDS2017 to HIKARI-2021: FPR 0.189 at Recall 0.108;
  - in reverse: Recall 0.000 at FPR 0.000 (`literature_matrix.csv`, row [5]);
  - the 5% target FPR of [5] is confirmed against the paper (*Electronics* 2026, 15(17), 3761);
  - [5] also evaluates Transformers; we cite its XGBoost row.
- Decisions in the table, by family:

  | Family | Decision |
  |---|---|
  | Tabular | Selected |
  | Sequence (CNN–LSTM) | High cost |
  | Transformers, two-stage | Too complex |
  | Graph | Needs IPs |
  | Adaptive, federated | Next phase |

- Gap on the slide: no study compares LR and RF in both directions between NF-UNSW-NB15-v2 and NF-CSE-CIC-IDS2018-v2 with a frozen alert threshold.
  - It is worded "to our knowledge".
  - TAN-IDS [4] is the closest NetFlow study (see Q10).

## Slide 4. 3. Research Methodology (40 s, cumulative 2:30, criterion 3)

**Say.** "How do we test it? First, the data: 19.1 million flows, two million from UNSW, seventeen million from CIC. They share 38 features. We kept 32. No IP addresses, no ports, and six unreliable features, like TTL, are out. The protocol has four steps. Split 60, 20, 20, before anything is fitted. Fit everything on train only. Pick the threshold on validation: most attacks caught at no more than five percent false alarms. Then freeze it all and move it. Both ways, five random splits, two targets. Over to Anastassia." [91 words]

**On the slide.**
- Four numbered steps on one axis; the last one ("Freeze and move") is in red.
- Below the steps, four big numbers: UNSW 2.0M, CIC 17.1M, Features 32, Leakage 0%.
- "What we measure" is in the left column.

**In plain words.** Splitting by unique vector before fitting is like making sure the exam questions are not copies of the homework.

**Key numbers.**
- 38 common candidate features (`stage1_data_audit.json`, `alignment.common_candidate_features`).
- Six removed as unreliable (`audit_excluded`), leaving 32 (`ARCHITECTURE.md` D4):
  - MIN_TTL and MAX_TTL fingerprint the testbed;
  - ICMP_TYPE and ICMP_IPV4_TYPE differ in meaning between the datasets;
  - FTP_COMMAND_RET_CODE is constant 0 in CIC;
  - FLOW_DURATION_MILLISECONDS wraps around (uint32).
- Ports are excluded in D3; IP addresses are not in the dhoogla files.
- Split 60/20/20 by unique feature vector (D1).
- Threshold: max Recall at FPR vw ≤ 0.05 (and 0.01) on source validation (D2).
- Seeds: 5 × targets 2 (`robustness_seeds.csv`).
- FPR is stored in two units: vw (primary, by traffic volume) and u (unique vectors).
- "Leakage 0%" on the slide:
  - `feature_vector_overlap_with_train` = 0.0 for val and test in both `stage2_internal/results/*__split.json` (seed 42);
  - the grouped split guarantees it for every seed.

---

# Part 2 · Speaker 2: Anastassia (slides 5-7, about 1:50)

## Slide 5. 4. Initial Implementation Progress: architecture (40 s, cumulative 3:10, criterion 4)

**Say.** "Thanks, Temirlan. How is it built? One frozen bundle, preprocessing, model and threshold, drives everything. On the left, on Kaggle, the pipeline builds it and tests it at home and on the new dataset. In the middle, it becomes one portable file. On the right, a detector on a laptop checks each NetFlow record, scores it and logs an alert when the score passes the threshold. Bad records are rejected and counted. It's all one tested package, src/nids, and all 34 tests pass." [84 words]

**On the slide.**
- Two numbered columns: offline on Kaggle (blue) and online on a laptop (red).
- Between them, the outlined `.npz` bundle, "frozen once".
- The left column lists the `src/nids/` modules and the test count.

**In plain words.** The bundle is a sealed box. The same box is used at home and abroad, and nobody may open it and tune it on the way.

**Key numbers.**
- Bundle = preprocessor + model + threshold (`ARCHITECTURE.md` sections 3, 4, 6); code in `src/nids/`.
- Repository structure (criterion 4):
  - `src/nids/schema.py`: feature schema;
  - `split.py`: dedup and grouped split;
  - `models.py`: LR and RF pipelines;
  - `threshold.py`: threshold rule;
  - `portable.py`: pickle-free export;
  - `detector/`: validation, scoring, alert log.
- Portable bundle: `portable.npz`, plain arrays of the model and threshold without pickle.
  - It is used for scoring by default (`src/nids/detector/bundle.py`).
  - `model.joblib` is kept alongside.
- Zones on the slide: offline Kaggle, 30 GB RAM; local detector, 8 GB RAM.
- Tests: `pytest -q` at build time, 34 of 34.
- The prototype consumes ready NetFlow v2 records. Live packet capture is out of scope for now; it is the live test bench on slide 9.
- Demo: 10 of 10 injected corrupt records rejected and written to `rejects.jsonl` (`demo_detector/summary.json`).

## Slide 6. 4. Initial Implementation Progress: audit and home baselines (35 s, cumulative 3:45, criterion 4)

**Say.** "What's already done? The audit of both datasets ran on Kaggle in under five minutes. At home, Random Forest ranks attacks far better than Logistic Regression. Average precision: 0.963 against 0.349 on UNSW, 0.970 against 0.866 on CIC. But there's a catch. In this split it flags 7.6 and 6.7 percent of normal traffic, and we asked for five. Over five splits, that happens every time on CIC and twice on UNSW. That's our home baseline. And the detector itself?" [80 words]

**On the slide.**
- A row of four big numbers: 19.1M flows audited; 32 clean features of 38 shared; 44% of CIC flows sit in vectors with both labels; 34/34 tests.
- Below: flat bars of the seed-42 home test.
  - In the false-alarm column, the black tick marks the 5% target, and red marks any bar above it, including CIC LR (5.3%).
  - The left column's "7 of 10" counts RF only, over all 5 seeds.

**In plain words.** In this split the detector already rings on about 7 harmless events out of 100 at home when we asked for 5. Where exactly the alarm lands depends on how the data were split, because heavy duplicate flows make the threshold coarse.

**Key numbers.**
- Audit (`stage1_data_audit.json`): `total_seconds` 293; `peak_rss_mb` about 6,500 (6.5 GB).
- Unique feature vectors: 103,512 (UNSW) and 1,811,347 (CIC).
- 12,630 CIC vectors carry both labels (`duplicates_final_features`). They cover 7,610,570 rows, 44% of CIC flows.
- Two different attack rates:
  - **0.038 / 0.118** is the row share of each full dataset (slide 4: 3.8% / 12%);
  - **0.048 / 0.114** is the volume-weighted share in the seed-42 test part (`stage2_internal/results/summary.csv`).
- Internal test, seed 42, target 0.05, vw (`stage2_internal/results/summary.csv`):

  | Dataset | Model | Recall vw | FPR vw | AP vw |
  |---|---|---|---|---|
  | UNSW | LR | 0.183 | 0.0017 | 0.349 |
  | UNSW | RF | 1.000 | 0.0756 | 0.963 |
  | CIC | LR | 0.829 | 0.0534 | 0.866 |
  | CIC | RF | 0.959 | 0.0675 | 0.970 |

- RF home FPR vw over 5 seeds, target 0.05 (`robustness_seeds.csv`, `internal_test`). This is the left-column "7 of 10":
  - CIC: 0.053-0.097, above target in 5 of 5;
  - UNSW: 0.0045-0.174, above target in 2 of 5 (seeds 42 and 2).

## Slide 7. 4. Initial Implementation Progress: prototype and speed (35 s, cumulative 4:20, criterion 4)

**Say.** "Does the prototype actually work? Yes. This is a real alert from its log: score, threshold, model version, and the flow's ports. The ports are just context. The model never sees them. On a laptop, Random Forest handles one record end to end in 0.28 milliseconds. That's about 2,680 records per second. All ten broken records were rejected. And the alerts match offline scoring one hundred percent. So it works at home. But what happens when we move it? Over to Asset." [82 words]

**On the slide.**
- A dark log block with the first real line of `alerts.jsonl`.
- Below it, the median time per flow: LR 0.03 ms and RF 0.28 ms, plus RF 2,680 flows/s.
- The left column has "10/10 corrupt records rejected" and "100% alerts match offline scoring".

**In plain words.** One record passes the whole chain in about a quarter of a millisecond, so scoring is not the bottleneck on this hardware.

**Key numbers.**
- **Log block:** the first line of `experiments/demo_detector/alerts.jsonl`:
  - record 2;
  - score 0.9397 and threshold 0.0047, rounded to 4 decimals. Why the threshold is so low: Q8;
  - `model_kind` and `schema_hash` are left out of the block;
  - model `NF-UNSW-NB15-v2-rf-fpr0.05vw-seed42`;
  - ports 19249 → 21 (FTP).
- **Demo** (`demo_detector/summary.json`):
  - 5,000 replayed held-out UNSW records: 4,990 valid, 10 corrupt and rejected;
  - 2,176 alerts;
  - 100% agreement with offline batch scoring.
- **Benchmark**, a separate run (`stage4_bench/bench_rf.json`, `bench_lr.json`):
  - end-to-end p50: RF 0.280 ms (p99 1.060 ms), LR 0.029 ms;
  - streaming throughput: RF 2,680 and LR 30,314 records/s;
  - batch scoring of 5,000 records against one-by-one streaming (`inference_batch.records_per_sec_median` / `throughput_streaming.records_per_sec_median`):
    - RF 14,637 / 2,680 = 5.5×;
    - LR 911,943 / 30,314 = 30×;
    - batch is scoring only, with no validation or logging, while streaming is validation + scoring + threshold + JSONL write. So for LR most of the 30× is per-record overhead, not batching;
  - laptop: Intel Core i5-11300H, 7.8 GB RAM, Windows 10.

---

# Part 3 · Speaker 3: Asset (slides 8-10, about 1:40)

## Slide 8. 5. Expected Results: hypotheses and first transfer results (60 s, cumulative 5:20, criteria 4 and 5)

**Say.** "Thanks, Anastassia. That's exactly what we test, with two hypotheses. One: Random Forest wins at home, but its ranking lead may flip after the move. Two: the frozen threshold may miss its false-alarm target by a lot, and 'a lot' was fixed in advance: outside 2.5 to 10 percent. Here's the first evidence. Muted bars are home, bright bars the new network, nothing retrained. UNSW to CIC: Random Forest still catches 99 percent of attacks. Great? No. It also flags almost all normal traffic. An alarm flood. The other way round, it catches almost nothing. A silent detector. And ranking quality in the new network falls below the dashed line for both models. That's worse than random. Both hypotheses hold in all five random splits." [125 words]

**On the slide.**
- This is the one dark slide.
- Left column: H1 and H2, each with its verdict, "Supported · 5/5 splits".
- Right column: the figure, seed 42 at target 0.05, volume-weighted.
  - Muted bars are the home test; bright bars are the new network.
  - Only the bright bars carry labels.
  - The figure's key repeats "one split (seed 42) · by traffic volume".
- The AP panel shows only the new network. The dashed line is the attack share of the new network, i.e. the AP of a random ranking.

**In plain words.**
- A metal detector tuned at one airport either beeps at every passenger at the second airport or stays silent. Its idea of who is suspicious is worse than a coin flip.
- **False alarms** are the share of harmless traffic that rings the alarm, i.e. the analyst's load.
- **Ranking quality (AP)** shows how well a model puts attacks above normal traffic, whatever the threshold. If AP is below the share of attacks, the ranking is worse than random.

**Key numbers.** Sources: `stage3_transfer/results/robustness_seeds.csv` (rows with seed 42; `summary.csv` holds the same seed-42 runs).
- **Criteria, fixed before the runs** (`ROADMAP.md` section 0, team decision of 03.12.2026):
  - H1 is tested on the sign of AP vw (RF) − AP vw (LR).
  - H2: FPR vw outside [0.5 × target; 2 × target] = [0.025; 0.10] at target 0.05. Target 0.01 is the sensitivity check.
  - Full metric list: confusion matrix, Precision, Recall, F1, FPR, AP, attack rate of every split, per-family recall, latency, records/s.
- **Seed 42, target 0.05, external, vw:**
  - UNSW to CIC, RF: Recall 0.990 at FPR 0.9996; LR: Recall 0.006 at FPR 0.0025.
  - CIC to UNSW, RF: Recall 0.00001 at FPR 0.000005; LR: Recall 0.119 at FPR 0.161.
- **AP vw against the attack share:**
  - UNSW to CIC: LR 0.076, RF 0.068, attack share 0.118.
  - CIC to UNSW: LR 0.030, RF 0.021, attack share 0.038.
- **Over 5 seeds and targets 0.05 and 0.01 (H2):**
  - UNSW to CIC, RF: FPR vw 0.935-1.000.
  - CIC to UNSW, RF: FPR vw at most 0.0006, Recall vw at most 0.0005.
- **H1, RF − LR in AP vw over 5 seeds:**
  - home: +0.51…+0.87 (UNSW), +0.05…+0.10 (CIC);
  - new network: −0.008…−0.005 (UNSW to CIC), −0.010…−0.008 (CIC to UNSW).
  - The build script prints the same ranges into the slide notes.
- **Caveats:**
  - H1 is judged on AP vw. On unique vectors the UNSW to CIC sign of RF − LR depends on the seed (Q3), so say "by traffic volume" if asked.
  - "Below random" rests on AP below the attack share. External ROC-AUC vw is also below 0.5 in every run: 0.05–0.38 over 5 seeds and both targets (`robustness_seeds.csv`).
  - "Supported · 5/5 splits" means the pre-registered criterion holds in every split. The experiment itself is complete (slide 9: "Completed"). Only the wording of the conclusions in the thesis text is still to be agreed with the supervisor.
  - The section is called "Expected Results" because the template asks for it; this slide gives the hypotheses together with the first measured evidence for them.

## Slide 9. 6. Project Timeline (40 s, cumulative 6:00, criterion 6)

**Say.** "So what's next? We found the failure. Now we want to fix it. By the second pre-defense we'll add LightGBM and try few-shot adaptation: one to five percent labelled traffic from the new network, plus a recalibrated threshold. And we'll run the detector on a live test bench. Three roles for the three of us: Temirlan leads ML and adaptation, I handle the detector engine, and Anastassia builds the live network testbed. By the final defense: the thesis manuscript and a reproducible repository. Our aim is a detector that keeps its alarm target on a new network. Thank you!" [99 words]

**On the slide.**
- Four milestones on one axis: Completed (blue, done), 1st pre-defense (red, now), 2nd pre-defense and final defense (outlined, planned).
- Below: the team roles to the final defense — ML & Adaptation (`Rakhym T.`), Detector Engine (`Kurbanaliyev A.`), Live Network Testbed (`Petrova A.`).
- The left column states the aim and practical value: a detector that keeps its false-alarm target on a new network, with model and threshold chosen by the risk there.

**In plain words.** We found the illness; next we test a treatment, a small amount of local labels to re-tune the alarm, and try the detector on real, live flows.

**Key numbers.**
- Done: stages 1-4, December 2026.
- Thesis manuscript by 10 April 2027.
- 2nd pre-defense in March-April 2027 and final defense in May-June 2027, both to be agreed (`ROADMAP.md` section 3).
- Milestone texts:
  - "LightGBM; few-shot adaptation (1–5% target labels) + threshold recalibration";
  - "Thesis manuscript by 10 Apr 2027".
- **Planned** work (`ROADMAP.md`, plan to the 2nd pre-defense):
  - LightGBM;
  - few-shot adaptation on 1-5% labelled target traffic, with threshold recalibration;
  - the live test bench.
- "Families, ports: all splits": per-family recall and the port ablation already exist for seed 42 (stage 3, Q4). The plan extends them to all 5 seeds.

## Slide 10. References (not spoken; on screen during Q&A)

Click to this slide after "Thank you!" and leave it up for the questions.

**Sources.** The ten sources behind the problem statement, the model choice and the gap, in IEEE style, two columns:
- [1] Cantone et al.;
- [3] Al Lail et al.;
- [4] TAN-IDS;
- [5] Jin & Lee;
- [7] Apruzzese et al.;
- [8] Liu et al.;
- [14] D'hooge et al.;
- [25] Xu et al.;
- [43] Basak et al. (X-GANet);
- [45] Khan.

**Venues.** Authors, titles and years come from `literature_matrix.csv`. A venue is given only where the stored link shows it; [1], [7], [8] and [45] carry the year only:

| Ref. | Venue |
|---|---|
| [3] | *Future Internet* 15(7), 243 |
| [4] | PLOS ONE |
| [5] | *Electronics* 15(17), 3761 |
| [14] | *Sensors* 23(4), 1846 |
| [25] | arXiv:2403.01501 |
| [43] | *Applied Sciences* 15(9), 5002 |

**Note line.** The full 45-source review is in `docs/literature_matrix.csv`. The datasets are the Kaggle NetFlow v2 versions (dhoogla/nfunswnb15v2, dhoogla/nfcsecicids2018v2).

---

## Questions from the committee and answers

Most answers fit in 90 words. Q5 and Q12 start with a one-line short answer; the bullets under it are backup facts for follow-up questions.

Any speaker may answer; by default the speaker of the part the question is about.

**1. Why Logistic Regression and Random Forest, not boosting or deep learning?**
The aim is not the best model. We want to see what happens to a flexible model's advantage and to the threshold when the data source changes. That needs a contrasting pair: a linear baseline (LR) and a nonlinear ensemble (RF). Gradient boosting (LightGBM) is the planned next step. Here it would add a variable to the base experiment. CNN-LSTM needs sequences that one NetFlow record lacks; graph methods need IP nodes (`lit_review.md`, summary table).

**2. Why no IP addresses or timestamps?**
The dhoogla versions contain no IP addresses (`stage1_data_audit.json`: `missing_netflow_v2_columns`), and IPs would identify the testbed anyway. There are no time columns either, and row order is shuffled: observed family changes compared with a random order give a ratio of 0.92 (UNSW) and 1.00 (CIC) (block `order`). So a temporal split is impossible, and we use a grouped split by feature vector (D1).

**3. What about duplicates? Why is volume-weighted FPR primary, and is H1 robust on unique vectors?**
UNSW has 1,986,745 rows in 103,512 unique vectors; CIC has 17,129,715 rows in 1,811,347. FPR weighted by volume (vw) is the share of benign traffic raising alerts, i.e. analyst load, so it is primary. FPR on unique vectors (u) is stored too. H2 conclusions agree in both units. H1 is weaker on unique vectors: UNSW to CIC, AP(RF) − AP(LR) ranges from −0.008 to +0.013, and the sign depends on the seed. CIC to UNSW it is −0.023 to −0.020 (`robustness_seeds.csv`, `ap_u`).

**4. Why were ports excluded, and what did the ablation show?**
Ports can fingerprint the testbed and shortcut the label, so the base schema excludes them (D3). In the seed-42 ablation, internal AP vw changes by only −0.02 to +0.04, and ports do not rescue transfer. The one shift above the attack rate is CIC to UNSW with LR: AP vw 0.030 → 0.061 (attack rate 0.038), ROC-AUC vw 0.376 → 0.633. That is a weak signal, not a detector. The `L4_SRC_PORT` ablation is approximate (`stage3_transfer/results/*__ports__*.json`).

**5. Why is ROC-AUC below 0.5 under transfer?**
Short answer: the scores are not noise, they point the wrong way. The two datasets are trivially separable, and at least one kept feature means the opposite in the other network.
- **Not a bug.** Seed 42 external ROC-AUC vw: UNSW to CIC, LR 0.206 and RF 0.091; CIC to UNSW, LR 0.376 and RF 0.099; over five seeds 0.05-0.38. Model parameters have the same fingerprint before and after external scoring, and the threshold equals the validation threshold (`transfer_integrity`).
- **The domains are separable.** A Random Forest tells UNSW flows from CIC flows with AUC 0.999992 even without TTL (`stage1_data_audit.json`, `domain_separability.rf.no_ttl`, 200,000 flows per dataset).
- **A kept feature flips meaning.** `MIN_IP_PKT_LEN` alone separates the classes in UNSW with AUC 0.989 (`label_auc_univariate`) and is the second-largest weight of the UNSW LR, coef −6.16 on log1p-standardised input (seed-42 bundle, `portable.npz`). In UNSW, 52 B marks benign flows (89% of benign) and 40 B marks attacks (70%). In CIC, 40 B is the most common value of both classes, and 52 B appears in 27% of attacks (`top_values`). Its ablation (D4a) is planned for the 2nd pre-defense.
- **The ranking is inverted, not empty** (seed 42, target 0.05, `stage3_transfer/results/curves/*__external.csv`; a diagnostic that uses target labels). The best direct threshold catches at most 2.6% of attacks at FPR vw ≤ 5% (RF UNSW to CIC: 0.30%). Flagging *low* RF scores instead catches 78.2% (UNSW to CIC) and 72.2% (CIC to UNSW) at the same FPR. This is the score-orientation effect that Jin & Lee [5] diagnose. Picking the direction needs target labels, so it motivates few-shot adaptation; it is not a zero-shot fix.

**6. Is there data leakage?**
The split comes before any fitting. All rows of one feature vector fall into one part, and the overlap of validation and test vectors with train is 0. Imputer, scaler and model are fitted on train only; the threshold is chosen on validation only. Service fields, ports, the random `DNS_QUERY_ID` and testbed artifacts are excluded (TTL alone separates the classes in UNSW with AUC 0.994). Two full code and artifact audits confirmed zero blocking issues (`*__split.json`, `feature_vector_overlap_with_train`).

**7. Why does RF's home FPR exceed the 5% target in some splits?**
In seed 42, FPR vw on test is 0.0756 (UNSW RF) and 0.0675 (CIC RF) at target 0.05. Over 5 seeds CIC RF is always above (0.053-0.097), UNSW RF only in 2 of 5 (0.0045-0.174). Likely causes:
- heavy duplicate vectors landing in one split part;
- threshold granularity: the top benign vector holds 7.1% / 2.9% of benign volume, and the Kish effective n is 34.8 / 308.2.

Granularity cuts both ways: LR on UNSW lands at FPR 0.0017 with Recall 0.183.

As a control, UNSW to CIC RF external FPR (at least 0.935) is about five times the highest internal UNSW FPR over the seeds (0.174) (`robustness_seeds_agg.csv`).

**8. Why is the threshold in the alert example 0.0047?**
Short answer: nobody picked it by hand. It comes out of our fixed rule: on UNSW validation, take the cut-off that catches the most attacks while false alarms, by traffic volume, stay at or below 5%. Random Forest gives many normal flows a score of exactly 0, so even a very low cut-off separates them. On validation it catches all attacks (Recall 1.0) at 1.35% false alarms. The value 0.0047 means nothing on its own; what is fixed is the rule (`demo_detector/summary.json`: threshold 0.0046847, `val_recall` 1.0, `val_fpr` 0.0135).

**9. The demo raised 2,176 alerts, 43.6% of the valid records, while UNSW has only 3.8% attacks, and 13% false alarms. Is the detector broken? And what are the benchmark's limits?**
No. The replay is not raw traffic: it samples unique test feature vectors, where attacks are far more common. Of the 4,990 valid records, 35.2% are attacks. The 2,176 alerts are 1,754 true attacks (all of them: Recall 1.0) plus 422 false alarms: Precision 0.806, FPR 0.130. The 5% rule counts by traffic volume; the demo counts each unique record once, so the two rates are not comparable. Benchmark limits: replay of unique vectors, no fsync, one process, no parsing or live capture (`demo_detector/summary.json`; `bench_*.json`, `limitations`).

**10. How does this differ from TAN-IDS [4]?**
TAN-IDS [4] uses UNSW-NB15 and NF-CSE-CIC-IDS2018 with direct transfer (RF, XGBoost, MLP and a light FlowTransformer) in an 8-feature common NetFlow space. As summarised in our literature matrix, it does not use an LR baseline and evaluates fine-tuning on 5% labelled target data rather than a frozen source-validation threshold. Its results above 95% come after fine-tuning on 5% labelled target data. Our setting is strictly zero-shot with a frozen threshold, so, to our knowledge, the gap stands (`lit_review.md`; `literature_matrix.csv`).

**11. What is the practical value, and why LightGBM and few-shot adaptation next?**
A threshold chosen on one network did not carry over to the other. In one direction it floods the analyst with false alarms (FPR vw up to about 1); in the other it misses almost all attacks. The protocol and prototype let a team check a model and threshold before deployment. Next we test a treatment:
- LightGBM as a stronger tabular model;
- few-shot adaptation on 1-5% labelled target traffic plus threshold recalibration (Q5: the target ranking is inverted, so a few labels may fix its direction);
- a live bench (NetFlow collector → detector → alert log).

All of this is planned, and the dates are to be agreed.

**12. Why is the model fitted without weights, while the threshold and the metrics are weighted by traffic volume?**
Short answer: we fit on the distinct patterns, and we judge the detector by the load it puts on the analyst.
- `fit()` sees each unique (features, Label, Attack) row once, with no sample or class weights (`src/nids/split.py`, `src/nids/models.py`, `experiments/stage2_internal/run.py`). Otherwise a few giant duplicate vectors would dominate training: UNSW has 1,986,745 rows but only 103,512 unique vectors.
- The threshold and the evaluation use the `count` weights, because every repeated flow that raises an alert costs the SOC analyst time. That is FPR vw.
- Label-conflicting vectors: the same feature vector can be benign and attack at once (12,630 CIC vectors covering 44% of CIC flows). In `fit()` each label of such a vector counts once; by volume, the larger copy dominates. This adds to the threshold coarseness in Q7.
- Planned check: retrain with `sample_weight=count` (optional item in `ROADMAP.md`) before the 2nd pre-defense.

---

## Coverage checklist for `docs/predefense_criteria.md`

| Requirement | Slide(s) | Artifact |
|---|---|---|
| 1. Relevance, goal and tasks | 2 (title: 1) | `ARCHITECTURE.md` section 1 |
| 2. Literature review, summary table by method class | 3 (+ references: 10) | `lit_review.md`, `literature_matrix.csv` |
| 3. Methodology, stack, leak-free protocol, AP apart from the threshold | 4 (protocol, data, what we measure), 8 (AP panel) | `ARCHITECTURE.md` sections 8-9 |
| 4. Initial implementation: architecture, repository structure, what is done | 5 (architecture, `src/nids/`), 6 (audit, baselines), 7 (prototype, real alert, speed), 8 (transfer results) | `stage1_data_audit.json`, `stage2_internal/results/`, `demo_detector/`, `stage4_bench/` |
| 5. Hypotheses H1, H2, planned metrics, practical value | 3 (gap), 8 (hypotheses + first results), 9 (practical value) | `lit_review.md` |
| 6. Timeline with dates to the 2nd pre-defense and the final defense | 9 (+ team roles) | `ROADMAP.md` section 3 |

**Readiness checklist.**
- Documents: `ARCHITECTURE.md` and `ROADMAP.md` (slides 5, 9).
- Data audit: `stage1_data_audit.json` (slide 6).
- Code: `src/` and the demo (slides 5, 7).
- Slides and script: `docs/predefense1_en.pptx` and this file.

**Note.**
- The deck is `docs/predefense1_en.pptx`. `docs/predefense1_en.pdf` is a font-safe PDF copy (LibreOffice export). `predefense_criteria.md` points to these files.
- The deck follows the structure of the Astana IT University presentation template: section titles and title-slide fields.
- Visual style: an editorial layout on off-white paper (one dark slide); Times New Roman for titles and big numbers, Arial for text, Consolas for the alert log.
- The logo `docs/assets/aitu_logo.png` is extracted from the template by `scripts/extract_aitu_logo.py`.
- The Russian v1 deck and theses were removed; the talk is given in English.
