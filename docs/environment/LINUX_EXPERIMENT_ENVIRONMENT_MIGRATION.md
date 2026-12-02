# Linux experiment environment: migration plan

**Status: plan prepared and reviewed, nothing executed on a server.**

> **Platform update (2026-11-30):** the selected platform is **Arch Linux Minimal in a local VM**.
> Arch-specific installation, version differences, blockers and equivalence criteria are in
> [`ARCH_LINUX_EXPERIMENT_ENVIRONMENT.md`](ARCH_LINUX_EXPERIMENT_ENVIRONMENT.md). The validation
> sequence below applies unchanged.
- No data migrated, no server provisioned, no system setting changed, no campaign run.
- Decision context: `docs/large/LARGE_PHASE4C_TRANCHE1_VALIDATION.md` §9. LARGE data generation stopped on
  WSL2 because of residual Hyper-V time-sync steps, which corrupt minimum RTTs, and host CPU
  contention, which causes window overruns.
- **Goal:** generate the 225-run LARGE dataset on a dedicated Ubuntu machine, with **unchanged
  code, configs, seeds, audit thresholds and methodology**.

## 1. Portability audit (2026-11-30)

| Area | Finding | Action |
|---|---|---|
| Python code (`src/`, `scripts/`) | Standard library only. No Windows API calls. Machine-specific paths are forbidden by `tests/test_repository.py` | none |
| External commands | `ip` (JSON `-j`), `tc`, `ping` (iputils), `iperf3`, `ovs-vsctl/appctl/ofctl`, `mn`, `nsenter`, `bash` (`$EPOCHREALTIME`, bash ≥ 5), `pgrep` | all are stock Ubuntu 22.04 packages |
| Mininet / OVS behaviour | OVSBridge standalone with RSTP set in the bridge-creating transaction (OVS 2.17) | keep OVS 2.17 (Ubuntu 22.04). OVS 3.x (24.04) is **not** validated |
| Evidence paths | `src/smartmall/paths.py`: repository first, then `$SMARTMALL_ARCHIVE` or `../smartmall-data-archive` | set `SMARTMALL_ARCHIVE` on the server if the archive is elsewhere |
| Line endings | `.gitattributes`: `* text=auto eol=lf`. No `.sh`/`.py` stored with CRLF. CRLF exists only in test fixtures and evidence (`-text`, byte-exact by design; parsers tolerate it) | none |
| WSL-specific code | **Only** `scripts/check_clock.py` (Windows QPC reference) | **done:** `--reference ntp` added (§4) |
| WSL wording | docstrings saying "Ubuntu/WSL2" (runner, Mininet script, Phase 2 driver, legacy scripts) | cosmetic. The runner's root check is `os.geteuid()`, valid on any Linux |
| Clock audit (`clock_integrity`) | needs `CLOCK_MONOTONIC_RAW` and `adjtimex` (read-only) | available on every Linux kernel |
| Tests | 5 skip without Mininet (Windows). On the server **all** must run | acceptance V0 |

**Reference toolchain** of all accepted evidence (`data/validation/large_phase4c/reference_toolchain_wsl2.txt`):
- Ubuntu 22.04.5;
- Python 3.10.12, bash 5.1.16;
- Mininet 2.3.0-1ubuntu1, Open vSwitch 2.17.12, iperf3 3.9, iproute2 5.15.0, iputils 20211215;
- kernel modules `openvswitch`, `sch_netem`, `sch_htb` (module) and `veth` (built-in).

## 2. Infrastructure requirements

