# Documentation

| Document | Content |
|---|---|
| [`ARCHITECTURE.md`](ARCHITECTURE.md) | Emulated network and collector, diagnostic pipeline, local server and API, viewer modules, enforced separations |
| [`METHODOLOGY.md`](METHODOLOGY.md) | From design to emulation, fault catalogue and protocol, campaign and dataset, model selection, frozen pipeline, evaluation |
| [`LIVE_EVALUATION.md`](LIVE_EVALUATION.md) | Live sessions on the VM: delays, the persistent-alert investigation and its fix, marginal alerts as a model limit, session reliability |
| [`OPERATIONS.md`](OPERATIONS.md) | Installation, VM prerequisites, start/use/stop, keyboard, lower-level commands, troubleshooting |
| [`REPRODUCIBILITY.md`](REPRODUCIBILITY.md) | Environment, dataset rebuild, loading the frozen models, reference evaluation, tests, generated files, external archive |
| [`presentation/`](presentation/) | Presenter guide, and the map and spoken script of the 53 sequences (generated) |

## Study records (`enterprise_study/`, in French)

These are the detailed records of each experimental stage. The documents above summarise them and link to them. Several machine-read files also live here, and their paths are fixed by the frozen code: the fault catalogue (`fault_catalog/catalog.json`), the campaign plan (`phase5_plan/`) and the diagnostic contract (`diagnostic_6_4.schema.json`).

| Topic | Records |
|---|---|
| Design and targets | [`TOPOLOGY_REFERENCE.md`](enterprise_study/TOPOLOGY_REFERENCE.md) (comparison with the Cisco mock-up), [`TOPOLOGY_PROPOSAL.md`](enterprise_study/TOPOLOGY_PROPOSAL.md), [`TARGET_CATALOG.md`](enterprise_study/TARGET_CATALOG.md), [`DECISIONS.md`](enterprise_study/DECISIONS.md), [`RESEARCH_QUESTIONS.md`](enterprise_study/RESEARCH_QUESTIONS.md) |
| Healthy operation | [`HEALTHY_OPERATION.md`](enterprise_study/HEALTHY_OPERATION.md) and the trials: [`POS-A`](enterprise_study/HEALTHY_OPERATION_TRIAL_POS_A.md), [`CAM-ENTREE`](enterprise_study/HEALTHY_OPERATION_TRIAL_CAM_ENTREE.md), [`parking`](enterprise_study/HEALTHY_OPERATION_TRIAL_PARKING.md), [`Wi-Fi`](enterprise_study/HEALTHY_OPERATION_TRIAL_WIFI.md), [`integrated`](enterprise_study/HEALTHY_OPERATION_TRIAL_INTEGRATED.md) |
| Faults and protocol | [`FAULT_CATALOG.md`](enterprise_study/FAULT_CATALOG.md), [`FAULT_CATALOG_SCENARIOS.md`](enterprise_study/FAULT_CATALOG_SCENARIOS.md) (generated), [`FAULT_PILOTS_4_3.md`](enterprise_study/FAULT_PILOTS_4_3.md), [`FAULT_PROTOCOL_4_4.md`](enterprise_study/FAULT_PROTOCOL_4_4.md) |
| Campaign and dataset | [`PREPRODUCTION_5_1.md`](enterprise_study/PREPRODUCTION_5_1.md), [`DATASET_5_2.md`](enterprise_study/DATASET_5_2.md) |
| Models | [`MODELS_6_1.md`](enterprise_study/MODELS_6_1.md), [`MODELS_6_2.md`](enterprise_study/MODELS_6_2.md), [`MODELS_6_3.md`](enterprise_study/MODELS_6_3.md), [`DIAGNOSTIC_6_4.md`](enterprise_study/DIAGNOSTIC_6_4.md) |
| Digital twin integration | [`REPLAY_7_1.md`](enterprise_study/REPLAY_7_1.md), [`LIVE_7_2.md`](enterprise_study/LIVE_7_2.md) |

Development-process documents are not in this tree: phase reviews, audits, plans and the earlier SMALL/LARGE work. They remain in the Git history:

- the tag `pre-release-restructure` holds the last state before this repository was reorganised;
- the tag `archive/pre-enterprise-cleanup` holds the earlier generic emulator campaigns.
