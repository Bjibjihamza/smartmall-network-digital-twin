# LARGE Phase 1 — Generalising the simulation engine

**Scope.** Make the engine topology-independent at the configuration, construction, telemetry and
audit levels without changing any validated SMALL result, and prepare LARGE (35 nodes, 43 links,
9 independent Layer-2 cycles) for emulation. Phase 1 created no Mininet network, ran no experiment
or campaign, and did not modify any raw data, audit or the validated dataset.

**Outcome.**
- The engine reads any supported topology JSON, validates configurations against it, derives every
  expected count from the topology and the probe policy, and models redundancy explicitly.
- SMALL is reproduced exactly: 168/168 archived v2 experiments re-audit with identical results, the
  dataset rebuild is byte-identical, and all six SMALL campaign dry runs and their 162 runner
  commands are unchanged.
- LARGE parses, validates and dry-runs. Instantiating it is refused until Phase 2 validates loop
  prevention.

---

## 1. SMALL-specific assumptions identified (gap analysis)

| # | Where | Assumption | Resolution |
|---|---|---|---|
| 1 | `emulation.SmartMallSmall` | Rejects every `family` except `small`. | `SmartMallTopo` builds any validated topology (`SmartMallSmall` kept as an alias). |
| 2 | `run_small_scenario.py`, `run_small_scenario_campaign.py`, `build_small_dataset.py`, `run_small_mininet.py` | Topology hard-coded to `topologies/small.json`. | `--topology` (runner, Mininet script, dataset builder) and `"topology"` (campaign config). The default stays SMALL. |
| 3 | runner | Flow endpoints are fixed constants `PC-SHOP → SRV-LOCAL`. | `--flow-source/--flow-target` and `"traffic"`, validated as distinct hosts of the selected topology. The SMALL pair is a frozen per-topology default (`experiment.TOPOLOGY_DEFAULTS`). |
| 4 | runner, `topology.host_pairs` | Every host pair is probed (O(n²): 276 concurrent pings on LARGE). | Probe policies `all_pairs` (default), `explicit` and `access_coverage` (`probes.py`). |
| 5 | `topology.path_links` | DFS returns "the" path, which is only correct on a tree. | Raises `PathUndetermined` on a redundant topology unless an active forwarding tree is supplied. |
| 6 | `scenarios.expected_effects` / `flow_affected` | Every failed link disconnects pairs; the impaired pairs come from the unique tree path. | Expectations now depend on the forwarding policy (`forwarding.py`). An expectation that cannot be derived is `None`, never a guess. |
| 7 | `flow_affected` | "Source isolated" means "target is `path[0]`". | Uses the host's own access link, which needs no path. Identical on trees. |
| 8 | `Lab.read_ports` | Switch detection by `node_name.startswith("s")`. | Uses the set of switch names from the topology. |
| 9 | `Lab.read_ports` docstring, `Lab.start` | "12 interfaces"; only the interface count was checked. | Every interface is checked against the topology-derived inventory (`topology.interface_inventory`). |
| 10 | runner | Raw output fixed to `data/raw/small_v1`. | Default is `data/raw/<topology_id>`, which is unchanged for SMALL. |
| 11 | `build_small_dataset.quality` | `pair_rows_per_window_6`, `interface_rows_per_window_12`. | Expected rows per window come from each experiment (recorded probe pairs, 2 × links). The check name keeps the count when it is uniform (SMALL keeps its names). |
| 12 | `dataset.convert_v2`, `graph_schema` | `raw_relative_path` fixed to `small_v1`; flow text fixed to `PC-SHOP->SRV-LOCAL`. | Derived from the incident's `topology_id` and the experiments' flows. |
| 13 | `audit` | `UDP_WIRE_FACTOR` fixed to a 1200-byte payload. | Derived from the recorded `payload_bytes` (identical value). |
| 14 | `audit` connectivity check | The FAILED-phase signature must equal the expectation in every window. | Optional `transient_grace_windows` reconvergence allowance (default 0 = strict, as validated). |
| 15 | `run_small_mininet.py`, `OVSBridge` standalone | The topology is loop-free. | `forwarding.assert_emulation_safe` refuses cyclic topologies before any namespace or bridge is created. |
| 16 | `validate_scenario` | Already topology-generic: targets are validated against the spec. | Unchanged; it now runs against the selected topology. |

Out of scope (SMALL-only tools, unchanged): `analyze_small_scenarios.py` (SMALL report text),
`verify_small_iperf_receiver.py` (Stage A on SMALL), `catalog_small_data.py` (SMALL archive catalogue),
`scripts/legacy/`. A Stage A equivalent must be re-run on LARGE in Phase 2 (see §7).

