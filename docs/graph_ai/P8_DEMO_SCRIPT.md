# P8 demo script (about 6 minutes)

**Setup:** open `viewer/p6_replay/index.html` from a clone (double-click, or
`Start-Process viewer\p6_replay\index.html`). Use a 1280×900 window or larger. No server, Python or
network is needed. Every step below names its deep link, so you can open the link if a click goes wrong.

**Say once, at the start:** "Every window in this replay is a recorded window in which we *know* a fault
was injected. The models do not detect the fault here; they rank where it is. The fault stays hidden until
I press *Reveal ground truth*, and revealing it changes no score."

## 1. The headline numbers (45 s, before opening the viewer)

Show §3 of `docs/graph_ai/P8_FINAL_REPORT.md`:
- **Seen targets:** GCN 0.846 Top-1 on LARGE.
- **Unseen physical targets:** about 0.43 to 0.51 for every model, with a fold sd near 0.12 to 0.17.
- **SMALL → LARGE transfer:** B3_GB 0.557 Top-1, MLP_local 0.509, GCN 0.431.

**Say:** "Localization works when the target was seen in training, and degrades sharply when it was not.
That is the honest headline."

## 2. L40: from raw telemetry to the screen (90 s)

1. Open case **6 "Standby uplink, computed"** (`#case=computed-1`).
2. **Point at the teal banner:** "These scores were computed now from two raw files, probe results and
   port counters, by the recreated B3_GB. A separate check shows the features equal the recorded export
   and the scores match the frozen benchmark to 5e-7."
3. **Diagram:** L40 is drawn as a dotted blue line ("reads 0, active in warm-up"). Badge 1 sits on L40.
4. **Ranking panel:** L40 first at 0.459, then L8 and L11 at 0.345. **Point at the tie line:** "6 more
   candidates share this score, so places 2 to 9 are a tie."
5. **Reveal ground truth:** LINK_FAILURE on L40, computed rank 1. The ranking panel does not change.
6. **Optional:** **Enlarge diagram** for the projector; press Esc to close it.

## 3. L1 / L39: ambiguous evidence, models disagree (2 min)

1. Open case **3 "Primary path traffic shift"**. Switching cases hides the ground truth again.
2. **Diagram:** one link reads 0 and a second link in series lost the same 5 Mb/s flow but keeps about
   12 pkt/s; two alternate links each gained about 5 Mb/s.
3. **All-methods table:** B3_GB and Local MLP put L1 first; the GCN puts L39 first.
   - **Say:** "The evidence fits both links. Which one wins is a tie-break, and the models break it
     differently."
4. **Seed agreement:** click the **GCN** tab. "5/5 seeds at rank 1" for L39 shows the GCN is
   consistent, not noisy.
5. **Input → "Hypothetical: L1 and L39 measurements exchanged":**
   - the purple hatched columns are hypothetical input, not measurements;
   - **realism banner:** "Realistic input";
   - the local models flip to L39, and the GCN stays on L39.
   - **Say:** "The local models read the leftover rate; the GCN applies a structural prior it learned on
     SMALL."
6. **Reveal ground truth:** LINK_FAILURE on L1.

## 4. DSW-3: a miss shared by every model (90 s)

1. Open case **5 "Faint loss on seven links"** (`#case=case-5`).
2. **Diagram:** seven dotted links around DSW-3, each losing about 2 pkt/s. No probe answered fewer pings
   and no device moved 0.5 Mb/s.
3. **Rankings:**
   - GCN: L3, L2, L40;
   - Local MLP: L3, L30, L15;
   - B3: 14 tied host links.
   - None of them names a switch.
4. **Reveal ground truth:** NODE_FAILURE on DSW-3, a switch.
   - **Say:** "All three transferred models miss it on every one of the 30 DSW-3 windows. The switch
     carries no data flow and no probe targets a switch, so G1+G2 barely sees it. This is a limit of what
     we measure, not of one model."
5. **Optional:** choose the perturbation that sets the loss on all seven links to the warm-up level. It is
   flagged unrealistic, and the rankings barely move, which confirms there was almost no usable evidence.

## 5. Close (20 s)

**Say:** "Every figure shown is in the report's headline table with its source file. The viewer opens from
a fresh clone. P7 regenerates byte for byte from the raw L40 telemetry, the committed processed datasets
and the pinned environment in `envs/p7-inference.txt`."
