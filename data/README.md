# Data

| Path | Content | Produced by |
|---|---|---|
| [`datasets/enterprise_5_2/`](datasets/enterprise_5_2/) | The SmartMall dataset: 522 trials, 1,566 windows. Inputs and ground truth in separate files, plus one raw archive per trial | `scripts/run_campaign.py` (on the VM), `scripts/dataset_5_2.py` |
| [`results/enterprise_6_3/fige/`](results/enterprise_6_3/fige/) | **The frozen diagnostic models** and their integrity manifest | `scripts/model_6_3.py freeze` (once; never re-run) |
| `results/enterprise_6_1/`, `enterprise_6_2/`, `enterprise_6_3/` | Model-selection results and the reference evaluation on tests A and B (`resultats.json`, `predictions.jsonl.gz`) | `scripts/train_6_1.py`, `train_6_2.py`, `gnn_6_2.py`, `model_6_3.py evaluate` |
| `results/enterprise_6_4/` | Check of the diagnostic entry point against the 609 frozen predictions, and latency | `scripts/check_6_4.py` |
| `results/enterprise_7_1/`, `enterprise_7_2/`, `enterprise_7_3/` | Replay timings, live end-to-end measurements and demo measurements | `scripts/check_7_1.py`, `check_7_2.py`, `check_7_3.py` |
| [`results/live_sessions/`](results/live_sessions/) | Evidence of the long live sessions and SW-SEC cycles | see its README |
| `replay/enterprise_7_1/` | Recorded test windows replayed by the viewer (`rejeux.json`), with their ground truth kept apart (`verite.json`) | `scripts/build_replay_7_1.py` |
| `examples/diagnostic_6_4/` | Three input/output examples of the diagnostic contract | `scripts/check_6_4.py` |
| `validation/enterprise_*_trial/` | Evidence of the healthy-operation trials: payment, camera, parking, Wi-Fi, integrated. Each has two runs from a clean state, with logs, captures and verdicts | `scripts/run_enterprise_*_trials.sh` |
| `validation/enterprise_fault_pilots/`, `enterprise_loss_sweep/`, `enterprise_diagnostic_inputs/`, `enterprise_preproduction/` | Fault pilots, loss sweep, protocol inputs and pre-production trials. Ground truth is kept apart from the measurements | `scripts/enterprise_fault_pilots.py`, `enterprise_diagnostic_inputs.py`, `enterprise_campaign.py` |

- **Generated viewer data.** The viewer's recorded-trial replays (`viewer/enterprise/recorded_*.js`) are generated from `validation/` by `scripts/build_recorded_*.py`. The tests re-run each trial's analysis on this evidence.
- **Ignored folders.** `raw/`, `campaigns/`, `audits/` and `interim/` are git-ignored local working folders.
