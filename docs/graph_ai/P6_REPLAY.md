# P6 v1: SmartMall incident replay (contract `p6-replay-v1`)

A read-only viewer that replays the five frozen P5 windows on the LARGE physical network.

- **Config:** [`configs/p6_replay_v1.json`](../../configs/p6_replay_v1.json).
- **Bundle builder:** `scripts/build_p6_replay_bundle.py`.
- **Viewer:** `viewer/p6_replay/` (`index.html`, `app.js`, `logic.js`, `style.css`).
- **Data:** `viewer/p6_replay/data/` (`bundle.json`, `bundle.js`, `bundle_manifest.json`).
- **Tests:** `tests/test_p6_replay.py` and `tests/js/p6_logic.test.js`.
- **Screenshots:** [`p6_screens/`](p6_screens/). These are at 1280×900, except the enlarged diagram, which is at 1920×1080.

**P7 addition:** an optional sixth case, "Standby uplink, computed", is loaded from
`data/computed_bundle.js` when it exists. Its scores were computed offline from the raw telemetry (see
[`P7_INFERENCE.md`](P7_INFERENCE.md)). The five saved cases are unchanged.

**This is incident replay, not detection.** Every window is a recorded LARGE window in which a fault
is known to be active. The rankings are the saved scores of the SMALL → LARGE transfer models.
Nothing is recomputed: the viewer needs no PyTorch, no model refit and no network connection.

## Launch

Open the file directly, without a server:

```powershell
Start-Process viewer\p6_replay\index.html
```

Or serve the folder locally, then open http://127.0.0.1:8765:

```powershell
conda run -n cenv python -m http.server 8765 --bind 127.0.0.1 --directory viewer/p6_replay
```

Rebuild the bundle (needs numpy and the regenerated LARGE export; the output is byte-identical):

```powershell
conda run -n cenv python scripts/build_p6_replay_bundle.py
```

**Deep links:** the state lives in the URL hash, for example
`index.html#case=case-3&method=MLP_local&sel=L39&pert=case-3-p2&reveal=1&iface=1`. `iface=1` opens the
interface details and `zoom=1` the enlarged diagram. Every screenshot is a deep link captured with
headless Chrome from `file://`.

## Presentation layout

- **One screen at 1280×900:**
  - The network diagram and measured telemetry sit on the left. The model rankings and the ground-truth
    panel sit on the right, and the page itself does not scroll.
  - Only the model panel scrolls inside itself, for the watched-candidate table.
  - Checked in the browser pane for all 36 combinations of case, method and saved perturbation, with
    the ground truth revealed. In each one the diagram, the all-methods table, the recorded top 3 and
    the Reveal/Hide button are fully visible.
- **Short telemetry summary by default:**
  - the selected element's measured states and its link- or device-level features;
  - the two interface-end tables of a link sit behind **View interface details**. The closed summary
    says how many hypothetical values changed inside it.
- **Enlarge diagram:** shows the diagram full-screen with larger labels, badges and switch boxes for a
  projector. **Esc** closes it, and clicking elements still selects them.
- **Opens on the standby-uplink window with B3_GB selected:**
  - B3_GB led the frozen SMALL → LARGE benchmark over 540 active windows: Top-1 0.557 and MRR 0.643,
    against 0.509 and 0.626 for MLP_local and 0.431 and 0.566 for the GCN. MLP_local leads Top-3
    (0.701).
  - The builder reads these values from v5 `metrics.csv`, refuses a default method that does not lead
    on both Top-1 and MRR, and shows the summary under the method tabs.
  - GCN and Local MLP are one click away.

## What the bundle contains, and from where

| part | source | check before writing |
|---|---|---|
| network diagram | `topologies/large.json`, with a deterministic layered layout | each export candidate is a topology node or link; each link's interface ends equal its topology endpoints |
| measured telemetry (every element, 5 windows) | LARGE recorded export, inputs only: value, Δ vs warm-up, observed flag | equals P5 `measured.csv` on every watched element |
| hypothetical input of each perturbation | rebuilt with the P5 operations (`src/smartmall/explain.py`) | changes exactly as many elements as P5 `realism.csv` records |
| recorded rankings (all 78 candidates) | frozen v5 `per_sample_scores.csv` (seed-mean model score, pessimistic ties) | top 3, watched ranks, scores and per-seed ranks equal P5; per-seed target ranks equal the v5 rank column |
| hypothetical rankings | P5 `scores.csv` | only what P5 saved: the top 3 (scores to 3 decimals) and the watched candidates (exact) |
| realism flag and explanation | P5 `realism.csv`, plus neutral text from the config | |
| ground truth | P5 `injected_fault.csv` and the P5 case contract | kept in its own `ground_truth` section |

All inputs are hash-checked: the P5 run manifest (pinned), its output files, the P5 contract, the
transfer run manifest pinned by P5, the v5 scores and the export manifest.

## The three layers

Each layer has its own panel and colour.