## 2. Source files changed

| File | Change |
|---|---|
| `src/smartmall/topology.py` | `validate_spec`/`load_topology`/`TopologyError`, `summary` (bridges, redundant links, cycles), `mininet_names`, `host_addresses`, `interface_inventory`, `access_switch`, `canonical_pair`, `is_forest`/`is_spanning_tree`, pair- and active-link-restricted reachability, `path_links(active_links=…)` with `PathUndetermined`, `path_nodes`. |
| `src/smartmall/forwarding.py` (new) | Forwarding policies `tree`/`static_tree`/`stp`/`rstp`, path models, reachability semantics during faults, `assert_emulation_safe`. |
| `src/smartmall/probes.py` (new) | Deterministic probe-pair policies and link/host coverage report. |
| `src/smartmall/experiment.py` (new) | `build_plan`: one validated plan (topology, flow, fault, protocol, probes, forwarding, expectations, inventory, emulation readiness); protocol version selection. |
| `src/smartmall/scenarios.py` | `expected_effects(…, forwarding, pairs)`, `flow_affected(…, forwarding)`; adds `path_model` to `expected`; `GENERIC_PROTOCOL_VERSION = "scenario_v3"`. |
| `src/smartmall/emulation.py` | Generic `SmartMallTopo` (alias `SmartMallSmall`); `build_network` with the loop-safety check first. |
| `src/smartmall/audit.py` | Generalised checks for new-engine incidents (§3.4); payload-derived wire factor. New auditor version **`97107aef7023`**. |
| `src/smartmall/dataset.py` | Topology-derived raw path, row counts and flow description. |
| `scripts/run_small_scenario.py` | Topology, flow, probe, forwarding and grace options through `experiment.build_plan`; refuses unsafe topologies before creating anything; checks the Mininet interfaces against the inventory. |
| `scripts/run_small_scenario_campaign.py` | Optional config keys `topology`, `traffic`, `probe`, `forwarding`, protocol `transient_grace_windows`; validation and topology/probe summary in the dry run; refuses unsafe campaigns; manifest records the topology and the new modules. |
| `scripts/build_small_dataset.py` | `--topology`; per-experiment expected rows; refuses mixed-topology datasets. |
| `scripts/run_small_mininet.py` | `--topology`; refuses cyclic topologies. |
| `configs/large_phase1_dryrun.json` (new) | LARGE preparation campaign (dry run only): 16 runs across all fault families. |
| `tests/test_generalization.py` (new) | 36 tests (§4). |
| `README.md`, `docs/OPERATIONS.md`, `docs/README.md` | Status, layout, commands and index. |

Historical file names (`run_small_*`, `build_small_dataset`) are kept because manifests, reports and
tests reference them. They are documented as topology-independent.

## 3. Generalised architecture

```
topology JSON ──validate_spec──► spec ──┬─ mininet_names / host_addresses / interface_inventory  (construction)
                                        ├─ forwarding.normalize_forwarding(policy) ─► path model    (loop safety)
                                        ├─ probes.select_probe_pairs(policy)        ─► probe pairs  (telemetry)
config / CLI ──► experiment.build_plan ─┴─ scenarios.expected_effects/flow_affected ─► incident.json (ground truth)
                                              │
runner (Mininet, WSL) ── Lab: build_network (refuses loops) → port map == inventory → windows
                                              │
auditor ◄── counts from incident (probe pairs, windows) and topology.json (2 × links)
dataset ◄── per-experiment counts; one dataset per topology
```

### 3.1 Construction
`validate_spec` rejects the following, listing every problem: missing ids, duplicate nodes or links,
unsupported node types, unknown endpoints, self-loops, parallel links, host-to-host links,
bandwidth ≤ 0 or > 1000 Mb/s (Mininet ignores higher HTB rates), negative delay, multi-homed hosts,
fewer than 2 or more than 244 hosts (the address plan), and disconnected graphs.

Names are stable and follow file order: switches `s1..`, hosts `h1..`, and the address of host *i* is
`10.42.0.(10+i)/24`. `interface_inventory` predicts every interface name, following Mininet's port
numbering (switch ports from 1, host ports from 0). This was checked against the interfaces recorded
in a real SMALL experiment (identical, 12/12) and against Mininet `Topo` objects for SMALL, MEDIUM
and LARGE in WSL (identical, 86/86 on LARGE). At runtime the runner aborts if Mininet's actual port
map differs from the prediction.

