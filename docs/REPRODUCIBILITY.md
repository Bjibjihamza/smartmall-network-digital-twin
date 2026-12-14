# Reproducibility

Everything needed to check the published results is in the repository. The only exceptions are the raw VM archives of the live sessions (§5).

All commands run from the repository root, with the environment of [`OPERATIONS.md`](OPERATIONS.md) §1.

## 1. Environment

The frozen artefacts were serialised with Python 3.13.2, numpy 2.2.3, scikit-learn 1.9.0 and joblib 1.5.3. [`requirements-models.txt`](../requirements-models.txt) pins exactly these versions.

```powershell
py -3.13 -m venv .venv
.venv\Scripts\python -m pip install -r requirements-models.txt
```

The artefacts are never re-serialised. With other versions, scikit-learn may warn when loading them; treat that as a reproducibility problem, not as noise.

## 2. Dataset

[`data/datasets/enterprise_5_2/`](../data/datasets/enterprise_5_2/) is about 35 MB. It is described in [`enterprise_study/DATASET_5_2.md`](enterprise_study/DATASET_5_2.md).

| File | Content |
|---|---|
| `entrees.jsonl.gz` | 1,566 window inputs (measurements and availability mask; no label) |
| `verite.jsonl.gz` | ground truth of the same windows, same order: trial, partition, activity level, label, scenario, `retablissement_effectif` |
| `essais.jsonl` | the 522 trials of the plan, with partition, level, attempts and durations |
| `qualite.json`, `evaluation.json.gz` | quality report; evaluation by the a-priori rules |
| `campagne/` | campaign log of attempts, manifest of the frozen files, end marker |
| `brut/*.tar.xz` | one deterministic raw archive per trial |

Rebuild the dataset from the raw archives into a scratch folder, then compare it with the committed files:

```powershell
.venv\Scripts\python scripts/dataset_5_2.py restore <scratch>\campagne --out data/datasets/enterprise_5_2
.venv\Scripts\python scripts/dataset_5_2.py build   <scratch>\campagne --out <scratch>\dataset
```

The partitions come from the frozen plan [`phase5_plan/plan.json`](enterprise_study/phase5_plan/plan.json). Check it with `scripts/plan_phase5.py --check`.

## 3. Frozen models and reference evaluation

**The frozen artefacts** are in [`data/results/enterprise_6_3/fige/`](../data/results/enterprise_6_3/fige/):

| File | Content |
|---|---|
| `detection.joblib`, `detection.json` | scaler and logistic regression, C = 10, threshold 0.001641 |
| `localisation.joblib` | the random forest over the 77 candidate causes |
| `reference_saine.json` | healthy reference values used by the features |
| `manifeste.json` | SHA-256 of each artefact, of the feature code and of the dataset files; parameters; versions |

**Loading the model:**

```python
import sys; sys.path.insert(0, "scripts")
from diagnostic_6_4 import Diagnostician
d = Diagnostician()               # verifies every hash of the manifest, or refuses to load
```

**Command line:**

```powershell
.venv\Scripts\python scripts/diagnostic_6_4.py diagnose data/examples/diagnostic_6_4/2_panne_cause_proposee.entree.json
```

**Reference evaluation.** Re-run the evaluation on tests A and B, then check that nothing changed:

```powershell
.venv\Scripts\python scripts/model_6_3.py evaluate
git status --short data/results/enterprise_6_3
.venv\Scripts\python scripts/check_6_4.py
git status --short data/results/enterprise_6_4 data/examples
```

- `model_6_3.py evaluate` rewrites `resultats.json` and `predictions.jsonl.gz`. `check_6_4.py` replays the 609 windows of tests A and B through the entry point.
- After either command, `git diff` must show changes in timing fields only: `duree_s`, `duree_evaluation_s`, and the loading and latency figures of `verification.json`. Every score and prediction must be identical, and `predictions.jsonl.gz` must be unchanged byte for byte. Restore the committed timings with `git checkout -- data/results`.
- **Do not run `model_6_3.py freeze`.** It refits the models from the training partition and would replace the frozen artefacts.

The model-selection experiments can also be re-run. They write into `data/results/enterprise_6_1/` and `enterprise_6_2/`:

