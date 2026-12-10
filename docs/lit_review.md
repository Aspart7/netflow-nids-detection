# Literature Review on Network Intrusion Detection Methods

> All 45 primary sources `[1]–[45]` and exact unrounded metrics reported in those publications are recorded in [literature_matrix.csv](./literature_matrix.csv). Numeric values in the prose below are rounded consistently (3 decimal places for ratios, or 0.1–0.01% for percentages).

Research on Network Intrusion Detection Systems (NIDS) shows that model performance depends heavily on both the learning algorithm and how evaluation splits are constructed. When evaluated on traffic from the same source distribution, models often achieve very high F1 and Matthews Correlation Coefficient (MCC) scores; however, when tested on a different traffic source, detection degrades on several attack families and the false positive rate (FPR) shifts even when the decision threshold is kept fixed. For a practical system, algorithm selection must therefore be justified by both internal and external cross-dataset validation as well as prototype latency measurements. This review covers classical, deep neural, graph-based, and adaptive methods across datasets, problem formulations, and evaluation protocols [1, 4, 5, 14, 43, 45].

## Problem Formulation and Traffic Representation

An NIDS monitors network traffic and raises alerts on suspicious activity. In supervised settings, binary detection distinguishes benign from malicious traffic, whereas multiclass classification additionally identifies the attack family. The impact of task granularity is evident on `CICIoT2023`: for Random Forest, the authors report `F1 = 0.965` on 2 classes, `0.719` on 8 classes, and `0.714` on 34 classes. Binary detection accuracy therefore cannot be extrapolated directly to attack-type classification [3, 10, 18, 36].

Anomaly detection targets deviations from learned baseline behavior. Detecting previously unseen attack families should be evaluated explicitly by holding out entire attack families from training data. Khan compares internal testing, unseen-family holdout, and external dataset transfer [45]. Hore et al. study sequential detection and adaptation to novel cases [20]: their reported `Accuracy > 98%` on the `CSE-CIC-IDS2018` Botnet scenario applies to the stage *after* retraining. Such results measure post-adaptation quality rather than zero-shot detection of unknown families prior to label acquisition [15, 20, 45].

The input traffic representation shapes prototype requirements. Flow-based representations summarize aggregate session statistics such as duration, packet counts, and byte volumes. Packet-level approaches use packet ordering, while payload inspection requires access to packet contents. Kiflay et al. combine six flow features with the first 32 bytes of payload [42], expanding the feature space at the cost of payload visibility. NetFlow metadata suits our project because it enables cross-dataset evaluation on harmonized flow statistics without inspecting payloads, though metadata alone does not guarantee high detection rates on encrypted attacks [4, 7, 25, 42].

## Comparison of Detection Methods

Classical tabular models operate directly on flow features and serve as natural baselines. Al Lail et al. report `macro-F1 = 97%` for Random Forest on `CIC-IDS2017` [3]. Panwar et al. compare eight supervised classifiers with feature selection and scaling [17], while Kabir et al. apply stacking and feature selection on `UNSW-NB15` [19]. Araújo et al. report stacking of gradient boosting models with `F1 = 93.7%` on `CIC-UNSW-NB15`, `78.1%` on `HIKARI-2021`, and `95.6%` on `UNR-IDD` [30]. However, single-corpus scores do not predict how one trained model behaves under direct cross-dataset transfer [3, 17, 19, 30].

Preprocessing choices strongly affect model comparisons. Talukder et al. combine oversampling of rare classes with cluster-based feature embedding and PCA across `UNSW-NB15`, `CIC-IDS2017`, and `CSE-CIC-IDS2018` [6]. Liu and Wu apply sparse autoencoders, undersampling, and Borderline-SMOTE, noting limited gains on minority classes [24]. In a rigorous experiment, train/test splitting must strictly precede fitting transforms or resampling; otherwise test statistics leak into the training pipeline, and test-set class balancing distorts operational false-alarm load estimates [6, 24, 36, 45].

