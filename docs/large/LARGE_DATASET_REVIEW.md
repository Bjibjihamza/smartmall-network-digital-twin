# LARGE dataset review: what to correct in the next dataset

**Status:** design input, written after P8. Nothing here changes the frozen LARGE dataset
(`data/processed/dataset-large-phase4c-final`) or any P4–P8 result. It lists the weaknesses of the
LARGE campaign that limit localization, and the requirements a next dataset must meet.

**Every figure has a source.** `scripts/build_large_dataset_review.py` recomputes them from frozen
files only and writes `data/results/large_dataset_review_v1/summary.json`. The four source files and
their SHA-256 are in `sources.json` next to it.

```powershell
conda run -n cenv python -I scripts/build_large_dataset_review.py
```

Scores below are pooled over all active windows of the LARGE in-dataset runs
(`p4_gnn_v4_large`), **Top-1 / set hit**:
- **Top-1:** the true target is ranked first (pessimistic ties).
- **Set hit:** every candidate tied at the top lies in the true target's structural set, meaning the
  candidates whose predicted G1+G2 signature equals the target's.

## Summary

The campaign itself is sound:
- 225/225 runs were accepted, and 224/225 measured observability classes agreed with the prediction
  (production final report).
- The labels are what was injected.
- The leakage safeguards hold.

What limits localization is **which components were faulted and how they were observed**, not how the
data was produced.

| # | Axis | LARGE today | Impact |
|---|---|---|---|
| 1 | Target coverage | **22 of 78** candidates are ever faulted | high |
| 2 | Targets vs repetitions | 36 fault conditions × 5 repetitions | high |
| 3 | Observability | 7 conditions (35 of 180 fault runs) invisible to probes; no probe targets a switch | high |
| 4 | Ambiguity | **255 of 540** active windows have a structural set larger than one | medium |
| 5 | Traffic | one flow per run, 5 Mb/s; F1 carries 40 % of runs | medium |
| 6 | Structure | one topology, one spanning tree, root DSW-1 never faulted | medium |
| 7 | Fault realism | one fault at a time, abrupt, one or two intensities, L2 only | medium |
| 8 | Balance | fault families from 5 to 30 runs | low |
| 9 | Evaluation | the headline score mixes localisable and invisible-by-design faults | reporting |

## 1. Target coverage

| Kind | Candidates | Ever faulted |
|---|---:|---:|
| link | 43 | 15 |
| switch | 11 | 4 (DSW-2, DSW-3, SW-RETAIL-A, SW-SECURITY) |
| host | 24 | 3 (PC-SHOP-02, PRINTER-ADM, SRV-MONITOR) |
| **total** | **78** | **22** |

**Why it matters**
- 56 candidates are never the answer.
- In the repetition split, a model can partly learn which 22 components fail. The repetition Top-1
  (GCN 0.846) is therefore optimistic.
- In the unseen-target split, the held-out target has few faulted neighbours of the same kind to
  generalise from.

**Requirement:** fault every position class in every zone at least once:
- distribution uplink;
- standby uplink;
- inter-distribution link;
- access link;
- distribution switch;
- access switch;
- host.

## 2. More targets, fewer repetitions

Each of the 36 fault conditions has 5 repetitions, and a target receives 5 to 20 fault runs.
Repetitions mostly re-measure the same signature.

**Requirement:** for the same run budget, trade repetitions for distinct targets. Keep 2–3
repetitions per condition, which is enough for the repetition split and for noise estimates.

## 3. Observability

- **Invisible faults.** 7 fault conditions (35 of 180 fault runs) are predicted invisible to probes
  by design:
  - standby links L10 and L40;
  - L1 and DSW-2, whose detour has equal length;
  - DSW-3 failure and black hole, a standby-only switch;
  - the non-binding L42 cap.
- **No probe sees a switch.** Probes run host to host only. Unseen-target Top-1 on switch targets is
  0.010 (B3_GB), 0.103 (GCN) and 0.139 (MLP_local).
- **Blocked links look alike.** These nine links, blocked at startup, plus L3, share one signature:
  L2, L5, L10, L15, L20, L25, L30, L35, L40.

**Requirement**
- Add probes to switch management addresses. The Cisco v3 reference network gives every switch an
  address on management VLAN 90, so these probes are realistic.
- Route flows over more links.
- Keep a small, labelled set of invisible conditions for detection-limit analysis.

