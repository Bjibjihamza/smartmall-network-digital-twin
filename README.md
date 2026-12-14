# SmartMall Network Digital Twin

**SmartMall Enterprise** is the digital twin of a shopping-mall enterprise network (topology v1:
distribution switches, VLANs and inter-VLAN routing, NAT, servers, CCTV, parking IoT, visitor and
staff Wi-Fi). It is built for research on network fault detection and localization. The first step is a
**healthy reference**: each business usage is emulated, observed and proven to work before any fault is
injected.

Where the project stands, what was cleaned up and where the earlier work lives:
[`docs/ENTERPRISE_CHECKPOINT.md`](docs/ENTERPRISE_CHECKPOINT.md).

## Status

| Part | Status | Main document |
|---|---|---|
| Enterprise study (requirements, topology v1, target catalogue, decisions) | done, choices still open are listed | [`docs/enterprise_study/README.md`](docs/enterprise_study/README.md) |
| Healthy-operation trials in the VM, one usage at a time: payment, camera, parking, Wi-Fi | **4/4 validated**, two runs each from a clean state | [`docs/enterprise_study/HEALTHY_OPERATION.md`](docs/enterprise_study/HEALTHY_OPERATION.md) |
| Integrated trial: the four usages at once on one topology | **validated**, two runs | [`HEALTHY_OPERATION_TRIAL_INTEGRATED.md`](docs/enterprise_study/HEALTHY_OPERATION_TRIAL_INTEGRATED.md) |
| Interactive viewer (3D building, 2D network) with offline replays of the recorded payment, camera and parking trials, the diagnostic replay (7.1) and the live diagnostic of the VM (7.2) | working, offline; the diagnostic replay needs `scripts/replay_server_7_1.py`, the live mode `scripts/live_server_7_2.py` and the VM | [`viewer/enterprise/README.md`](viewer/enterprise/README.md) |
| Review of the archived SMALL / LARGE campaigns (phase 4.1) | done | [`PHASE4_CAMPAIGN_REVIEW.md`](docs/enterprise_study/PHASE4_CAMPAIGN_REVIEW.md) |
| Fault catalogue and coverage matrix (phase 4.2): 213 scenarios on the 77 targets, 97 testable in the VM today (corrected by the pilots) | done | [`FAULT_CATALOG.md`](docs/enterprise_study/FAULT_CATALOG.md) |
| Fault pilots P1–P8 on the integrated topology (phase 4.3): 10 faults on 9 targets, prediction before each run, ground truth apart from measures, return to normal checked | **done**: 10/10 detected, 6 located to one cause; 9 scenarios ready for the campaign, 3% loss not yet | [`FAULT_PILOTS_4_3.md`](docs/enterprise_study/FAULT_PILOTS_4_3.md) |
| Collection protocol (phase 4.4): model inputs and their availability, 4.3 verdicts recomputed from inputs only, 1/3/5 % loss sweep with a pre-registered rule, costed phase 5 plan with essai-level train/test split | **done**: 12/12 detected, 0/20 false alarms, 6/12 located exactly; loss 5 % 12/12, 3 % 10/12, 1 % 6/12, 0/39 false alarms; first campaign 77 scenarios on 34 targets, 522 essais, about 11 h | [`FAULT_PROTOCOL_4_4.md`](docs/enterprise_study/FAULT_PROTOCOL_4_4.md) |
| Preproduction of the campaign (phase 5.1): collector and out-of-band management network in the VM, 37 essais at two activity levels, plan audit, event attribution, order and monotonic clock checked | **ready**: 33/33 detected, 0/78 false alarms, 0 misclassified events, 0 availability gaps, 0 injection markers, 14 deviations corrected; 71.6 s per essai, full campaign about 10.4 h | [`PREPRODUCTION_5_1.md`](docs/enterprise_study/PREPRODUCTION_5_1.md) |
| Full fault campaign and dataset (phase 5.2): 522 essais, 1,566 windows, two activity levels, frozen partitions | **done**: 522/522 valid (1 rerun), 0 misclassified events, 0 markers, partitions as planned, 10 h 30 of VM time; 6 restored windows flagged | [`DATASET_5_2.md`](docs/enterprise_study/DATASET_5_2.md) |
| First learned models (phase 6.1), training part only: logistic detection, Random Forest over candidate causes, rule system as reference | **done**: detection 100 % recall / 0.15 % false alarms (rules 99.3 % / 0); localisation Top-1 76.8 % vs 38.7 % for rules on seen targets, Top-3 85.9 % but Top-1 29.3 % on held-out targets | [`MODELS_6_1.md`](docs/enterprise_study/MODELS_6_1.md) |
| Improved localisation (phase 6.2): liveness, service and topology signals for the forest, measure-level audit of the 6.1 confusions, small GNN on the same folds | **done**: on held-out targets the forest reaches Top-1 39.1 % / Top-3 93.1 % (6.1: 29.3 / 85.9 %, rules 38.6 / 58.7 %); 93 of 168 remaining Top-1 errors are cause pairs the collected measures cannot separate; the GNN (22.5 / 77.2 %) is not kept | [`MODELS_6_2.md`](docs/enterprise_study/MODELS_6_2.md) |
| Frozen models on held-out tests A and B (6.3) | **done**: logistic regression then 6.2 forest, frozen on the training part before the tests were read; recall 138/138 on A (3 false alarms / 325) and 48/48 on B (0 / 96); Top-1 / Top-3 78.3 / 100 % on A and 79.2 / 100 % on B (rules 38.3 / 57.6 % and 57.3 / 81.3 %); the grouped output holds the true cause in 97.1 % (A) and 91.7 % (B) of fault windows | [`MODELS_6_3.md`](docs/enterprise_study/MODELS_6_3.md) |
| Diagnostic entry point (6.4): CLI and Python API, one collector window in, one JSON diagnostic out, with the frozen 6.3 model | **done**: JSON contract with explicit statuses for invalid or out-of-domain inputs and listed unavailable measures; reproduces the 6.3 predictions on all 609 windows of tests A and B; 54.5 ms median per window once loaded; three examples for the interface | [`DIAGNOSTIC_6_4.md`](docs/enterprise_study/DIAGNOSTIC_6_4.md) |
| Diagnostic in the Enterprise viewer (7.1), replay mode: recorded collector windows, one Python process that loads the frozen model once, 2D and 3D views in step | **done**: healthy → fault → restored route, a fault with one cause on top, the pair « caisse éteinte ou câble coupé », an insufficient input and a test B error; ground truth shown apart and never sent to the model; same marks in both views in 24/24 cases; 46.5 ms median inference, 88 ms from request to both views redrawn | [`REPLAY_7_1.md`](docs/enterprise_study/REPLAY_7_1.md) |
| Live diagnostic of the VM collector in the Enterprise viewer (7.2): successive windows of the 6.4 contract, each diagnosed on arrival by the same Diagnostician, both views updated | **done**: healthy → SW-SEC off → restored validated twice end to end; stale screen when a window is missing, interrupted when the stream stops, back up to date only with a new valid window; fault → first alert shown 13.5–14.0 s, SW-SEC off on top 29.5–29.9 s; window close → browser 1.38 s median (1.61 s max, 1 s of it the collector's grace) | [`LIVE_7_2.md`](docs/enterprise_study/LIVE_7_2.md) |
| Presentation demo (7.3), from a cold start, with the presentation commands | **done**: played twice end to end in the 2D and 3D views (healthy → first alert → SW-SEC on top → back to normal), stream interruption shown and cleared only by a new valid window, replay kept as the fallback when the VM is unreachable; alert delay 10.1–17.6 s and localisation delay 17.6–26.3 s depending on when the fault falls in the 16 s window | [`DEMO_7_3.md`](docs/enterprise_study/DEMO_7_3.md), [`SYNTHESE_7_3.md`](docs/enterprise_study/SYNTHESE_7_3.md) |

The earlier SMALL, MEDIUM and LARGE campaigns, their datasets and the P4–P8 Graph AI work are no longer on
`main`. They are kept intact under the Git tag **`archive/pre-enterprise-cleanup`**.

## Repository layout

```
docs/
  ENTERPRISE_CHECKPOINT.md  checkpoint at the end of steps 1 to 3 (cleanup, archive tag)
  enterprise_study/         study, topology v1, healthy-operation plan and the five trial reports
scripts/
  enterprise_*_trial.py     the four usage trials and the integrated trial (Linux namespaces + Open vSwitch)
  run_enterprise_*_trials.sh  two trials from a clean state, on the experiment VM
  build_recorded_*.py       replay data of the viewer, generated from the committed trial evidence
  diagnostic_6_4.py         diagnostic entry point (frozen 6.3 model); replay_server_7_1.py serves it to the viewer
  live_vm_7_2.py            continuous collector on the VM (5.1 essai, windows one after another)
  live_server_7_2.py        live diagnostic: follows the VM collector over SSH, same frozen model, pushes to the viewer
  check_environment.py, check_clock.py, validate_topology.py, visualize_topology.py   engine tools
src/smartmall/              emulation engine kept as the base to extend for Enterprise (topology,
                            emulation, forwarding, L2 safety, scenarios, probes, collector, telemetry,
                            audit, clock checks); standard library only, except emulation.py (Mininet)
topologies/                 small.json, medium.json, large.json (engine reference topologies)
viewer/enterprise/          the interactive viewer (plain HTML/JS, no build, works from file://)
data/validation/            evidence of the Enterprise trials (logs, captures, verdicts)
tests/                      Python unittest suite and Node tests (tests/js/)
```

## Using SmartMall (final version, DT-06)

### Install once

```powershell
py -3.13 -m venv .venv                                    # Python 3.13.2, as in the frozen model's manifest
.venv\Scripts\python -m pip install -r requirements-models.txt
Copy-Item smartmall.example.json smartmall.local.json      # then fill in "vm" and "cle" (never committed)
```

- [`requirements-models.txt`](requirements-models.txt) pins the versions the frozen artefacts were serialised with
  (numpy 2.2.3, scikit-learn 1.9.0, joblib 1.5.3). With other versions scikit-learn warns when it loads them; the
  launcher says so instead of hiding it.
- The launcher uses, in order: `SMARTMALL_PYTHON`, `"python"` in `smartmall.local.json`, `.venv`, then `python` from the PATH.
- The VM (Ubuntu, Open vSwitch, dnsmasq, BusyBox, passwordless `sudo -n`) is only needed for the live mode.

### Start, use, stop

```powershell
.\smartmall.ps1 -Regie          # live on the VM with the operator control room (otherwise replay only)
.\smartmall.ps1 -Mode rejeu     # replay only, without the VM
.\smartmall.ps1 -Etat           # state of the server and of the VM session
.\smartmall.ps1 -Arreter        # stop the VM session cleanly (the emulated network is torn down), then the server
```

The viewer opens at `http://127.0.0.1:8767/`. The server listens on 127.0.0.1 only.

| Where | What |
|---|---|
| Views | 3D building, 2D network, combined view (`1` `2` `3`); click an element for its card |
| Infrastructure | zones, devices, links, emulated perimeter vs design only |
| Services | payment, video and parking: planned route, recorded trial (dated, with its evidence), illustrative simulation |
| Diagnostic IA | live diagnosis of each 16 s window of the VM, with its freshness; the control room injects or restores the SW-SEC fault, suspends, resumes or stops |
| Replay | recorded windows diagnosed by the frozen model, blind mode, ground truth shown apart |

Every diagnosis comes from the frozen 6.3 model: detection threshold 0.001641, 77 candidate causes on 34 elements,
14 indistinguishable pairs. "Not suspected" never means healthy; an unmeasured element is said to be unmeasured.

### Present

`P` starts the guided presentation: 5 chapters, 53 sequences, played with Next / Previous (`Page suiv.` / `Page préc.`,
the keys of presentation remotes). `M` opens the map of the sequences, `N` the presenter notes (hidden by default), `R`
resumes the current sequence after free exploration, `F` switches to full screen. A presenter window (from the map)
shows the notes and the next sequence on a second screen. No sequence ever acts on the VM: injection, restoration
and stop are clicks in the control room only.

- Guide for the presenter: [`dt05_review/GUIDE_DEMONSTRATION.md`](dt05_review/GUIDE_DEMONSTRATION.md)
- Map and script of the 53 sequences: [`PRESENTATION_MAP.md`](dt05_review/PRESENTATION_MAP.md), [`PRESENTATION_SCRIPT.md`](dt05_review/PRESENTATION_SCRIPT.md)
- If the VM is unavailable, chapters 1 to 4 run on the replay alone.

### Check

```powershell
.venv\Scripts\python -m unittest discover -s tests        # 300+ tests, including the 609 reference predictions
node --test tests/js/*.test.js                            # viewer, presentation, model targets
node scripts/build_presentation_docs.js --check           # presentation documents up to date with the script
.venv\Scripts\python scripts/build_model_targets.py --check  # model targets up to date with the frozen manifest
```

### Development history

| Phase | Report |
|---|---|
| DT-01 audit, DT-03 interface, DT-04 workflows, DT-05 presentation | [`dt04_review/`](dt04_review/DT04_IMPLEMENTATION.md), [`dt05_review/`](dt05_review/DT05_IMPLEMENTATION.md) |
| DT-06 quality, reliability, live alerts investigation | [`dt06_review/DT06_IMPLEMENTATION.md`](dt06_review/DT06_IMPLEMENTATION.md), [`LIVE_RELIABILITY_ANALYSIS.md`](dt06_review/LIVE_RELIABILITY_ANALYSIS.md) |

### Lower-level commands

```powershell
python scripts/replay_server_7_1.py                        # diagnostic replay alone (http://127.0.0.1:8767/#diag=parcours)
python scripts/live_server_7_2.py --vm <user>@<vm> --cle <key> --deployer --demarrer   # live alone
python scripts/build_recorded_payment.py --check           # replay data of the trials (also camera, parking)
python scripts/enterprise_integrated_trial.py plan         # plan of the integrated trial, no root, no network change
```

```bash
# On the experiment VM, from the repository copy
sudo bash scripts/run_enterprise_integrated_trials.sh
```

## Requirements

| Use | Environment |
|---|---|
| Viewer server, diagnostic, model tests | Python 3.13.2 with `requirements-models.txt` (frozen versions) |
| Tests, analyses, replay generators | Python ≥ 3.10, standard library only; Node.js 18+ for `tests/js/` |
| Trials | Linux VM with Open vSwitch, iproute2, iptables, tcpdump, dnsmasq, BusyBox `udhcpc`, `dig`, and root |
| Topology figures | `networkx` and `matplotlib` (`pip install .[topology-tools]`) |
