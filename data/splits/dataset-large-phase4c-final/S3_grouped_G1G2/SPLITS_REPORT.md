# S3_grouped_G1G2: `dataset-large-phase4c-final`

Separate outer split; the S1/S2/S3 manifests in the parent folder are unchanged.

Rule: targets that appear in each other's official G1+G2 structural sets are held out together (transitively). Pairwise ambiguity sets for scoring stay in `data/eval_meta/` and are not these groups.

## Groups with several targets

- DSW-2, L1, L14, L39
- L43, SRV-MONITOR
- L8, PRINTER-ADM

Not used: also joining through structurally undetectable experiments (whose set is every candidate that likewise shows nothing) would merge 19 targets into one group holding 160 of 180 fault experiments, leaving the link families absent from that fold's training.

## Coverage

| fold | test | train | test targets | families absent from train |
|---|---|---|---|---|
| 1 | 59 | 166 | DSW-2, L1, L14, L39 | - |
| 2 | 44 | 181 | L10, L28, L4, PC-SHOP-02 | - |
| 3 | 44 | 181 | L40, L42, SW-RETAIL-A, SW-SECURITY | - |
| 4 | 39 | 186 | DSW-3, L11, L43, L6, SRV-MONITOR | - |
| 5 | 39 | 186 | L24, L29, L8, L9, PRINTER-ADM | - |

## Crossings after grouping

A crossing is a test experiment whose official G1+G2 set holds another target faulted in that fold's training.

- structurally detectable test experiments crossing: 0
- structurally undetectable test experiments crossing: 25 (LINK_BANDWIDTH:L42 x5, LINK_FAILURE:L10 x5, LINK_FAILURE:L40 x5, NODE_FAILURE:DSW-3 x5, SWITCH_BLACKHOLE:DSW-3 x5)

Undetectable experiments predict no change, so their set is every candidate that also predicts none. They carry no location signal to leak and are scored as undetectable, not by set membership.
