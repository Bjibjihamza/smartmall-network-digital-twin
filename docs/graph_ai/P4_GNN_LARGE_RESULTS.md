# P4 GNN v4 on LARGE: frozen results and corrected interpretation

**Status:** the v4 results were frozen on 2026-12-03. This note corrects how the 2026-12-03
progress report read them. The numbers themselves are unchanged.

## What is frozen

| Item | File | SHA-256 |
|---|---|---|
| contract | `configs/p4_gnn_large.json` | `9db19058e1f8df586dffa3131c6d76748aa0649bfb70ff9a5a71c3a2eebde803` |
| protocol | `docs/graph_ai/P4_GNN_LARGE_PROTOCOL.md` | `613a6eeaddb19345b70196ad956cb75c6d65832c33974dbec610034d7f6fd0fb` |
| runner | `scripts/run_p4_gnn_large.py` | `4dd0dff8816fb1b3f7c729a2fc3730110a7b766c0677ec9c519ac9f62e574c83` |
| run manifest | `data/results/p4_gnn_v4_large/dataset-large-phase4c-final/run_manifest.json` | `876bda19690bf9c69c153bd525e8d919ded34a5046c3f9b661348de27f3ad02c` |

- **Run manifest:** lists the SHA-256 of every result file. `tests/test_p4_gnn_large.py` checks those
  hashes.
- **Read only:** the SMALL → LARGE transfer contract (`configs/p4_transfer_small_large.json`) pins all
  four files above. The transfer runner stops if any of them changes.

## Correction 1: `S3_grouped_G1G2` is not a wash

**What the report said:** on unseen locations (S3), the GCN was no better than the local MLP or B3_GB.

**What is true:** that holds for `S3_location` only. On `S3_grouped_G1G2` the GCN has the best mean.

All active windows, Top-1 by outer fold:

| method | fold 1 | fold 2 | fold 3 | fold 4 | fold 5 | mean ± std |
|---|---|---|---|---|---|---|
| GCN | 0.448 | 0.600 | 0.493 | 0.382 | 0.740 | 0.533 ± 0.140 |
| MLP_local | 0.531 | 0.634 | 0.373 | 0.320 | 0.678 | 0.507 ± 0.157 |
| B3_GB | 0.267 | 0.581 | 0.400 | 0.333 | 0.722 | 0.461 ± 0.187 |

- **GCN vs B3_GB:** the GCN is higher in **all 5 folds**. The gaps in Top-1 are +0.181, +0.019,
  +0.093, +0.049 and +0.018; in MRR they are +0.112, +0.010, +0.087, +0.029 and +0.043. Three of the
  five gaps are under 0.05 Top-1.
- **GCN vs MLP_local:** the GCN wins 3 of 5 folds (folds 3, 4, 5) and loses folds 1 and 2.
- **Caution:** the spread between folds (std 0.14 to 0.19) is larger than every mean difference.
  This is a consistent edge over B3_GB, not a demonstrated GCN advantage.

**Packet-rate subset (`ping_missed_rate_flagged`):** the report called the GCN "the weakest model"
on unseen locations. That is true on `S3_location` only:

| split | GCN | MLP_local | B3_GB |
|---|---|---|---|
| `S3_location` | 0.347 (lowest) | 0.747 | 0.747 |
| `S3_grouped_G1G2` | 0.590 | 0.802 | 0.386 (lowest) |

All values are Top-1, pooled over folds.

**What each grouped fold holds out:** a whole G1+G2 structural ambiguity group. For example, fold 1
holds out DSW-2, L1, L14 and L39 together. So in fold 1, neither L1 nor L39 was faulted in training.

## Correction 2: L39 is the twin of L1, not a rerouted link

**What the report said:** on held-out L1 failures the GCN blames L39, "the link that receives
rerouted traffic".

**What is true:** L39 does not receive rerouted traffic; it loses traffic. This is shown by the
read-only audit `scripts/audit_large_l1_l39.py` (output in
`data/results/p4_gnn_v4_audit/dataset-large-phase4c-final/`, with the saved telemetry and the
export deltas).

**The flow path:**
- The 5 Mbit/s flow normally goes DSW-1 → **L1** → DSW-2 → **L39** → SW-SERVICES. Both links carry it
  in series.
- When either link fails, RSTP moves the flow to DSW-1 → **L3** → DSW-3 → **L40** → SW-SERVICES.
- Mean tx rate in Mbit/s, warm-up → failed:

| fault | L1 | L39 | L3 | L40 |
|---|---|---|---|---|
| LINK_FAILURE:L1 | 5.19 → 0.00 | 5.18 → **0.03** | 0.00 → 5.20 | 0.01 → 5.21 |
| LINK_FAILURE:L39 | 5.19 → **0.14** | 5.18 → 0.00 | 0.00 → 5.21 | 0.01 → 5.22 |

**What this means:**
- An L1 failure and an L39 failure look almost the same in the rate inputs. Both links fall by about
  5 Mbit/s and both alternates rise by about 5 Mbit/s.
- The only difference is a small leftover rate on the link that is still up: 0.03 to 0.14 Mbit/s, or
  roughly 10 to 25 packets per second.
- The marginal rules already place DSW-2, L1 and L39 in one ambiguity set.
- `observed_flow_links` in `experiment_eval` lists links whose flow *changed*. It does not list links
  that gained traffic.

**What the models do:** the saved v4 predictions show that the GCN tends to pick whichever twin it
was trained on.

| held-out fault | split / fold | twin faulted in training? | GCN top answer | MLP_local top answer |
|---|---|---|---|---|
| LINK_FAILURE:L1 | `S3_location` fold 4 | yes (L39) | L39 in 67 of 75 rows | L1 in 75 of 75 |
| LINK_FAILURE:L39 | `S3_location` fold 2 | yes (L1) | L1 in 75 of 75 | L39 in 69 of 75 |
| LINK_FAILURE:L1 | `S3_grouped` fold 1 | no (twin also held out) | L39 in 73 of 75 | L1 in 75 of 75 |

**The corrected reading:**
- On held-out twins, the GCN mixes the failed link's signal with its neighbourhood. Its answer then
  follows a twin it was trained on, or, in grouped fold 1, L39 even though neither twin was faulted
  in training.
- The local MLP scores each link from its own row, so it can use the small leftover rate on the
  link that is still up.
- This is twin confusion inside one ambiguity set. It is not blame shifted onto the rerouting
  path: no method ranks L3 or L40 at the top.
