# LARGE Phase 4C tranche 3/5 on smartmallVX — interim validation

**Verdict: INTERIM, held for an operator decision.**
- 45/45 audits pass. 44/45 observability predictions agree.
- The one disagreement is in a run whose audit passed, so the established retry procedure (`--retry-of`, which selects audit failures) does not select it.
- The evidence is archived and verified. Tranche 4 has not started.

## Execution

- **Campaign:** `campaign_LARGE_phase4_dataset_20261201T225545Z_11209e`. It used `configs/large_phase4_dataset.json`, seed 2026112901, `--tranche 3/5`, and ran 45 runs at 22:55–00:31 UTC (95.5 min) through [run-step.sh](run-step.sh).
- **Pre-flight PASS:** V1 READY, 300 s NTP clock gate, clean resources, and a dry run that matched the plan.
- **Post-run:** zero cleanup diff. `ovs-vswitchd` unchanged. Chrony synchronized.
- No interruption, no resume, no retry.
- The manifest is immutable, SHA-256 `a8c5ef74…`.

## Results

| Criterion | Result |
|---|---|
| Collection-time audits / independent re-audit (auditor `771f30bd…`) | **45/45 PASS**, identical |
| Observability predictions vs `design_check.json` | **44/45**. `c_d2f0655a8c` disagrees (below). |
| Per run: clock, OVS/cleanup, storm guard, plan seed | 45/45 |
| Overruns | **0/405** |
| Collection median / p95 / max | 0.1449 / 0.2154 / 0.4155 s. Slower than tranches 1–2 (p95 0.155 / 0.154) but within the WSL2 median limit of 0.2907 s, with no overrun. The worst runs are spread across fault types, which points to host-side load. |
| Window duration | 4.119–4.416 s (median 4.144) |
| Max clock step / rate deviation | 0.111 ms / 0.0024 % |
| Storm-guard peak | 6,338.1 pkt/s, never tripped |
| Dataset builder, tranche alone (scratch output) | 45 experiments, 405 windows, 0 excluded. 18/19 quality checks. `strata_cover_all_folds` needs all five tranches by design. |

Details: [tranche-check-main.json](tranche-check-main.json), [main/](main/).

## The disagreement: `c_d2f0655a8c` (NODE_FAILURE DSW-2, flow F1 at 5 Mb/s, rep 3)

Run `scn_20261201T234944Z_5c7263` was **predicted `probe_invisible` and measured `probe_degradation`**. All 54 audit checks passed.
- **What was measured:** three probe pairs lost **1 of 3** echoes each, all in the first failed window (w04), starting 23:51:04.53 UTC, which is 1.4 s after the injection. The pairs all involve PC-SHOP-04: CAMERA-02, HVAC-CONTROLLER and POS-RETAIL-02.
- **What was normal:** no delay shift; the other pairs' max shift was 0.138 ms; no loss in w05–w06; UDP loss 0.3 packets per failed window. The run's own collection timing was normal (median 0.133 s).
- **Interpretation:** a single, simultaneous one-packet loss on three pairs that share an endpoint, just after injection. This is consistent with a brief forwarding transient while RSTP reconverges around the failed switch (an equal-length reroute).
- **History of the same fault:** it was never seen in the 5 earlier runs. WSL2 Phase 3 gave 3/3 `interface_only`, and VMware tranches 1–2 gave 2/2 `interface_only`.

**Why it was not retried.** The experiment is valid by every audit criterion. Rerunning it only because its outcome disagrees with the prediction would select results by outcome, and the retry tooling deliberately does not support that. Accepting it, retrying it, or changing the design is an operator decision.
