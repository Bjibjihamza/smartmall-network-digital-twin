# P5 explainability: case study on the frozen transfer results (contract `p5-explain-cases-v1`)

**Status:** first P5 step, 2026-12-03.
- **Cases and perturbations:** [`configs/p5_explain_cases.json`](../../configs/p5_explain_cases.json),
  fixed before any perturbed score was computed.
- **Runner:** `scripts/run_p5_explain.py`.
- **Helpers:** `src/smartmall/explain.py`.
- **Tests:** `tests/test_p5_explain.py`.
- **Generated tables:** `data/results/p5_explain_v1/small_dataset_v2__to__dataset-large-phase4c-final/CASES.md`.

**Scope:** this step builds no viewer, trains no GraphSAGE, and fits no deeper GCN or new grid.

## What is explained

The models are the SMALL → LARGE transfer models of `p4-transfer-v5`: the GCN, MLP_local and B3_GB,
fitted only on SMALL. They are explained on LARGE windows whose results are frozen.

**Every case has three parts, kept apart:**
1. **Measured:** the window's inputs, each as a value and a change versus that experiment's own
   warm-up. These are symptoms, not causes.
2. **Model behaviour:** each method's top three, the ranks of the watched candidates (per seed for the
   GCN and MLP_local), and the shift in score and rank when one piece of evidence is neutralized.
3. **Injected fault:** the ground truth (family, target, phase, structural set). It is read only
   after every score exists.

**Scores:**
- For the GCN and MLP_local, "p" is the softmax over the 78 candidates, averaged over the 5 seeds.
- For B3_GB it is the per-candidate GB probability, so the values do not sum to 1.
- Ranks are pessimistic: a tie counts against the candidate.

## Checkpoints

The transfer run saved scores, not weights, so no checkpoint existed for any model.

**How they were recreated:**
- Each model was refitted with the frozen selected configuration (GCN 3 layers, wd 1e-4; MLP_local
  1 layer, wd 1e-4; B3_GB lr 0.05, depth 3, 200 iterations).
- Training used all 450 SMALL active windows and the same seeds (0-4; the v1 seed for B3).

**How they were verified, before any case was explained:**
- **All windows:** on all 540 LARGE active windows and every seed, the largest score difference is
  5e-7 (the saved CSV has 6 decimals) and no target rank changed.
- **The case windows:** their one-window inputs and scores equal the full-export ones exactly.

## Evidence operations and realism

Only the case window changes; training data, standardization and the propagation operator stay as
they were.

| operation | what it does |
|---|---|
| `zero_value` | the value becomes 0, so the delta becomes minus the warm-up level |
| `no_change` | the delta becomes 0: the warm-up level, as in a healthy window |
| `unobserved` | value 0 and mask 0, as the exporter writes a missing measurement |
| `swap_links` | the rows of two links and of their interface ends are exchanged |

**Realism checks.** Each perturbation is checked automatically: does every changed element's mask
pattern occur in the SMALL or LARGE inputs, and is every value inside the observed range?

**Flagged unrealistic** means the automatic check failed, or the input cannot come from one real
network state (for example, a down link that keeps its packet rate). **Flagged perturbations are
not evidence about how the model behaves on real incidents.**

## Case A: L1 versus L39 (window `c77ddc` w05, LINK_FAILURE:L1)

**Measured:**
- L1 reads 0 on every counter: −5.20 Mb/s and −548 pkt/s versus warm-up.
- L39 dropped by the same flow (−5.12 Mb/s) but keeps a **residual of 0.06 Mb/s and 12.75 pkt/s**.
- The alternates L3 and L40 each gained about +5.2 Mb/s.
- DSW-2 lost about 5 Mb/s in total. Switches carry no probes.

**Model behaviour** (L1 / L39 rank, seed-mean p):

| method | unchanged | residual on L39 → 0 | twins swapped |
|---|---|---|---|
| GCN | L1 2, L39 **1** (0.122 / 0.774) | L39 1 (0.107 / 0.800) | L39 1 (0.068 / 0.848) |
| MLP_local | L1 **1** (0.554 / 0.444) | L1 1 (0.526 / 0.471) | L39 **1** (0.444 / 0.554) |
| B3_GB | L1 **1** (0.481 / 0.219) | tie, both rank 2 (0.481 / 0.481) | L39 **1** (0.219 / 0.481) |

**Reading:**
- **B3_GB** separates the twins with the residual only: remove it and the twins tie; move it and
  the answer moves with it.
- **MLP_local** follows the residual too. The swap flips its answer. Zeroing the residual narrows
  its margin from 0.11 to 0.055, because the reverse-direction packet rates (13 vs 6 pkt/s) still
  differ.
- **The GCN** says L39 whatever the residual does. Its L1/L39 choice in this window does not come
  from the twin-separating measurement. This matches the v4 audit (`P4_GNN_LARGE_RESULTS.md`): the
  transferred GCN also says L39 on every LARGE L39 window, so its L39 "hits" show no skill.

