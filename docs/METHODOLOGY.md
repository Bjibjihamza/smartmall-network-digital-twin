# Experimental methodology

This document summarises how the SmartMall results were obtained, step by step. Each step names the record that holds its full details (in French, under [`enterprise_study/`](enterprise_study/)) and the committed data it produced. The [academic report](../report/Rapport_SmartMall_BJIBJI_ELBOOK.pdf) gives the complete scientific discussion.

The experimental stages are numbered 4 to 7. File names such as `dataset_5_2.py` or `model_6_3.py` refer to them.

## 1. From design to emulation

1. **Reference design.** The Cisco Packet Tracer mock-up and its specification were compared with what the emulator can do ([`TOPOLOGY_REFERENCE.md`](enterprise_study/TOPOLOGY_REFERENCE.md)).
   - The design topology v1 keeps the Cisco core and adds justified extensions, each one traced as a deviation E-xx ([`TOPOLOGY_PROPOSAL.md`](enterprise_study/TOPOLOGY_PROPOSAL.md), [`DECISIONS.md`](enterprise_study/DECISIONS.md)).
   - Every statement is tagged as a documented fact, a deduction or a design hypothesis.
2. **Diagnostic targets.** The topology has 80 wired elements; 77 are targets, the 3 ISP-side elements excluded ([`TARGET_CATALOG.md`](enterprise_study/TARGET_CATALOG.md)).
3. **Healthy operation first.** Each business usage was emulated and proven to work, on its own and then all four together, twice from a clean state, before any fault was injected ([`HEALTHY_OPERATION.md`](enterprise_study/HEALTHY_OPERATION.md) and the five trial reports). The evidence is in `data/validation/enterprise_*_trial/`.

## 2. Faults and collection protocol

1. **Fault catalogue.** 272 scenarios were generated per role and zone; 213 were kept and 59 excluded with their reasons. The ground truth of each scenario is kept apart from the measurements the diagnostic may use ([`FAULT_CATALOG.md`](enterprise_study/FAULT_CATALOG.md), [`catalog.json`](enterprise_study/fault_catalog/catalog.json)).
2. **Pilots.** Eight pilots injected 10 faults on 9 targets of the integrated topology.
   - A prediction was written before each run. All 10 faults were detected and the return to normal was checked.
   - The pilots corrected the catalogue in three places ([`FAULT_PILOTS_4_3.md`](enterprise_study/FAULT_PILOTS_4_3.md)).
3. **Protocol.** This step defined the model inputs (probes, service logs, interface, NAT and ACL counters) and their availability mask ([`FAULT_PROTOCOL_4_4.md`](enterprise_study/FAULT_PROTOCOL_4_4.md)).
   - It also pre-registered a decision rule for loss faults, then ran a 1/3/5 % loss sweep.
   - It produced a costed campaign plan with a train/test split at trial level ([`plan.json`](enterprise_study/phase5_plan/plan.json)). Test B reserves 5 targets that the training part never sees.
4. **Pre-production.** 37 trials at two activity levels checked the collector, the out-of-band management network and the attribution of events to windows ([`PREPRODUCTION_5_1.md`](enterprise_study/PREPRODUCTION_5_1.md)).
   - Results: 33/33 faults detected, 0/78 false alarms, and 14 deviations corrected before the campaign.

## 3. Campaign and dataset

The campaign ran the 522 trials of the frozen plan in 10 h 30 min ([`DATASET_5_2.md`](enterprise_study/DATASET_5_2.md)).

- **Trial structure.** Each trial produces three 16-second windows: healthy, fault and restored. There are 77 fault scenarios on the 34 targets that can be emulated, plus healthy trials, at two activity levels (T1 low, T2 high).
- **Quality controls.**
  - Every expected window is present.
  - No event is attributed to the wrong window, and the injection → measurement → restoration order holds.
  - No injection marker appears in the inputs.
  - The partitions match the plan.
  - Restored windows where the fault persisted are flagged (`retablissement_effectif = false`, 6 windows) and excluded from the healthy examples.
- **Files.** Inputs and ground truth are in separate files, in the same order. One deterministic raw archive per trial allows the dataset to be rebuilt byte for byte (`scripts/dataset_5_2.py restore` / `build`).

| Partition | Faulty windows | Healthy or restored windows | Purpose |
|---|---:|---:|---|
| Training (319 trials) | 276 | 677 (4 excluded) | model fitting, cross-validation, threshold |
| Test A | 138 | 325 | new trials, targets known from training |
| Test B | 48 | 96 | 5 targets never seen in training |

