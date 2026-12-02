# Commit ID map (history rewrite of 2026-12-02)

On 2026-12-02 the commit metadata (author, committer, message trailers) of the commits below was
rewritten. **File contents are unchanged**: each new commit has exactly the same tree as the old
one, and the same author date.

Evidence files written before that date (for example the `preflight.*` and `provenance.json`
files under `data/validation/linux_migration/smartmallVX/`) record the **old** IDs. They are kept
unchanged; use this table to find the corresponding commit.

| Old ID | New ID | Subject |
|---|---|---|
| `b082690` | `15d6a20` | Validate VMware clock and deduplicate time service aliases |
| `fe6aaf7` | `e221388` | Document verified VMware historical evidence recovery |
| `dd14b50` | `fa66511` | Qualify VMware toolchain preparation and pass offline V0 |
| `73ac358` | `fff7f08` | Pass VMware functional qualification V1 and V2 |
| `e35d631` | `8148525` | Qualify VMware V4-V6 after OVS teardown and collector remediation; add V7 report |
| `674c39d` | `faa1714` | Add --resume-of for interrupted campaigns; guard retry/resume lineage |
| `578bffa` | `6739e23` | Tranche 1/5 interim evidence (44/45 valid); fix analysis crash on idle control |
| `69a7d97` | `d211dee` | Tranche 1/5 PASS: accept iperf3 3.22.1 source-isolation evidence in audit |
| `c7ef88e` | `26416ed` | Tranche 2/5 PASS: 45/45 accepted after one targeted retry |
| `0ceabfe` | `5375b2f` | Tranche 3/5 interim: 45/45 audits, one prediction disagreement held |
| `ad56b5b` | `765f76e` | Tranche 3/5 PASS: accept valid prediction disagreement (operator option A) |
| `d991dbc` | `28a5979` | Tranche 4/5 PASS: 45/45 accepted, 45/45 predictions, timing recovered |
| `33f53b3` | `16f504a` | Tranche 5/5 PASS; LARGE Phase 4C production campaign complete |
| `031f304` | `a4e85ef` | Final report: correct campaign step count; note tranche 5 main wrapper rc |
| `f6d4fa2` | `5c644f5` | Final consistency review: reconcile production status and provenance docs |
| `ac4f843` | `53720c6` | Restructure docs by topic, add the LARGE dataset, refresh README |
| `efd8664` | `a01073b` | Add progress reports folder (comptes rendus) with the 2 December report and annexes |