```powershell
.venv\Scripts\python scripts/train_6_1.py
.venv\Scripts\python scripts/train_6_2.py
.venv\Scripts\python scripts/gnn_6_2.py
```

## 4. Tests and generated files

```powershell
.venv\Scripts\python -m unittest discover -s tests
node --test tests/js/
```

**Coverage of the Python tests:**

- the 609 reference predictions;
- the diagnostic contract, and that the dataset is never read at inference;
- the separation between the live stream and operator commands;
- the control-room security;
- the campaign and the trial analyses re-run on the committed evidence;
- the fault catalogue and the plan.

**Coverage of the JavaScript tests:**

- the rendering of diagnoses and the freshness states;
- the session timeline and delays;
- the emulated perimeter and the model targets;
- the guided presentation, including that navigation never sends an operator action.

**Generated files.** Every committed generated file has a `--check` mode that fails when it is out of date:

```powershell
.venv\Scripts\python scripts/build_fault_catalog.py --check
.venv\Scripts\python scripts/plan_phase5.py --check
.venv\Scripts\python scripts/build_replay_7_1.py --check
.venv\Scripts\python scripts/build_recorded_payment.py --check    # also build_recorded_camera.py, build_recorded_parking.py
.venv\Scripts\python scripts/build_perimeter.py --check
.venv\Scripts\python scripts/build_model_targets.py --check
node scripts/build_presentation_docs.js --check
```

## 5. Live-session evidence and the external archive

[`data/results/live_sessions/`](../data/results/live_sessions/) holds the committed evidence of the live sessions:

- the server state;
- the VM state before and after the stop;
- the scripted operator log and the independent checks;
- the per-window offline re-diagnosis (`analysis/fenetres.jsonl.gz`).

**Raw archives.** The raw VM archives (`/tmp/sml_72` of each session) are published as assets of [release v1.0.0](https://github.com/Bjibjihamza/smartmall-network-digital-twin/releases/tag/v1.0.0), 31 MB in total. They are not in Git.

| Asset | Destination folder |
|---|---|
| `sml_72_complet.tgz`, `sml_72_apres_arret.tgz` | `data/results/live_sessions/2026-12-13_presentation/vm/` |
| `vm_journal_mesures.tgz` | `data/results/live_sessions/2026-12-13_presentation/chapter5/` |
| `sml_72_reference.tgz`, `sml_72_reference_fin_journal.tgz` | `data/results/live_sessions/2026-12-13_reference_no_fault/vm/` |
| `sml_72_cycles.tgz` | `data/results/live_sessions/2026-12-14_sw_sec_cycles/vm/` |

Download them and place each one in its folder. These paths are git-ignored:

```bash
gh release download v1.0.0 --repo Bjibjihamza/smartmall-network-digital-twin --pattern "*.tgz" --pattern "SHA256SUMS-live-sessions.txt" --dir raw
(cd raw && sha256sum -c SHA256SUMS-live-sessions.txt)
L=data/results/live_sessions
mv raw/sml_72_complet.tgz raw/sml_72_apres_arret.tgz $L/2026-12-13_presentation/vm/
mv raw/vm_journal_mesures.tgz $L/2026-12-13_presentation/chapter5/
mv raw/sml_72_reference.tgz raw/sml_72_reference_fin_journal.tgz $L/2026-12-13_reference_no_fault/vm/
mv raw/sml_72_cycles.tgz $L/2026-12-14_sw_sec_cycles/vm/
```

Without `gh`, each asset is at `https://github.com/Bjibjihamza/smartmall-network-digital-twin/releases/download/v1.0.0/<asset>`.

**Checking the archives.**

- Each session folder's committed `SHA256SUMS` lists the same hashes. For example, in `2026-12-14_sw_sec_cycles/`, run `sha256sum -c SHA256SUMS`.
- The presentation session's local server logs are listed there too, but they are not published, so `sha256sum -c --ignore-missing` skips them.
- On Windows, `Get-FileHash <file> -Algorithm SHA256` gives the same value.

**Recomputing a window analysis.** Run `scripts/analyse_live_session.py <archive.tgz> --depuis <epoch> --sortie <dir>`, using the `depuis` value of that session's `analysis/resume.json`.