**Realism:**
- Both perturbations pass the automatic checks.
- Zeroing the residual gives the measured pattern of a double failure (L1 and L39), not of either
  single fault.
- The swap is close to a measured L39 failure (the audit records 0.14 Mb/s left on L1).

**Injected fault:** LINK_FAILURE on L1, phase `failed`. G1+G2 structural set: DSW-2, L1, L39.

## Case B: packet-rate evidence on L10 and L40

The windows are `e4e7ad` w05 (LINK_FAILURE:L10) and `e6d6eb` w05 (LINK_FAILURE:L40).

**Measured:**
- Neither link carries a data flow. Its loss shows almost only in packet rate:
  - L10: −5.0 pkt/s and −0.01 Mb/s;
  - L40: −6.0 pkt/s and −0.01 Mb/s.
- The other one of the pair gains a little: L40 +1.5 pkt/s in the L10 window, L10 +3.7 pkt/s in the
  L40 window.
- Device totals barely move (under 0.15 Mb/s).

**Model behaviour, unchanged:** all three methods put the target first.
- **GCN:** 3 of 5 seeds for L10, 4 of 5 for L40, with a **nearly flat distribution** (top p 0.035 and
  0.037; the runners-up L2 and L3 are at 0.03).
- **MLP_local:** p 0.08 and 0.15.
- **B3_GB:** 0.40 and 0.46, with runners-up at 0.25 to 0.35.

**Neutralizing the target's packet rate:**

| perturbation | flagged | GCN target rank | MLP_local target rank | B3_GB target rank |
|---|---|---|---|---|
| target pps **no change** (warm-up level) | **unrealistic** (down link keeps its packet rate) | L10 1 → 5, L40 1 → 1 (p 0.037 → 0.031) | L10 1 → 3, L40 1 → 1 (p 0.151 → 0.048) | L10 1 → 43, L40 1 → 43 |
| target pps **unobserved** | **unrealistic** (this end mask pattern never occurs in either dataset) | stays 1, p rises (×2.5) | stays 1, p rises to 0.92 / 0.95 | 1 → 43 |
| every pps unobserved | **unrealistic** | switches DSW-2/DSW-3/DSW-1 move to the top | target 43 | target 43 |