| Requirement | Minimum | Recommended | Why |
|---|---|---|---|
| OS | Ubuntu Server 22.04 LTS | same, minimal install, no desktop | exact reference toolchain from apt |
| Machine | native host, or a KVM VM with **dedicated** vCPUs (no burstable or shared-core instances) | native, or a dedicated-CPU cloud instance | steal time and contention caused the WSL2 overruns |
| CPU | 4 cores | 6–8 | 35 nodes, 86 interfaces, batched collector with 8 workers |
| RAM | 4 GB available | 8 GB | Mininet LARGE plus iperf3 |
| Disk | 10 GB free | 20 GB | ~35 MB per tranche raw, plus OS and packages |
| Privileges | root or passwordless `sudo` | dedicated account | Mininet, OVS and tc need root |
| Kernel features | network namespaces, veth, `openvswitch`, `sch_netem`, `sch_htb` modules | stock Ubuntu kernel | emulation primitives |
| Time | **exactly one** time discipline (chrony **or** systemd-timesyncd), stable clocksource (`tsc` or `kvm-clock`) | chrony with nearby or provider NTP | the WSL2 failure was two competing disciplines |
| Network | outbound NTP (UDP 123) for the clock gate; SSH for transfer | — | gate reference; evidence transfer |
| Nested virtualisation | **not needed** | — | Mininet uses namespaces, not VMs |
| Exclusivity | nothing else running during campaigns | — | timing validity |

## 3. Reproducible setup (on the candidate server, as an admin user)

```bash
# 3.1 packages (Ubuntu 22.04: these resolve to the reference versions)
sudo apt-get update
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y \
    mininet openvswitch-switch iperf3 iproute2 iputils-ping python3 git rsync util-linux kmod
dpkg-query -W mininet openvswitch-switch iperf3 iproute2 iputils-ping python3
#   expected: mininet 2.3.0-1ubuntu1, openvswitch-switch 2.17.x, iperf3 3.9-*, iproute2 5.15.0-*
sudo systemctl enable --now openvswitch-switch
#   iperf3 may ask to install a system daemon: answer NO (runs are started per experiment)

# 3.2 exactly one time discipline (pick ONE; example: chrony)
systemctl is-active systemd-timesyncd chrony ntp 2>/dev/null   # inspect first
#   if both timesyncd and chrony are active, disable one (record what was done in the setup log)

# 3.3 repository (see §5 for how the unpushed commits get there)
git clone <repo-url-or-bundle> smartmall-network-digital-twin && cd smartmall-network-digital-twin
git log --oneline -1            # must equal the commit validated on the laptop

# 3.4 optional: archive for regression checks (see §5)
export SMARTMALL_ARCHIVE=/srv/smartmall-data-archive
```

Record the full setup transcript under `data/validation/linux_migration/<host>/setup.log`.
No Python packages are needed beyond the standard library.

## 4. Clock validation on Linux (portable gate, thresholds unchanged)

`scripts/check_clock.py --reference ntp`:
- **Reference:** an SNTP consensus of ≥ 2 servers (default time.google.com, time.cloudflare.com,
  pool.ntp.org), timestamped on `CLOCK_MONOTONIC_RAW`, lowest-delay sample per server, median
  across servers.
- **Same thresholds as on WSL2:**
  - raw and monotonic rate ±0.1 % over the gate;
  - no realtime step > 5 ms (bracketed reads);
  - every 4-s window ±0.2 %;
  - loopback traffic ±0.5 %.
- **More conservative than before:** a rate passes only if |rate| + reference uncertainty
  ≤ 0.1 %, and a reference with uncertainty > 0.05 % is refused.
- **Two-level logic, as in the per-run audit:** NTP is too coarse for a 4-s window, so windows
  and traffic are timed on `CLOCK_MONOTONIC_RAW`, and RAW must first pass against NTP.
- **Validated on the laptop on 2026-11-30** (`gate_ntp_reference_check.json`): raw −11 ppm and
  kernel +109 ppm against NTP, which agrees with the QPC gates (0 ppm and +84…+118 ppm). Reference
  uncertainty 218 ppm with about 67 ms round trips to public servers. **PASS.**
- **Tests:** `tests/test_clock_gate.py` (NTP arithmetic, median consensus, verdict,
  thresholds pinned).

## 5. Migration of the repository and evidence

**Repository (code, configs, topologies, committed validation data)**
- 7 local commits are **not pushed** (`7ce32c2` … `8d00fcd`), plus this plan's commit. Two
  options, both needing your decision:
  - **(a) push to GitHub** (needs approval), then `git clone` on the server;
  - **(b) no push:** `git bundle create smartmall.bundle --all` on the laptop, copy it over SSH,
    then `git clone smartmall.bundle` on the server. The bundle's SHA-256 is recorded on both
    sides.
