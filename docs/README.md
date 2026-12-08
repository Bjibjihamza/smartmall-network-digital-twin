# Documentation index

```
docs/
  README.md                  this index
  ENTERPRISE_CHECKPOINT.md   checkpoint at the end of steps 1 to 3: state, cleanup, archive tag
  enterprise_study/          SmartMall Enterprise: study, topology v1, healthy-operation trials
```

| Document | Content |
|---|---|
| [`ENTERPRISE_CHECKPOINT.md`](ENTERPRISE_CHECKPOINT.md) | Where the project stands, what was removed from `main` and how to find it in the archive tag |
| [`enterprise_study/README.md`](enterprise_study/README.md) | Index of the Enterprise study: requirements, topology proposal, target catalogue, decisions, open questions, backlog |
| [`enterprise_study/HEALTHY_OPERATION.md`](enterprise_study/HEALTHY_OPERATION.md) | How each usage is checked in normal operation, with the result of each trial |
| [`enterprise_study/HEALTHY_OPERATION_TRIAL_INTEGRATED.md`](enterprise_study/HEALTHY_OPERATION_TRIAL_INTEGRATED.md) | The four usages at once on one topology: divergences, verdict per usage, common chronology, emulated scope |
| [`enterprise_study/PHASE4_CAMPAIGN_REVIEW.md`](enterprise_study/PHASE4_CAMPAIGN_REVIEW.md) | Phase 4: recount of the archived SMALL, MEDIUM and LARGE campaigns, and the questions they raise for the Enterprise catalogue |
| [`enterprise_study/FAULT_CATALOG.md`](enterprise_study/FAULT_CATALOG.md) | Fault catalogue: scenarios on the 77 targets, ground truth kept apart from diagnostic measures, coverage matrix zone × role × family, VM scope, extensions, pilots for phase 4.3 |
| [`enterprise_study/REPLAY_7_1.md`](enterprise_study/REPLAY_7_1.md) | Phase 7.1: the diagnostic in the Enterprise viewer, in replay mode; launch command, replayable scenarios, ground truth kept apart, 2D/3D marks, measured times, order of work, why replay before live, difficulties |
| [`enterprise_study/LIVE_7_2.md`](enterprise_study/LIVE_7_2.md) | Phase 7.2: the live diagnostic of the VM collector in the Enterprise viewer; launch command, healthy → SW-SEC off → restored route with screenshots, stale and interrupted stream, delay from the fault to the alert and from the close of a window to the browser, order of work, difficulties, duration |
| [`enterprise_study/DEMO_7_3.md`](enterprise_study/DEMO_7_3.md) | Phase 7.3: short presentation script, commands, what to say, replay fallback |
| [`enterprise_study/SYNTHESE_7_3.md`](enterprise_study/SYNTHESE_7_3.md) | Phase 7.3: the full demo from a cold start, 2D and 3D screenshots, interruption and recovery, alert delay vs localisation delay, fallback, fixes from the rehearsal |
| [`enterprise_study/DIAGNOSTIC_6_4.md`](enterprise_study/DIAGNOSTIC_6_4.md) | Phase 6.4: diagnostic entry point and CLI with the frozen 6.3 model, JSON contract ([`diagnostic_6_4.schema.json`](enterprise_study/diagnostic_6_4.schema.json)), reproduction of the 6.3 predictions, three examples for the interface, latency |
| [`enterprise_study/MODELS_6_3.md`](enterprise_study/MODELS_6_3.md) | Phase 6.3: frozen pipeline (logistic regression then 6.2 forest) and the rule system measured once on test A and test B; detection, localisation and end-to-end scores, main errors and their consequences for the digital twin |
| [`enterprise_study/MODELS_6_2.md`](enterprise_study/MODELS_6_2.md) | Phase 6.2: improved Random Forest localisation against the rules and the 6.1 forest on the same folds, cause pairs the measures cannot separate, small GNN tested and not kept, model proposed for 6.3 |
| [`enterprise_study/MODELS_6_1.md`](enterprise_study/MODELS_6_1.md) | Phase 6.1: logistic detection and Random Forest localisation against the rule system, essai-grouped and held-out-target validations on the training part, confusions, next steps and GNN opinion |
| [`enterprise_study/DATASET_5_2.md`](enterprise_study/DATASET_5_2.md) | Phase 5.2: the full campaign and the Enterprise dataset, its quality report, failures and reruns, actual duration and version references |
| [`enterprise_study/PREPRODUCTION_5_1.md`](enterprise_study/PREPRODUCTION_5_1.md) | Phase 5.1: collector in the VM, out-of-band management network, small batch of healthy and fault essais at two activity levels, plan audit, deviations and corrections, time per essai, ready verdict for the full campaign |
| [`enterprise_study/FAULT_PROTOCOL_4_4.md`](enterprise_study/FAULT_PROTOCOL_4_4.md) | Phase 4.4: diagnostic inputs and their availability, verdicts from inputs only, loss sweep, costed phase 5 plan and train/test split |
| [`enterprise_study/FAULT_PILOTS_4_3.md`](enterprise_study/FAULT_PILOTS_4_3.md) | Phase 4.3: the eight fault pilots on the integrated topology, detection then localisation per pilot, catalogue corrections, scenarios ready for the campaign |
| [`../viewer/enterprise/README.md`](../viewer/enterprise/README.md) | The interactive viewer and its offline replays |

The reports of the earlier work (SMALL, LARGE, environment migration, Graph AI P4–P8, progress reports)
are in the Git tag `archive/pre-enterprise-cleanup`, under `docs/`.
