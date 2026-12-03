# P4 baselines on the location splits (SMALL): comparison protocol

**Status:** frozen on 2026-12-02, before any `S3_location` or `S3_grouped_G1G2` outer-test score was
computed. Machine-readable version: [`configs/p4_baselines_small_location.json`](../../configs/p4_baselines_small_location.json)
(contract `p4-baselines-v2`). Runner: `scripts/run_p4_location.py`.

## What stays frozen

Contract `p4-baselines-v1` ([P4_BASELINE_CONTRACT.md](P4_BASELINE_CONTRACT.md)) is not edited.
v2 inherits from it, unchanged:

- the data, profiles and candidates;
- the selection rules, metrics and pessimistic tie policy;
- the seed and every method B0–B3.

The v2 runner imports the v1 runner's classes and functions rather than copying them. It refuses
to start if the v1 config, the v1 runner, `benchmark.py` or `tomography.py` differ from the
SHA-256 pinned in the v2 config.

The completed v1 S1 run (`data/results/p4_baselines/small_dataset_v2/S1_repetition/`) is never
written. v2 also scores S1 so that the frequency baseline sits next to B1 and B3 on the same
folds. That rerun must reproduce the v1 per-sample rows of every v1 method exactly; any
difference stops the run.

## Outer and inner splits

| Split | Manifest | What is held out |
|---|---|---|
| `S1_repetition` | `data/splits/small_dataset_v2/splits.csv` | one repetition group; every target is seen in training |
| `S3_location` | same file | a set of fault targets, under every family; no test target is a fault target in training |
| `S3_grouped_G1G2` | `data/splits/small_dataset_v2/S3_grouped_G1G2/splits.csv` | the same, with targets that share an official G1+G2 structural set held out together |

Inner folds come from `data/eval_meta/small_dataset_v2/inner_validation.csv`, using the rows of the
same split and outer fold. In S3 they hold out structural target groups (`holdout_group`), so
selection also faces unseen targets. A family with fewer than 2 groups in training falls back to
repetition groups (`fallback_repetition`), and NONE experiments follow their repetition. Every
inner fold must split the outer-training experiments, and the validation sets must cover them
exactly once.

## Methods

Same-input methods, per profile (`G1+G2` primary, `G1` ping-only):

- B0 rules
- B1 LR / RF / GB
- B2 z-score
- B3 LR / GB
- **F0_freq** (new): the training-fold target frequency.

| Method | Can score a target never faulted in training? |
|---|---|
| B0 rules, B2 z-score | yes (no target classes); B0 on `G1` scores hosts only, as in v1 |
| B3 local | yes: one shared model per (sample, candidate) row, no candidate identity |
| B1 tabular | **no**: a 13-way classifier only outputs the target classes it was trained on; others score 0 |
| F0_freq | **no**: a candidate never faulted in training has count 0 |

**F0_freq:**
- **Score:** each candidate's score is its number of active outer-training samples as a target. The score is the same for every sample.
- **Candidates and ties:** same 13 candidates and same pessimistic tie policy as the other methods.
- **Detection:** none, so its detection metrics are empty.

It measures how much of a method's exact Top-1 a class-frequency prior alone can reach.

**What S3 implies for B1 and F0_freq:** in both S3 splits every test target is unseen, so the
true target always scores 0. Under the pessimistic tie policy its rank is 13, giving Top-1 =
Top-3 = 0 and MRR = 1/13 by construction. These rows are flagged *closed-set* in every S3 table.
They are a limitation of the method, not a result about the data.

**B2 tomography** reads per-pair probes (`pair_window.csv`), not the exports. It stays a separate
`pair_G1` reference table and is never ranked against the same-input methods.

## Metrics

**Headline numbers:** exact Top-1, Top-3 and MRR on every active window (pessimistic ties),
detection recall, and false alerts separately on NONE and on recovered windows. As in v1.

**Breakouts**, each with its own sample count, never folded into the headline numbers:

| Breakout | Samples |
|---|---|
| ambiguous | active windows whose experiment's official structural set (`set_device_G1G2`, `set_device_G1`, `set_pair_G1`) holds more than one candidate |
| unambiguous | set of size 1 |
| family absent | active windows whose fault family has no experiment in that fold's outer training (SMALL: `S3_location` fold 1 and `S3_grouped_G1G2` fold 2 lack `LINK_BANDWIDTH`) |
| unscorable target | active windows whose target the method cannot score in that fold (closed-set rule) |

Ambiguity-set hit (every candidate tied at the top is in the structural set) is reported for every
breakout. As an empirical check, candidates whose score is identical over all test samples of a
fold are listed for every method.

Reporting is per outer fold with counts, and as mean ± std over the 3 folds. `COMPARISON.md` puts
F0_freq, B1_RF and B3_GB side by side on all three splits and both profiles, with the tomography
reference apart.

## Out of scope

GNN training, LARGE, S2, family-classification metrics, G1+G2+G3.