## 4. Ambiguity

255 of 540 active windows have a structural set larger than one. Examples:
- L43 ≡ SRV-MONITOR;
- L8 ≡ PRINTER-ADM;
- the two SW-SECURITY faults;
- links in series on one flow.

| Unseen target (`S3_location`) | GCN | MLP_local | B3_GB |
|---|---|---|---|
| all active (540) | 0.432 / 0.660 | 0.476 / 0.668 | 0.507 / 0.693 |
| unambiguous (285) | 0.559 / 0.559 | 0.516 / 0.516 | 0.565 / 0.565 |
| ambiguous (255) | 0.289 / 0.773 | 0.431 / 0.837 | 0.443 / 0.835 |
| link targets (390) | 0.515 / 0.691 | 0.579 / 0.692 | 0.669 / 0.764 |
| switch targets (105) | 0.103 / 0.402 | 0.139 / 0.434 | 0.010 / 0.295 |
| host targets (45) | 0.480 / 1.000 | 0.373 / 1.000 | 0.267 / 1.000 |

On ambiguous windows, set hit is far above Top-1: the models find the right group, and lose only
the tie-break inside it.

**Requirement:**
- store the structural-set id with every fault window in the dataset itself;
- report set hit next to Top-1 from the start.

## 5. Traffic

- One flow per run at 5 Mb/s, or 40 Mb/s for congestion.
- Five named flows; F1 has 90 of 225 runs (40 %).
- No background traffic and no service traffic (DNS, HTTP, DHCP).

**Requirement:** several concurrent flows, variable loads and background traffic. More links then
carry traffic, which also helps axis 3.

## 6. Structure

One topology and one RSTP tree. The root DSW-1 was excluded from faults because root re-election had
not been validated.

**Requirement:**
- vary bridge priorities so that more than one tree is seen;
- validate and include a root failure;
- add at least one other topology. The Cisco v3 network (2 distribution switches, 5 access zones)
  is the natural candidate.

## 7. Fault realism

- Every run has one fault, an abrupt start, and one or two fixed intensities per family.
- All families are layer 2 / physical.

**Requirement**
- **First:** intensity ranges, and intermittent or gradual faults.
- **Later, needs engine work:**
  - concurrent faults;
  - layer-3 and service faults: gateway failover (HSRP/VRRP), NAT, DHCP or DNS server down, a
    blocking ACL.

## 8. Balance

Fault-family run counts:

| Family | Runs |
|---|---:|
| `link_failure_reroute` | 30 |
| `latency` | 25 |
| `packet_loss` | 25 |
| `access_link_failure` | 20 |
| `switch_failure` | 20 |
| `congestion` | 15 |
| `host_failure` | 15 |
| `silent_switch` | 15 |
| `link_failure_standby` | 10 |
| `capacity_not_binding` | 5 |

**Requirement:** balance by family **and** by target kind in the design. Report macro-averages
alongside pooled scores.

## 9. Evaluation

The design document (§3) states that the invisible conditions "must not be reported as localisable
from probes". The P8 headline Top-1 nevertheless averages all 540 active windows.

**Requirement:** report every regime by observability class, from the first result table:
- localisable;
- ambiguous (with set hit);
- invisible by design;
- overall, kept as a reference.

## Not a defect: the warm-up reference

The three warm-up windows are known-normal and are used as the per-experiment reference. "L40 active
in warm-up" in P6/P7 means the link carried control traffic before the fault and reads 0 during it.
It does not mean the fault was already active.

## Keep as is

- The audit chain, the prediction check before each campaign, and the exclusion of failed runs.
- The label/feature separation and the G1/G2/G3 feature groups.
- Experiment-level splits and held-out-target splits.
- The shared schema between SMALL and LARGE.
- Hashed sources and byte-stable rebuilds.

## Acceptance checks for the next dataset design

These thresholds are proposals, to be confirmed when the next campaign is designed. A design is
ready when its offline design check shows all of these:
1. Every position class (axis 1) is faulted in every zone.
2. At least 60 % of the candidates are faulted at least once.
3. Every switch is the target of at least one probe.
4. Invisible conditions are at most 10 % of fault runs, and each is labelled.
5. Every fault window carries its structural-set id and observability class.
6. No flow carries more than 25 % of runs.
7. Fault families differ by at most a factor of 2 in run count.
8. More than one spanning tree is present.