**Reading:**
- **B3_GB** depends entirely on the packet-rate loss. Without it, the target drops out of the top 40.
- **MLP_local and the GCN** keep only part of the signal once the packet-rate loss is gone. Their
  margins collapse (the MLP's L40 p falls from 0.15 to 0.05), and L10 drops to rank 3 (MLP) or 5
  (GCN).
- **Masking the measurement instead of zeroing its change makes the learned models *more* sure.**
  Training never contained "packets missing, bytes present", so they extrapolate. This shows why
  the unrealistic flag matters: read alone, that row would say "the packet rate is not needed".
  Only `no_change` is a usable test, and it is itself physically inconsistent, so it bounds the
  evidence rather than replaying an incident.
- The v4 refit ablation (models retrained without packet-rate inputs) agrees in part: B3_GB lost
  the most Top-1 on L10 and L40 in `S1_repetition` and `S3_location`, while on `S3_grouped_G1G2`
  the GCN lost more (L10 0.547 → 0.413, L40 0.667 → 0.560).

## Case C: transferred node failure, GCN ahead of B3_GB (window `f3f8a7` w04, NODE_FAILURE:SRV-MONITOR)

**Measured:**
- SRV-MONITOR: probes reach it 0 % of the time (loss 100 %), and it received −5.18 Mb/s.
- Its only link, L43, reads 0 (−5.2 Mb/s, −527 pkt/s).
- SW-SERVICES sends +5.04 Mb/s more, and SRV-DNS receives +5.20 Mb/s more.

**Model behaviour, unchanged:**
- **GCN:** SRV-MONITOR first (p 0.467; first on 3 of 5 seeds), then SRV-DNS (0.297), with L43 4th.
- **MLP_local:** L43 0.519 against SRV-MONITOR 0.461, nearly a coin toss.
- **B3_GB:** L43 0.884 first, SRV-MONITOR 0.773 second.

**Perturbations:**

| perturbation | flagged | GCN SRV-MONITOR rank | MLP_local | B3_GB |
|---|---|---|---|---|
| probe evidence unobserved | no (probe gaps occur in the data) | 1 → **40**; SRV-DNS takes the top | 2 → 2 (p 0.46 → 0.06; L43 0.91) | 2 → **1** |
| L43 traffic as in warm-up | **unrealistic** | 1 → 2 (SRV-DNS first) | 2 → 2 (L39 first) | 2 → 7 |

**Reading:**
- **The GCN's win over B3_GB rests on the probe evidence (G1).** Without the probes, it loses the
  host completely.
- **B3_GB uses the probes the other way:** with them it prefers the access link.
- Host failure versus access-link failure is a structural ambiguity: the G1+G2 set is
  {SRV-MONITOR, L43}. The win is a choice inside a two-element set that the measurements cannot
  separate. B3_GB and MLP_local keep both in their top 2; the GCN puts L43 4th.
- The GCN's runner-up, SRV-DNS, is a measured symptom (the traffic it received), not a fault.

**Injected fault:** NODE_FAILURE on SRV-MONITOR, phase `failed`. Structural set: SRV-MONITOR, L43.

## Case D: DSW-3 miss (window `87dd35` w05, NODE_FAILURE:DSW-3)

**Measured:**
- DSW-3 has no probe features (switches are not probed). Its traffic was about 0 in warm-up and is
  0 now.
- The only symptom is a small packet-rate loss on each of its 7 links (L2, L3, L10, L15, L25, L30,
  L40): −1.75 to −2.08 pkt/s each, with no Mb/s change.

**Model behaviour, unchanged:**
- **GCN:** DSW-3 rank 44. Top three L3, L2, L40 at p 0.046, almost flat.
- **MLP_local:** DSW-3 rank 8. Top three L3, L30, L15 at about 0.09.
- **B3_GB:** DSW-3 rank 54. Its top three are unrelated links tied at 0.246, its "nothing seen"
  output.

**Perturbations:**

| perturbation | flagged | effect |
|---|---|---|
| all 7 links as in warm-up | **unrealistic** | GCN top 3 unchanged (L3/L2/L40, p 0.046 → 0.043); MLP_local flattens to L2 = L3 = L10; DSW-3 stays far down (44 / 8 / 59) |
| loss kept on L3 only | no (resembles an L3 failure) | MLP_local L3 p 0.093 → 0.119; GCN unchanged; DSW-3 stays far down (44 / 8 / 55) |

**Reading:**
- **None of the models treats "every link of one switch lost a little" as a switch fault.**
- **The GCN's core-link answer is its default ranking in these windows, not a reaction to the
  measurement.** Its top three barely move when the evidence is removed. L2 and L3 are also its
  runners-up in the L10 and L40 windows.
- The miss is a lack of observable evidence (a standby switch with no flow and no probes) plus no
  learned switch signature.

**Injected fault:** NODE_FAILURE on DSW-3, phase `failed`. Its G1+G2 structural set has 16
candidates.

## What the Digital Twin can honestly show (incident replay)

The transfer run scores **known active windows** after the fact. A Digital Twin demo built on it is
an **incident replay**:
- it replays recorded windows where a fault is known to be active;
- it is not live detection. Detection was out of scope, and no model decides whether there is an
  incident.

**Each replayed window can show three layers, labelled as such:**
1. **Measured changes**, from the export: value and Δ versus warm-up, plus "not observed" where
   nothing was measured.
2. **Model ranking:** the top three per method with scores, per-seed agreement for the GCN and MLP,
   and how the ranking moves when one piece of evidence is neutralized (realistic perturbations only).
3. **The injected fault**, shown as replay ground truth, never as model output.

**What each kind of window can honestly show:**

| situation | example in this set | what can honestly be shown | what must not be claimed |
|---|---|---|---|
| **clear hit** | L40 w05, by B3_GB and MLP_local: both first, and both lose the target when the L40 packet-rate loss is neutralized | "The models point at L40 because its packet rate fell by 6 pkt/s while it carries no flow; that evidence is the reason." Agreement across methods and the evidence test support it. | Confidence the score does not have: the GCN's "hit" on the same window has p 0.037 against 0.031 for the runner-up. Show it as a near tie, not a hit. |
| **ambiguous ranking** | L1 vs L39 (twins), SRV-MONITOR vs L43 (host vs its access link) | "The fault is in {L1, L39} / {SRV-MONITOR, L43}." Show the structural set, the measured twin-separating residual, and that methods disagree inside the set. | That the top-1 of any single model settles the set. The GCN says L39 whatever the residual does; its SRV-MONITOR "win" disappears without probes. |
| **miss** | DSW-3 node failure | "The only measured symptom is a 2 pkt/s loss on each of DSW-3's 7 links; no model ranks DSW-3; scores are nearly flat." Show it as low-evidence. | A located cause. The top-ranked links (L2/L3) are the GCN's default, not a diagnosis, and showing them as "the fault" would mislead. |

**Rule for the viewer, when it is built:**
- Show **per-method rankings with their scores and seed agreement, never a single fused answer**.
- Mark windows where the top-1 margin is small, or where methods disagree, as ambiguous.

## Limits

- The case set is small (five windows) and chosen from saved results to illustrate behaviour; it
  does not estimate how often each behaviour occurs.
- Neutralization tests one piece of evidence at a time. It does not attribute a score to all inputs
  and does not replace a gradient-based or Shapley attribution, which is out of scope here.
- Every row is for the transferred models. The within-LARGE v4 models behave differently (for
  example, which L1/L39 twin the GCN prefers depends on the fold), as documented in
  `P4_GNN_LARGE_RESULTS.md`.