- The server needs only the repository to run campaigns. **Raw evidence is not needed** to
  generate new data.

**Git-ignored evidence on the laptop (to preserve before anything else):**

| Where | Content | Size | Archived? |
|---|---|---:|---|
| `data/raw/`, `data/campaigns/`, `data/audits/` | LARGE 4B precheck; Phase 4C attempt 1 (excluded); attempt 2 (excluded) | 62 + 1.4 + 1.3 MB | **no**: archive first, `scripts/archive_evidence.py` dry run then `--execute` |
| `../smartmall-data-archive/` | SMALL, Phase 3 LARGE (receipt `receipt_20261129T003553Z.json`) | 65 MB | yes |

- **Step 0, on the laptop, before migrating:** archive the three in-repository campaigns. This
  copies, verifies each SHA-256, never overwrites or deletes, and writes a receipt.
- **Optional copy to the server**, only if the regression checks run there: transfer the archive
  as a tarball plus `sha256sum` manifest, and verify on arrival (`sha256sum -c`). Otherwise run
  SMALL/LARGE regressions on the laptop, where they already pass.
- **Excluded campaigns** stay excluded everywhere: `configs/excluded_campaigns.json` (attempts 1
  and 2) travels with the repository, and the dataset builder refuses them.

**New evidence produced on the server** goes to the same repository-relative paths
(`data/raw/large_v1/`, `data/campaigns/`, `data/audits/`, `data/validation/linux_migration/`).
1. Produce a SHA-256 manifest on the server.
2. Bring it back with `rsync -a --ignore-existing`; never `--delete`.
3. Verify the manifest on the laptop.
4. Run `archive_evidence.py --execute`.

The server keeps its copy until the archive receipt verifies.

## 6. Validation sequence on the new host (go/no-go, in order)

Every step writes its evidence under `data/validation/linux_migration/<host>/`. **Stop at the
first failure; never relax a threshold.**

| Step | Command | Pass criterion |
|---|---|---|
| V0 tests | `python3 -m unittest discover -s tests` | all pass, **0 skipped** (Mininet present) |
| V1 environment, read-only | `python3 scripts/check_environment.py --out .../env_readonly.json` | READY: Ubuntu 22.04, not WSL, toolchain = reference line, single time discipline, steal < 2 %, ≥ 4 CPUs, ≥ 4 GB, ≥ 10 GB |
| V2 environment, functional | `sudo python3 scripts/check_environment.py --functional --out .../env_functional.json` (`--print-only` to review first) | netns + veth OK; netem adds 18–23 ms; htb caps 20 Mb/s offered at 8.5–10.5 Mb/s; OVS RSTP bridge reports; **cleanup complete** |
| V3 clock gate | `python3 scripts/check_clock.py --reference ntp --duration 300 --out .../gate_1.json`, twice in a row | **2 consecutive PASS**, machine otherwise idle |
| V4 RSTP / topology smoke | `sudo python3 scripts/validate_large_forwarding.py --steps all --out .../p2_smoke` | start-up tree = declared (root DSW-1, 9 blocked links), inventory 35/43/86, connectivity, events reconverge, telemetry without overrun, cleanup clean (same criteria as `docs/large/LARGE_PHASE2_EMULATION_VALIDATION.md`) |
| V5 canaries | the two canary commands of `docs/large/LARGE_PHASE4C_TRANCHE1_VALIDATION.md` §7 (NONE F1; LINK_DELAY L1 +20 ms F3) with `--raw-root data/validation/linux_migration/<host>/canary` | both audits PASS **including `clock_integrity`**; delay +40 ± 1 ms; receiver ≈ 5 Mb/s; 0 leftovers |
| V6 16-run precheck | `sudo /usr/bin/python3 scripts/run_small_scenario_campaign.py configs/large_phase4_precheck.json` | **16/16 PASS** (incl. `clock_integrity`); `analyze_large_pilot.py --compare-design data/validation/large_phase4/precheck_design_check.json` → **16/16 agree**; 0 overruns; collection time ≤ WSL2 precheck (median 0.29 s); storm guard never tripped; 0 leftovers |
| V7 report | write `docs/environment/LINUX_ENVIRONMENT_VALIDATION.md`: V0–V6 results, environment fingerprint, comparison with the WSL2 precheck magnitudes | reviewed and approved by you |

