# `data/`: evidence of the SmartMall Enterprise trials

| Path | Content | Written by |
|---|---|---|
| `validation/enterprise_payment_trial/<run>/` | Test payment POS-A → SRV-EXTERNAL through the NAT: till and service logs, NAT counters, captures | `scripts/run_enterprise_payment_trials.sh` |
| `validation/enterprise_camera_trial/<run>/` | CAM-ENTREE recorded by the NVR, latest image viewed from PC-SEC: logs, images, hashes, captures | `scripts/run_enterprise_camera_trials.sh` |
| `validation/enterprise_parking_trial/<run>/` | Parking barrier, local badge and remote command: controller and PC-SEC logs, captures | `scripts/run_enterprise_parking_trials.sh` |
| `validation/enterprise_wifi_trial/<run>/` | Visitor and staff Wi-Fi: DHCP leases, DNS answers, HTTP results, access-rule counters, captures | `scripts/run_enterprise_wifi_trials.sh` |
| `validation/enterprise_integrated_trial/<run>/` | The four usages at once on one topology: per-usage folders, 18 captures, common chronology | `scripts/run_enterprise_integrated_trials.sh` |
| `validation/enterprise_fault_pilots/<run>/P1..P8/` | Fault pilots of phase 4.3: `verite_terrain.json` (prediction, injections, window labels, configuration snapshots) apart from `mesures/` (usage and service logs, G2 interface counters, NAT and access-rule counters, unlabelled windows); `analyse.json` | `scripts/run_enterprise_fault_pilots.sh` |

Each run holds `trial1/` and `trial2/` and the clean-state checks of the series. The viewer's replay data
(`viewer/enterprise/recorded_*.js`) is generated from these folders by `scripts/build_recorded_*.py`.
The tests re-run each trial's analysis on this evidence.

`data/raw/`, `data/campaigns/`, `data/audits/` and `data/interim/` are git-ignored. They held the local
measurements of the earlier SMALL and LARGE campaigns; the committed results of that work are in the Git
tag `archive/pre-enterprise-cleanup`, and its raw evidence in the external archive described there.

`review/archived_campaigns/` holds the phase 4 recount of those campaigns, read from the tag by
`scripts/review_archived_campaigns.py` (`summary.json`, `sources.json`; `flows_from_raw.json` from local raw data).