### 3.2 Configuration
`experiment.build_plan` is the single validation path for the runner, the campaign runner and both
dry runs. It validates the following against the selected topology:
- fault type and target (link, node or switch)
- fault parameters, including bandwidth below the target link's own rate
- load
- flow endpoints: required when the load is above 0 and the topology has no frozen default
- protocol timing and `transient_grace_windows < rounds`
- probe policy and forwarding policy

The protocol version is `small_scenario_v2` only for `small_v1` + `all_pairs` + `tree`, that is,
exactly the validated protocol. Every other combination is `scenario_v3`.

### 3.3 Probe selection
| Policy | Pairs | Use |
|---|---|---|
| `all_pairs` | n(n−1)/2 (SMALL 6, LARGE 276) | default; SMALL unchanged |
| `explicit` | the listed pairs (validated hosts, no self-pairs or duplicates, canonicalised) | targeted studies |
| `access_coverage` | one pair per pair of access switches, plus one inside each access switch; hosts in rotation | LARGE: **36** pairs, 28 + 8 |

All policies are deterministic, use no randomness, and return canonical sorted pairs. On LARGE,
`access_coverage` probes all 24 hosts and every pair of access switches. Under the declared STP tree
it traverses every active link except `L3` (DSW-1–DSW-3), which carries no host-to-host traffic
because no access switch hangs below DSW-3 in that tree. This is a coverage gap that Phase 2 should
address, for example with DSW-3-specific evidence or a different root bridge.

### 3.4 Telemetry and audits
Collected telemetry is unchanged: ICMP semantics, counter deltas, tc sampling, receiver-side traffic
measurement and the separation of `incident.json` ground truth.

The auditor already took most counts from the incident (`probe_pairs`, windows) and from
`topology.json` (2 × links). For incidents written by the generalised runner (marked by
`protocol.probe_policy`), it also:

- checks that the probed pairs equal the configured probe policy (`icmp_pairs_match_probe_policy`);
- checks that the sampled interfaces equal the topology inventory in every window
  (`interface_inventory_matches_topology`);
- **fails** if an expectation was undetermined (`expectations_determined`), instead of treating it as
  known;
- applies `transient_grace_windows`. In the first *k* FAILED windows, extra unreachable pairs are
  tolerated as reconvergence and reported in `transient_unreachable_pairs` and as a warning. The
  expected disrupted pairs are still required in every window. The default is 0 (strict).

Archived `small_scenario_v2` incidents carry none of these markers and get exactly the previous
checks. The auditor version changes from `993a4b44e694` to **`97107aef7023`** (SHA-256 of
`audit.py`, as before). No re-audit was written into `data/audits`; the comparison in §5 was written
to a scratch directory.

### 3.5 Redundancy: expectations without "every failure disconnects"
`forwarding.normalize_forwarding` turns a policy into a path model:

| Mode | Path model | Reachability during a fault | Emulation (Phase 1) |
|---|---|---|---|
| `tree` (loop-free only) | `unique_tree_path` | surviving topology | **allowed** (SMALL) |
| `static_tree` + `blocked_links` | `static_forwarding_tree` | active tree only (no repair) | refused |
| `stp`/`rstp` + `blocked_links` | `declared_spanning_tree_unverified` | detected failures (admin-down, carrier loss): surviving topology; silent black hole: pre-failure tree | refused |
| `stp`/`rstp` without a tree | `undetermined` | as above; black hole and impaired pairs are **undetermined** | refused |

`blocked_links` must leave a spanning tree (34 active links on LARGE). The LARGE dry-run config
declares the tree expected under default OVS priorities: root DSW-1 (`s1`), with ties broken toward
the lower bridge ID. It blocks L2, L5, L10, L15, L20, L25, L30, L35 and L40. This tree is a
**hypothesis**: Phase 2 must observe the real one.

Example expectations on LARGE: disrupted / impaired counts over the 36 `access_coverage` pairs, flow
PC-SHOP-01 → SRV-WEB.

| Scenario | STP + declared tree | static tree | STP, no tree |
|---|---|---|---|
| LINK_FAILURE L9 (RETAIL-A active uplink) | 0 disrupted, flow on failed path | 7, flow disconnected | 0, flow path undetermined |
| LINK_FAILURE L10 (blocked backup uplink) | 0, flow unaffected | 0, flow unaffected | 0 |
| LINK_FAILURE L11 (host access link) | 3, flow disconnected (source) | 3 | 3 |
| LINK_FAILURE L1 (DSW-1–DSW-2) | 0 | 15 | 0 |
| LINK_DELAY / LINK_LOSS L39 | 7 impaired, flow impaired | 7 impaired | **undetermined** |
| LINK_BANDWIDTH L42 (SRV-WEB access) | 3 impaired | 3 impaired | **undetermined** |
| NODE_FAILURE DSW-2 | 0 (reconverges) | 18 | 0 |
| NODE_FAILURE SW-RETAIL-A | 8 | 8 | 8 |
| SWITCH_BLACKHOLE DSW-2 | 18 (not seen by STP) | 18 | **undetermined** |