1. **Measured telemetry** (blue): the selected element's recorded values and Δ vs warm-up, with
   "not observed" where nothing was measured.
   - **Diagram marks:** links that read 0 after being active in warm-up, links that lost or gained
     ≥ 0.5 Mb/s, hosts with fewer probe answers, and devices whose byte total moved ≥ 0.5 Mb/s.
   - **No pkt/s threshold:** in every window 30 to 40 links rise by a few pkt/s after warm-up, so a
     pkt/s threshold would mark noise.
2. **Model rankings** (amber):
   - each method's top 3 with its **model score**, labelled as a score, not a fault probability;
   - pessimistic ranks, with tie sizes;
   - seed agreement (rank 1 on k of 5 seeds) for the GCN and MLP_local only. B3_GB is a single fit and
     shows none.
   - If the top-3 cutoff falls inside a recorded tie, the panel says how many more candidates share
     that score. For example, on the L40 window B3_GB gives 0.345 to eight links.
3. **Injected fault** (red): hidden until **Reveal ground truth**. When revealed, it shows the
   family, target, phase, G1+G2 structural set and why P5 picked the window, and it marks the target
   and its set on the diagram. **Switching cases hides it again.**

**Hypothetical inputs** (purple) are visually separate from recorded telemetry:
- Choosing a saved perturbation adds hatched "hypothetical value / hyp. Δ" columns next to the
  recorded ones and a purple halo on every element it changes.
- The ranking panel then compares the recorded window with the hypothetical run.
- A realism banner shows the flag ("Flagged unrealistic input" or "Realistic input"), a neutral
  explanation, the operation, and the two automatic checks: mask pattern seen in the data, and
  values inside the observed range.

**Comparisons that were not saved show "not saved", never 0:**
- for the hypothetical runs, the ranks of candidates outside the top 3 and the watched set;
- the exact scores of unwatched top-3 entries, which are shown to 3 decimals and labelled;
- how far a tie at the hypothetical cutoff extends ("Place 3 may be part of a tie").

## Neutral until revealed

Before the reveal, nothing names the fault:
- **Case titles and descriptions** describe only measurements: "Standby uplink", "Second standby
  uplink", "Primary path traffic shift", "Server unreachable", "Faint loss on seven links".
- **Perturbations** are labelled by what they change, for example "L40 packet rate set to its
  warm-up level".
- **What the builder rejects:** any neutral text that matches the forbidden-word pattern in the
  config (fail…, fault…, target…, inject…, miss, hit, cause…, down, …) or contains the target ID.
- **What the bundle never holds outside `ground_truth`:** P5 case and perturbation IDs, and fault
  family names.

**The default case is the L40 window**, with L40 selected. The selection is the first element with a
measured state, so it comes from the measurements, not the label.

## Reveal cannot change scores

**By construction:**
- `logic.js` never reads `ground_truth`.
- `renderModel()` receives only the case, perturbation, method and selection, never the reveal state.

**Tested:**
- **Node:** the ranking view is identical with the ground truth removed from the bundle.
- **Headless Chrome:** for every case, with and without a perturbation and for two methods, the
  rendered ranking panel and the diagram's rank badges are byte-identical before and after the
  reveal.
- **Interactive check** in the browser pane: reveal, switch case (the truth hides again), select a
  perturbation, reveal and hide. The model panel is unchanged at every step.

## Tests

| test | checks |
|---|---|
| `Bundle` | manifest hashes; `bundle.js` equals `bundle.json`; every candidate, watched element, top-3 entry and ground-truth element resolves to the topology; ranks and tie sizes recomputed from the displayed scores; unsaved comparisons are `null`; neutral texts; realism flags equal P5; the viewer files contain no external URL, `fetch`, socket or torch, and the builder never fits a model |
| `AgainstSources` | recorded top 3, ranks, scores and per-seed ranks equal P5 `scores.csv`; hypothetical top 3 and watched values equal P5; per-seed target ranks equal the v5 window metrics; the default method leads v5 Top-1 and MRR (values equal `metrics.csv`) |
| `Logic` (node) | default method is the Top-1/MRR leader; `not saved` formatting; topology resolution; null comparisons; the B3 cutoff tie on L40; seed agreement only where saved; default case; ranking view independent of the ground truth |
| `Rendering` (Chrome) | opens on B3_GB with GCN and MLP tabs; interface details closed by default and opened by `iface=1`; `zoom=1` enlarges; runs from `file://`; reveal leaves the ranking panel and badges unchanged; hypothetical columns and realism banners render; "not saved" appears where expected |

## Limits

- **Five windows only**, all from the transfer models. The within-LARGE v4 models are not replayed.
- **Hypothetical rankings are partial** because P5 saved only the top 3 and the watched candidates.
  A full hypothetical ranking would need the models re-run, which this viewer deliberately does not do.
- **Scores are model scores:** the GCN and MLP_local use a seed-mean softmax over 78 candidates;
  B3_GB uses a per-candidate GB probability. They are not calibrated probabilities that a fault
  exists.
- **The layout** is a deterministic schematic, not physical positions.