**Comparability:** base RTT and collection speed depend on the host. So **all 225 dataset runs
come from this one host**, recorded in every incident (`tool_versions`, `clock.environment`,
`source_sha256`). The WSL2-era LARGE runs (pilot, precheck, attempts) stay outside the dataset as
cross-environment references.

## 7. Launching the 225-run campaign (only after V0–V7 are approved)

For each tranche K = 1…5, sequentially:

```bash
# pre-flight (machine idle; nothing else running)
python3 scripts/check_environment.py --out data/validation/linux_migration/<host>/preflight_K.json
python3 scripts/check_clock.py --reference ntp --duration 300 \
        --out data/validation/linux_migration/<host>/gate_tranche_K.json        # must exit 0
sudo /usr/bin/python3 scripts/run_small_scenario_campaign.py configs/large_phase4_dataset.json --tranche K/5 --dry-run
# run (inside tmux/screen so an SSH disconnect cannot interrupt it)
sudo /usr/bin/python3 scripts/run_small_scenario_campaign.py configs/large_phase4_dataset.json --tranche K/5
```

After each tranche:
1. Independent re-audit of every run. Then the prediction comparison:
   `analyze_large_pilot.py data/campaigns/<campaign> --compare-design data/validation/large_phase4/design_check.json --out ...`.
2. Check the G1/G2/G3 channels, RSTP stability, timing and cleanup.
3. **Bounded retries** of rejected keys, after review:
   `run_small_scenario_campaign.py configs/large_phase4_dataset.json --retry-of <tranche campaign> [<earlier retries>] --max-attempts 3 --dry-run`,
   then the same command without `--dry-run`.
4. Transfer back and archive (§5). Continue with K+1 only after review.

**Dataset build** (after 5 tranches):

```bash
python3 scripts/build_small_dataset.py --topology topologies/large.json \
    --v2-campaigns <5 tranche campaigns> <their retry campaigns> --out data/processed/large_dataset_v1
```

The builder accepts the first PASS attempt per (condition_id, repetition), excludes failed
attempts and duplicate valid ones, and refuses excluded campaigns. Quality checks must pass, and
all 45 × 5 keys must be present.

**Expected durations:** about 82 min per tranche (estimate calibrated on WSL2; the server should
be faster), plus retries. In total about 7–8 h of machine time, plus 1–2 h for setup and
validation.

## 8. Preservation rules (unchanged)

- Never delete, overwrite or relocate raw evidence, audits, manifests or SHA-256 manifests.
  Transfers use `--ignore-existing` and verification; the archive tool never overwrites.
- Attempts 1 and 2 stay excluded (`configs/excluded_campaigns.json`) with their SHA-256
  manifests and analyses.
- Thresholds: the auditor (incl. `clock_integrity`: 5 ms, 0.2 %) and the gate (0.1 %, 0.2 %,
  0.5 %, 5 ms) are pinned by tests.
- Nothing is pushed without approval.

## 9. Open items before the campaign

1. **Resume of an interrupted tranche: DONE.** `--resume-of` runs the never-attempted keys of an
   interrupted chain with the same plan and seeds, and adopts completed-but-unrecorded experiments
   instead of re-running them. It is tested together with `--retry-of` (`tests/test_resume.py`).
   Procedure: `OPERATIONS.md` §2.10 and `LINUX_ENVIRONMENT_VALIDATION.md` §8.
2. **Delivery of the unpushed commits** (§5, push or bundle): your decision.
3. **Archive the three in-repository campaigns** (step 0): needs your go-ahead to execute.
4. **Choice of host:** a native machine, or a dedicated-CPU cloud VM. `check_environment.py`
   decides suitability objectively.
5. The first `--functional` environment check will run on the candidate server. It was reviewed
   in `--print-only` form only, and has not been executed on WSL2 by instruction.