## 4. Automated test results

| Environment | Result |
|---|---|
| Windows, Conda `cenv` (Python 3.12.15) | **91 tests, OK** (2 skipped: the Mininet `Topo` tests, which need Mininet) |
| WSL Ubuntu 22.04 (Python 3.10.12, Mininet 2.3.0, OVS 2.17.12) | **91 tests, OK** (0 skipped) |

There were 55 tests before Phase 1 (all still pass) and 36 new ones in `tests/test_generalization.py`:

- **Topology**: SMALL inventory, names and addresses; prediction equal to the recorded SMALL
  interfaces; LARGE and MEDIUM parsing (counts, cycles, bridges); 13 malformed-topology cases; paths
  that require a forwarding tree.
- **Forwarding**: SMALL tree default; loops refused for plain bridges (LARGE, MEDIUM); declared and
  invalid trees (7 cases); no redundant mode can be instantiated.
- **Expectations**: SMALL values unchanged; redundant link failure versus static tree; access link;
  power-off versus black hole; degradation without a path model; flow relations.
- **Probes**: SMALL all pairs; `access_coverage` determinism, size, coverage and the L3 gap; explicit
  pair validation (6 invalid cases).
- **Plans and campaigns**: SMALL default plan and inventory; LARGE plan prepared but not instantiable;
  10 invalid inputs on LARGE plus a SMALL name on LARGE; SMALL campaign commands carry no new
  options; LARGE dry-run config; unknown campaign keys rejected.
- **Audit**: a genuine SMALL run re-marked as a new-engine incident passes the new checks; legacy
  incidents get no new checks; undetermined expectation fails; probe rows must match the policy; the
  grace windows behave as specified (strict fails, 1 window fails, 3 windows pass with a warning).
- **Dataset and graph**: LARGE graph schema indices; SMALL `graph_schema.json` identical to the
  committed one; `graph_loader` on a LARGE-shaped dataset (35 × 43, host-only probe masks).
- **WSL only**: Mininet `Topo` ports, bandwidth and delay equal the inventory for SMALL, MEDIUM and
  LARGE; `build_network` raises before creating anything for LARGE.

## 5. SMALL compatibility verification

The reference was the code at `668d617`, exported unchanged and run from a scratch directory.

| Check | Result |
|---|---|
| Re-audit of all 168 archived v2 experiments (B/C/D pilots and full campaigns) | 168/168 PASS before (`993a4b44e694`) and after (`97107aef7023`); all 168 audit JSONs **byte-identical** apart from `auditor_sha256` |
| Rebuild of `small_dataset_v2` from the same campaigns | `experiments`, `pair_window`, `interface_window`, `flow_window`, `labels_window`, `feature_dictionary`, `graph_schema`, `quality_report` **byte-identical**; 165 experiments, 1,431 windows, 19/19 checks. `build_manifest.json` differs only in `built_at_utc` and source hashes. |
| Runner `--dry-run`, 11 SMALL scenarios (all families, 0/5/40 Mb/s) | every previous key identical; `expected` gains only `path_model: unique_tree_path`; protocol `small_scenario_v2`; emulation ready |
| Campaign `--dry-run` of the six `configs/small_*.json` | output **byte-identical** |
| Runner commands generated for those campaigns (162 runs) | identical |
| Interface names predicted for SMALL vs recorded in `scn_20261125T154614Z_d7cbfa` | identical (12/12) |

The committed dataset, the raw evidence and the archived audits were not modified. The rebuilds and
re-audits went to a scratch directory.

## 6. Offline validation of LARGE

- `topologies/large.json` validates: 35 nodes (11 switches, 24 hosts), 43 links, 86 interfaces,
  276 host pairs, connected, not a tree, 9 independent cycles. The 24 host access links are critical
  links; the 19 switch-to-switch links are redundant.
- `configs/large_phase1_dryrun.json --dry-run`: 16 runs across all seven fault families, protocol
  `scenario_v3`, 36/276 probe pairs, estimated about 26 minutes (uncalibrated for LARGE). The output
  ends with *Emulation NOT ready for 16/16 runs*.