CNN–LSTM hybrids and attention architectures extract spatial and sequential patterns from traffic representations. Halbouni et al. report binary `Accuracy = 99.59%` on `CIC-IDS2017` and `93.68%` on `UNSW-NB15` using a three-layer CNN–LSTM [10]. Other studies add bidirectional LSTMs, RFE feature selection, self-attention, or Bayesian hyperparameter optimization [2, 11, 12, 13, 40]. When interpreting such results, one must examine what defines the input sequence: when each record represents a single aggregated flow, applying recurrent architectures requires explicit sequence justification and comparison against tabular baselines [2, 10, 11, 12, 13, 40].

Transformer models are used both as direct flow classifiers and for representation transfer. IDS-INT combines transformer representation transfer with CNN–LSTM and SMOTE [22]. Long et al. evaluate a Transformer encoder on `CSE-CIC-IDS2018` [23], and Liu and Wu pair an improved Transformer with an autoencoder and hybrid sampling [24]. In a two-stage pipeline, Hewapathirana passes the binary score into a multiclass stage [18]. Multi-stage architectures and representation transfer add components whose individual contributions must be isolated, and transfer conditions depend on target-label availability [18, 22, 23, 24].

Graph Neural Networks (GNNs) capture relationships between hosts and flows. Xu et al. apply self-supervised graph contrastive learning on NetFlow graphs [25], Altaf et al. combine spectral and spatial multigraph convolutions [26], and X-GANet fuses graph structure with flow attributes [43]. While modeling network topology is promising, operational costs depend on graph construction, batch size, and GPU/RAM budgets: due to dataset scale, Xu et al. sampled `5%` of `NF-CSE-CIC-IDS2018-v2` [25]. GNNs should be benchmarked against flow baselines on both accuracy gain and graph-building cost [25, 26, 33, 43].

Explainability (XAI) and online adaptation address complementary requirements. SHAP, LIME, permutation importance, and dependence plots help audit whether a model relies on testbed artifacts [27, 28, 29]. Federated learning studies distributed updates across heterogeneous clients [31, 32], while dynamic ensembles, continual learning, conformal drift detection, and reinforcement learning (RL) target distribution shift over time [37, 38, 39, 41]. In chronological simulation, ADAWU-IDS did not achieve a statistically significant F1 gain over static LSTM [37], and FADES evaluates drift adaptation in simulated streams [39]. These methods belong to a subsequent adaptation stage once baseline zero-shot transfer behavior is quantified [27, 28, 29, 31, 32, 37, 38, 39, 41].

### Summary Comparison of Method Families

| Method Family | Representative Works | Strengths | Limitations / Risks | Role in Our Project |
|---|---|---|---|---|
| **Classical Tabular** | Logistic Regression, Random Forest, boosting [1, 3, 4, 17, 19, 30] | Native fit for tabular NetFlow; fast CPU inference; transparent leakage and threshold control | Sensitive to cross-network feature shift; trees may overfit testbed artifacts | **Core choice:** `LR` (linear baseline) vs `RF` (nonlinear ensemble) |
| **CNN–LSTM / Attention** | CNN–LSTM, CNN–BiLSTM, Attention–CNN–LSTM [2, 10–13] | High in-domain accuracy; captures local and sequential patterns | Single NetFlow records lack natural sequence structure; higher inference cost | Excluded: redundant for standalone flow records |
| **Transformer / 2-stage** | FlowTransformer, IDS-INT, SAE+Spark [4, 5, 18, 22–24] | Flexible feature representations; embedding transfer | Many hyperparameters and stages; still degrades under zero-shot shift without target labels | Excluded: obscures isolation of threshold-shift effects |
| **Graph Neural Networks** | NEGSC, Multigraph NN, X-GANet [25, 26, 33, 43] | Captures host topology and multi-flow relations | Requires graph construction and IP nodes; high RAM/GPU cost | Excluded: incompatible with IP-free stateless flow scoring |
| **Adaptive / FL / XAI** | ADAWU-IDS, FADES, RepShield, PerFedHypID, SHAP [27–29, 31, 37–39, 41] | Addresses concept drift, privacy, and explainability | Requires new labeled target data, feedback loops, or high overhead | Next phase (post zero-shot baseline evaluation) |

## Datasets and Comparability