## 4. Models

All model comparisons use only the training partition. They rely on two cross-validations:

- **CV-E**, grouped by trial;
- **CV-C**, with targets held out (an estimate for unseen targets).

| Stage | Approach | Main result (training partition only) | Record |
|---|---|---|---|
| 6.1 | Rule system (a priori, stage 4.4) | baseline | [`MODELS_6_1.md`](enterprise_study/MODELS_6_1.md) |
| 6.1 | Logistic-regression detection | recall 100 %, 0.15 % false alarms | idem |
| 6.1 | Random-forest localisation over candidate causes | CV-E Top-1 76.8 %, but CV-C Top-1 29.3 % | idem |
| 6.2 | Random forest with liveness, service and topology features | CV-C Top-1 39.1 %, Top-3 93.1 % (rules 38.6 / 58.7 %) | [`MODELS_6_2.md`](enterprise_study/MODELS_6_2.md) |
| 6.2 | Small graph neural network on the topology graph, same folds | CV-C Top-1 22.5 %, Top-3 77.2 %: not kept | idem |

- **Error audit.** A measure-level audit of the 6.2 errors found that 93 of the 168 remaining Top-1 errors are cause pairs whose measurements are identical, for example a device off and its access cable cut. Fourteen such pairs were declared, and the output returns them together.
- **Frozen pipeline (stage 6.3).** The pipeline below was frozen in its own commit, before tests A and B were read ([`MODELS_6_3.md`](enterprise_study/MODELS_6_3.md)):
  - detection: logistic regression with C = 10 and threshold 0.001641;
  - localisation: the 6.2 forest with 200 trees, depth 12, at least 3 examples per leaf and seed 0, trained once on the 276 faulty training windows;
  - the healthy reference values used by the features, stored as `reference_saine.json`.
- **Threshold rule, announced in advance.** Over the grid of C values, take the highest minimum recall across CV-E and CV-C, with at most 1 % false alarms in each. C = 10 wins one fault in CV-C, at a threshold close to the 1 % limit. The choice was not revisited after testing.
- **Integrity.** The manifest records the SHA-256 of the artefacts, of the feature code (`scripts/model_6_3.py`, `train_6_1.py`, `train_6_2.py`, `enterprise_diagnostic_inputs.py`, `enterprise_fault_pilots.py`) and of the dataset files. Evaluation and inference refuse to run if any of them changed.

## 5. Evaluation

Tests A and B were measured **once**, with the rule system measured on the same windows.

| Metric | Test A | Test B |
|---|---|---|
| Detection recall | 138/138 | 48/48 |
| False alarms | 3/325 (0.92 %), of which 0/51 on healthy trials | 0/96 |
| Localisation Top-1 / Top-3 | 78.3 % / 100 % | 79.2 % / 100 % |
| Indistinguishable-group score (true cause in the grouped output) | 97.1 % | 91.7 % |
| Mean causes returned | 1.36 | 1.38 |
| Rules Top-1 / Top-3 | 38.3 % / 57.6 % | 57.3 % / 81.3 % |

- Because detection missed no fault, the end-to-end scores equal the localisation scores given a fault.
- **Test B versus CV-C.** Test B is better than the CV-C estimate. This is consistent with its composition: its five targets belong to families well represented in training, while CV-C also held out DSW-1 and R-EDGE, which alone carry entire families. Test B has 8 scenarios, so its estimate is uncertain.
- **Not computable on test B.** Test B contains no healthy trials, so its false-alarm rate on healthy trials cannot be measured, and none of its targets is on DSW-1 or R-EDGE.

The entry point reproduces the frozen predictions exactly on the 609 windows of A and B: score, decision, top-10 causes with scores, and the grouped output ([`DIAGNOSTIC_6_4.md`](enterprise_study/DIAGNOSTIC_6_4.md), [`verification.json`](../data/results/enterprise_6_4/verification.json)).

## 6. Integration into the digital twin

- **Replay (stage 7.1).** Recorded windows of tests A and B are replayed through the same `Diagnostician`, with the ground truth served apart ([`REPLAY_7_1.md`](enterprise_study/REPLAY_7_1.md)).
- **Live (stage 7.2).** Windows from the continuous collector are diagnosed on arrival ([`LIVE_7_2.md`](enterprise_study/LIVE_7_2.md)).
- **Long sessions and cycles.** Their measurements and the investigation of live alerts are in [`LIVE_EVALUATION.md`](LIVE_EVALUATION.md).