- Inventory per run: 9 windows, 324 ICMP rows, 1,548 port samples, 774 port deltas.
- Refusals, all before any file, namespace or bridge exists:
  - the runner on LARGE without `--dry-run` (exit 2);
  - the campaign runner on the LARGE config;
  - `run_small_mininet.py --topology topologies/large.json` (non-zero exit);
  - `build_network(LARGE, …)` in WSL;
  - `tree` forwarding on LARGE or MEDIUM, which is reported as a broadcast-storm risk.
- Invalid LARGE inputs are rejected: unknown link, host as black-hole target, SMALL node names,
  load without flow, non-host or identical flow endpoints, and invalid blocked-link sets.

## 7. Network and forwarding issues reserved for Phase 2

1. **Loop prevention in practice.** Enable OVS STP/RSTP (`OVSBridge(stp=True)` or `ovs-vsctl set
   bridge … stp_enable/rstp_enable`) and verify that no broadcast storm occurs. Measure convergence
   time after start: classic 802.1D takes about 30 s with listening and learning; RSTP takes seconds.
   Gate `pingAll` and the HEALTHY phase on convergence. Mininet's `waitConnected` is not sufficient.
2. **The real active tree.** Read the port roles and states from OVS, compare them with the
   declared `blocked_links`, and record them in `incident.json` as evidence. Bridge IDs come from
   Mininet DPIDs (name-derived); if the tree is wrong, set the priorities explicitly.
3. **Reconvergence after faults.** Measure the outage per fault family (admin-down, carrier loss,
   power-off) to calibrate `transient_grace_windows`, `settle_s` and the recovery timeout. Re-adding
   a link also triggers reconvergence (port states moving back to forwarding), which affects the
   RECOVERED phase.
4. **Black hole semantics.** Verify that OVS STP keeps forwarding BPDUs or keeps port roles when
   `fail-mode secure` and the flows are deleted. Phase 1 models a silent black hole as *not* detected
   (traffic lost on the pre-failure tree). Restoring `fail-mode standalone` must also restore
   STP-consistent forwarding.
5. **`static_tree` enforcement.** How blocked links are held down (admin-down before any bridge
   forwards, or not instantiated) is not implemented. Their failure semantics must stay meaningful.
6. **Sampling cost.** Interface sampling issues 4 commands per interface per window (`ip`/`tc`, before
   and after). With 86 interfaces this is about 344 commands, roughly 4 s at about 12 ms each, which
   is inside the 4 s window. Batch `tc -s qdisc show` per namespace (switches share the root
   namespace), as `read_ports` already does for counters, then re-validate the window duration
   checks.
7. **Probe load and window length.** 36 concurrent pings (versus 6 on SMALL) plus `pingAll` (552
   pings) at start-up. Re-validate the timing and the absence of probe-induced loss.
8. **Traffic checks under reroute.** `flow_on_failed_path` and `flow_path_undetermined` are not gated
   by the traffic check. With redundancy, the flow should resume after reconvergence; define and
   validate that check.
9. **Stage A on LARGE.** Re-verify the iperf3 receiver measurement on the new paths, including
   multi-hop 1 Gb/s uplinks.
10. **DSW-3 observability.** Under the expected tree, `L3` carries no host traffic. Decide whether
    this is acceptable for localisation or whether the probe or root policy should change.
11. **MAC-learning tables after a topology change.** Stale entries after a reroute may cause
    transient loss independent of STP. Measure it (`ovs-appctl fdb/show`, or the flush on topology
    change).

## 8. Local Git commit

A local commit containing the Phase 1 changes, made on `main` and not pushed. The commit hash is
reported in the review message.

## 9. Readiness for Phase 2

**Ready to start Phase 2 (forwarding validation), not ready for LARGE experiments.**

- **Ready.** Construction, configuration, probing, expectations, audit and dataset paths are
  topology-independent and tested. SMALL is provably unchanged. LARGE can be fully prepared offline.
  Unsafe instantiation is blocked by construction.
- **Missing before any LARGE campaign.**
  - An implemented and validated loop-prevention mode (§7.1–7.5).
  - A measured convergence and recovery budget to calibrate the grace windows and timeouts.
  - Batched tc sampling with re-validated window timing (§7.6–7.7).
  - A Stage A receiver check on LARGE (§7.9).

  Once a mode is validated, add it to `forwarding.EMULATION_SUPPORTED_MODES` and record the observed
  tree in `blocked_links`. The rest of the pipeline then applies unchanged.