`CIC-IDS2017`, `CSE-CIC-IDS2018`, and `UNSW-NB15` are widely used benchmarks for NIDS comparison and transfer studies. However, Liu et al. uncovered systematic flaws in traffic generation, CICFlowMeter feature extraction, and labeling across both CIC corpora [8], prompting Cantone et al. to include corrected LycoS variants in their cross-dataset study [1]. Reproducible experiments must therefore document exact dataset versions and feature schemas. Legacy sets like `NSL-KDD` and `KDD Cup 99` provide historical baselines but limit conclusions for modern traffic [1, 3, 8, 11, 15, 17, 19].

IoT and IIoT benchmarks broaden device and protocol diversity. A survey of 74 public IoT datasets documents substantial differences in topology, protocols, and traces [34]. `Edge-IIoTset` combines network traffic with host logs and alerts [35], while `CICIoT2023` spans 105 devices and 33 attack scenarios [36]. Cross-testing across such heterogeneous sets alters devices, attack mixes, and base rates simultaneously, making it hard to isolate a single cause of degradation [9, 28, 34, 35, 36].

Frameworks such as XeNIDS and TAN-IDS demonstrate cross-source evaluation via schema unification [4, 7]. XeNIDS evaluates cross-dataset generalization across `UNSW-NB15`, CIC corpora, and IoT datasets [7], while TAN-IDS tests direct transfer, mixed training, and few-shot adaptation in an 8-feature NetFlow space [4]. Even under a harmonized schema, field definitions, units, aggregation rules, and label semantics must be verified. Temporal transfer in Elangovan et al. follows corpus release chronology [9], while Alalisalem et al. examine inter-day shift within `CIC-IDS2017` under domain adaptation [16].

## Limitations of Existing Evaluations

In-domain splits measure generalization only within one collection environment. Cantone et al. observed `MCC > 99.6%` in 9 of 16 internal experiments, whereas cross-dataset mean `MCC` dropped to `40.24%` (`CSE-CIC-IDS2018 -> CIC-IDS2017`) and `10.83%` (`LycoS-17 -> LycoS-18`) [1]. D'hooge et al. showed that sensitivity to domain shift varies widely by attack family, with web-attack `F1` dropping from `> 90%` to `10–70%` even in the best-generalizing models [14]. This justifies retaining original attack-family labels for error analysis even in binary classification [1, 8, 14].

A distinct limitation concerns operational threshold transfer. Jin and Lee fixed thresholds on source validation at `FPR = 5%` and evaluated unchanged on external datasets [5]. For XGBoost (`Rich-64` features) in `CIC-IDS2017 -> HIKARI-2021`, they observed `PR-AUC = 0.095`, `Recall = 0.108`, and actual `FPR = 0.189`; in the reverse direction under the transferred threshold, both `Recall = 0.000` and `FPR = 0.000`. A single thresholding rule can thus cause either severe false-alarm floods or complete attack blindness depending on transfer direction. In TAN-IDS, fine-tuning on `5%` labeled target data raised attack `Recall` and `macro-F1` above `95%` [4], which relies on target-label access. In Khan, recovering `Recall` via anomaly detection likewise increased false positives [45].

High `Accuracy` depends heavily on class balance, and macro averages hide weak classes. X-GANet reports `99.8%` overall `Accuracy` alongside `75.8%` `F1` on XSS [43]. Almuhanna and Dardouri report `Accuracy = 1.000` on a balanced 12-class test set while noting the absence of zero-day evaluation and protocol mismatches [44]. For imbalanced security data, `Precision`, `Recall`, `F1`, `FPR`, and attack base rate must be reported together because `Precision` depends directly on the attack prevalence [14, 36, 43, 44].

Latency metrics also depend on measurement boundaries. X-GANet reports `2.10 ms/flow` on an Intel i7-7700K and `0.55 ms/flow` on a GTX 1080 Ti at batch size 1024 [43]; Alashjaee reports `< 35 ms` inference latency and `> 1200 records/s` [12]; Ciric et al. integrate live capture, flow extraction, and alerting in a virtual testbed [21]. Pure model inference on pre-computed features measures only one pipeline stage; a prototype must separately measure end-to-end record handling latency through alert logging [12, 21, 42, 43, 44].

## Research Gap and Hypotheses

