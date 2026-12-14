# Live-session evidence

These are records of the digital twin running against the live VM collector. Analysis and conclusions are in [`docs/LIVE_EVALUATION.md`](../../../docs/LIVE_EVALUATION.md). Times are UTC, the VM clock.

| Folder | Session |
|---|---|
| `2026-12-13_operator_cycles/` | Two SW-SEC cycles driven from the control room: the session state and timeline at the end of each cycle (`cycle1_session.json`, `cycle2_session.json`; the second is also a test fixture) |
| `2026-12-13_presentation/` | Chapter 5 of the guided presentation (`chapter5/`), then the session left running until its clean stop. `README.md` (in French) lists the operator actions and every window's top cause. The server state is in `api/`, the VM state in `vm/`, and the offline re-diagnosis of 296 windows in `analysis/` |
| `2026-12-13_reference_no_fault/` | 2 h 10 min without injection (489 windows): reproduction of the camera stop. Contains the server state, the independent checks every 5 min (`controles.jsonl`), the VM state and `analysis/` |
| `2026-12-14_sw_sec_cycles/` | The corrected collector: 45 min without injection, three SW-SEC cycles, suspend and resume. Contains the scripted operator log (`deroulement.jsonl`), the cycle delays (`delais.json`), the checks, the server state, the VM state after the stop and `analysis/` |

**Files.**

- `analysis/fenetres.jsonl.gz` is the gzip-compressed output of `scripts/analyse_live_session.py`. It has one line per window: score, alert, Top-3, flow states, unavailable measurements and variable contributions.
- `analysis/resume.json` gives the archive it was computed from, with that archive's SHA-256, the model and the versions used.

**Raw archives.** The raw VM archives (`vm/*.tgz`, `chapter5/vm_journal_mesures.tgz`) are not committed. They are published as assets of release v1.0.0, and each `SHA256SUMS` lists their hashes. Download and verification are explained in [`docs/REPRODUCIBILITY.md`](../../../docs/REPRODUCIBILITY.md) §5. The local server logs listed in `2026-12-13_presentation/SHA256SUMS` are not published.
