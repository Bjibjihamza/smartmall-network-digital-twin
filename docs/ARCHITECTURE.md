# Architecture

SmartMall has three runtime parts:

- an **emulated network with its collector**, on a Linux VM;
- a **local server** that holds the frozen diagnostic, on the workstation;
- the **digital twin**, a static web application served by that server.

The same diagnostic code serves the campaign evaluation, the replay and the live mode.

## 1. Emulated network (Linux VM)

| Component | File | Role |
|---|---|---|
| Topology and usages | `scripts/enterprise_integrated_trial.py` and the usage trials `enterprise_{payment,camera,parking,wifi}_trial.py` | Builds network namespaces, Open vSwitch bridges and veth links for the emulated perimeter. It configures VLANs, inter-VLAN routing on DSW-1, NAT and access rules on R-EDGE and DSW-1, and DHCP/DNS (dnsmasq). It then starts the business applications: POS and payment service, camera, NVR and viewing station, IoT gateway with the badge reader and barrier, and Wi-Fi clients. |
| Fault injection | `scripts/enterprise_fault_pilots.py` | Applies the catalogue faults: link cut, delay, loss, bandwidth, shutdown, black hole, VLAN removed from a trunk, SVI, route, NAT, ACL and stopped service. It snapshots the configuration and records the ground truth separately. |
| Window collector | `scripts/enterprise_campaign.py` (`essai`), `scripts/enterprise_diagnostic_inputs.py` | Collects end-to-end probes, the logs of each usage, interface counters (G2), and NAT and ACL counters. It closes a window every 16 s and builds the model input of that window from measurements only, together with an availability mask. |
| Continuous collector | `scripts/live_vm_7_2.py` | Runs the same trial without an end, publishing windows one after another to `/tmp/sml_72/direct/flux.jsonl`. It applies operator words (`panne`, `retablir`, `suspendre`, `reprendre`, `perdre`, `arreter`) and logs each one, with the time it was applied, to `journal.jsonl`. |
| Campaign runner | `scripts/run_campaign.py` | Runs the 522 trials of the frozen plan. It can be resumed, and it records each attempt and the hashes of the frozen files. |

The fault catalogue (`docs/enterprise_study/fault_catalog/catalog.json`) and the campaign plan (`docs/enterprise_study/phase5_plan/plan.json`) are generated and checked by `scripts/build_fault_catalog.py` and `scripts/plan_phase5.py`.

## 2. Diagnostic pipeline

```
window input (contract smartmall-diagnostic/1: duration, availability mask, measurements)
   │
   ├─ detection features (train_6_1.window_features, 295 values) ── StandardScaler ── logistic regression
   │                                                                score ≥ 0.001641 → alert
   └─ localisation features (train_6_2.Features62, 76 values per candidate cause, 77 causes)
                                                                 ── random forest ── ranking of the 77 causes
                                                                 └─ top two in one of the 14 declared pairs → returned together
```

- **Entry point.** `scripts/diagnostic_6_4.py` provides `Diagnostician` and a CLI (`diagnose`, `schema`).
  - It loads the artefacts of `data/results/enterprise_6_3/fige/` after checking their SHA-256 and that of the feature code against `manifeste.json`.
  - It never opens the dataset or the partition plan. A test enforces this with an audit hook on file openings.
- **Output.** Status, detector score and decision, ranked causes with their targets, grouped output, and the list of unavailable measurements. Malformed, incomplete or out-of-domain inputs receive an explicit status instead of a guess.
- **Contract.** Input and output are specified in [`diagnostic_6_4.schema.json`](enterprise_study/diagnostic_6_4.schema.json).

## 3. Local server

`scripts/smartmall_server.py` is the single server of the digital twin. It listens on `127.0.0.1:8767` and is started by `smartmall.ps1`.

| Function | Source | Routes |
|---|---|---|
| Static application | `viewer/enterprise/` | `/` |
| Replay | `scripts/replay_server_7_1.py` | `GET /api/rejeux`, `GET /api/verite` (ground truth, shown apart), `POST /api/diagnostic` (the input only) |
| Live stream | `scripts/live_server_7_2.py` | Follows `flux.jsonl` over SSH and diagnoses each window on arrival. `GET /api/direct/etat` and an event stream push the result and the freshness state. |
| Session and timeline | `scripts/smartmall_server.py` | `GET /api/session`: phase of the live session, operator actions as applied on the VM (from its journal), diagnosed windows, and delays |
| Control room (`--regie`) | `scripts/smartmall_server.py`, `viewer/enterprise/regie.js` | `GET /api/regie`, `POST /api/regie/action`. Six actions only (start, inject SW-SEC, restore, suspend, resume, stop), with a per-run token, a same-origin check, one action at a time, and confirmation for the actions that stop data. |

**Freshness rules (live).**

| State | Meaning |
|---|---|
| *À jour* (up to date) | The last window arrived in time. |
| *Données périmées* (stale) | The next window is more than 4 s late, or missing; the last result is greyed out and marked as no longer guaranteed. |
| *Flux interrompu* (interrupted) | Nothing has arrived from the VM for 4 s, or the SSH stream or the server is down. |

Only a new valid window brings the screen back to *up to date*.

**Separations enforced by design and tests.**

- **Ground truth versus inference.** Replay ground truth is a separate file served on its own route. It is never sent to `POST /api/diagnostic`.
- **Operator versus inference.** The control room and the VM journal feed the timeline only. The live diagnostic receives the windows of the stream and nothing else.
- **Highlighting.** The highlight in both views is driven by the diagnostic output alone. The emulated-perimeter file (`perimeter.js`) is presentation data and is never read by the diagnostic rendering.

## 4. Digital twin (viewer)

Plain HTML, CSS and JavaScript modules, with no build step and no external dependency.

| Module | Role |
|---|---|
| `index.html`, `app.js`, `style.css` | Shell, panels, cards, hash routing (`#vue=3d`, `#diag=parcours&fen=2`, `#presentation=4.3`) |
| `mall3d.js`, `net2d.js` | Isometric 3D building and 2D logical topology, with selection, framing and diagnostic marks |
| `inventory.js`, `perimeter.js`, `model_targets.js` | Design inventory, emulated perimeter (generated by `scripts/build_perimeter.py`), and model targets (generated from the frozen manifest by `scripts/build_model_targets.py`) |
| `payment.js`, `camera.js`, `parking.js`, `recorded_*.js` | Business-service routes, and replays of the recorded trials (generated from `data/validation/` by `scripts/build_recorded_*.py`) |
| `diagnostic.js`, `session.js`, `regie.js` | DOM-free rendering of a diagnosis, the live session and timeline, and the control-room client |
| `presentation.js`, `presentation_script.js`, `presenter.html` | Guided presentation (53 sequences) and presenter window |

Generated files carry a `--check` mode, and the tests fail when a generated file is out of date.