Prior studies examine cross-dataset benchmarks, threshold transfer, unseen-family holdout, and target-domain adaptation, yet differ in dataset pairs, feature spaces, model sets, and target-label access. It remains open how `Recall` and actual `FPR` change for `Logistic Regression` and `Random Forest` across **both zero-shot directions** between `NF-UNSW-NB15-v2` and `NF-CSE-CIC-IDS2018-v2` when features are harmonized under NetFlow v2, thresholds are frozen on source validation, and the target dataset is used strictly for evaluation — and whether model quality justifies measured prototype latency [1, 4, 5, 7, 9, 14, 25, 45].

**Testable Hypotheses:**
1. **H1 (Generalization of nonlinear models):** The in-domain accuracy advantage of a more flexible nonlinear model (`Random Forest`) over a linear baseline (`Logistic Regression`) may not survive transfer to an external traffic source.
2. **H2 (Operational threshold drift):** Actual external `FPR` under a threshold frozen on source validation can drift substantially beyond the target limit — either upward (causing a false-alarm flood) or downward (causing missed attacks).

Both hypotheses are evaluated independently in both directions (`NF-UNSW-NB15-v2 -> NF-CSE-CIC-IDS2018-v2` and `NF-CSE-CIC-IDS2018-v2 -> NF-UNSW-NB15-v2`) [1, 4, 5, 14, 45].

## Justification of the Thesis Approach

The project builds a binary NIDS prototype operating on NetFlow v2 flow metadata using `NF-UNSW-NB15-v2` and `NF-CSE-CIC-IDS2018-v2`. Prior to training, schema auditing verifies feature names, data types, value ranges, and semantics, and maps labels to `Benign` (`0`) and `Attack` (`1`). Service identifiers, host IDs, and testbed/dataset artifacts are excluded from model inputs, while original attack categories (`Attack`) are retained separately for per-family miss analysis [4, 7, 8, 14, 25, 45].

`Logistic Regression` serves as an interpretable linear baseline, while `Random Forest` tests whether modeling nonlinear feature interactions improves generalization under identical conditions. Restricting the core comparison to these two contrasting models cleanly isolates model-complexity effects under domain shift (gradient boosting is planned as a Stage 2 extension).

Each source corpus is partitioned into `train`, `val`, and `test` sets **prior** to fitting any feature transforms. Where reliable timestamps or group identifiers exist, they govern the split; where absent in the release, a group-aware split stratified by attack family is used and explicitly documented. Operating thresholds are chosen on source `val` by a single rule (maximum `Recall` at target `FPR`) and transferred unchanged alongside the fitted preprocessor [1, 3, 4, 5, 7, 45].

Every internal and external test reports confusion matrices, `Precision`, `Recall`, `F1`, `FPR`, `Average Precision` (`AP`), `attack_rate`, and per-family `Recall`. Comparing `AP` against thresholded metrics separates ranking collapse from threshold miscalibration [1, 5, 8, 14, 36, 45].

The detector prototype ingests flow records, validates required fields, computes scores, compares against the frozen threshold, and logs alerts with score, threshold, and model version. Inference latency, end-to-end handling latency, and throughput (`records/sec`) are measured on fixed hardware during held-out flow replay. Live packet capture and flow aggregation are separated as a dedicated future-stage integration task [12, 21, 42, 43, 44].

## Conclusion

The literature shows that complex deep and graph-based architectures achieve strong in-domain accuracy, but practical gains depend heavily on input representation, computational overhead, and evaluation rigor. This thesis therefore motivates a stateless NetFlow v2 detector comparing two clean tabular baselines (`LR` and `RF`) under bidirectional zero-shot transfer with a frozen threshold, selecting models jointly by detection recall, false-alarm stability, and measured prototype latency [3, 4, 5, 7, 14, 21, 25, 43, 45].

---

### Final Thesis-Manuscript Notes (TODO Before Final Defense)
- [ ] Cite the original NetFlow v2 benchmark paper (Sarhan et al., 2022) as `[46]` when detailing the `NF-UNSW-NB15-v2` / `NF-CSE-CIC-IDS2018-v2` schema.
- [ ] Replace the working Scribd URL in row `[19]` with the official IEEE Xplore DOI in the final bibliography.
- [x] Finalize and verify the actual `train/val/test` split strategy from Stage 1 (`experiments/stage1_data_audit.json`) — implemented as group-aware stratified 60/20/20 split in `src/nids/split.py`.
