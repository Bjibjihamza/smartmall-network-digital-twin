# S3_grouped_G1G2: `small_dataset_v2`

Separate outer split; the S1/S2/S3 manifests in the parent folder are unchanged.

Rule: targets that appear in each other's official G1+G2 structural sets are held out together (transitively). Pairwise ambiguity sets for scoring stay in `data/eval_meta/` and are not these groups.

## Groups with several targets

- DSW-1, L1, L2
- L3, PC-ADM
- L4, SRV-LOCAL
- L5, PC-SHOP
- L6, POS

Not used: also joining through structurally undetectable experiments (whose set is every candidate that likewise shows nothing) would merge 11 targets into one group holding 132 of 156 fault experiments, leaving the link families absent from that fold's training.

## Coverage

| fold | test | train | test targets | families absent from train |
|---|---|---|---|---|
| 1 | 51 | 114 | DSW-1, L1, L2 | - |
| 2 | 54 | 111 | L5, PC-SHOP, SW-ADM | LINK_BANDWIDTH |
| 3 | 60 | 105 | L3, L4, L6, PC-ADM, POS, SRV-LOCAL, SW-COM | - |

## Crossings after grouping

A crossing is a test experiment whose official G1+G2 set holds another target faulted in that fold's training.

- structurally detectable test experiments crossing: 0
- structurally undetectable test experiments crossing: 6 (LINK_BANDWIDTH:L5 x6)

Undetectable experiments predict no change, so their set is every candidate that also predicts none. They carry no location signal to leak and are scored as undetectable, not by set membership.
