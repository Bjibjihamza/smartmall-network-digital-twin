# Arch Linux (minimal, local VM): experiment environment adaptation

**Status: instructions and risk review only. Nothing installed or changed.**
- Adapts `docs/environment/LINUX_EXPERIMENT_ENVIRONMENT_MIGRATION.md`, which assumed Ubuntu 22.04, to the
  selected platform: **Arch Linux Minimal inside a local VM**.
- Audit thresholds, gate thresholds and the V0–V7 validation sequence are **unchanged**.
- Package facts: the official Arch package database (archlinux.org JSON API), 2026-11-30. The
  AUR refused automated access, so no claim is made about any AUR package.

## 1. Toolchain: Arch versus the validated reference

| Component | Validated reference (Ubuntu 22.04, all accepted evidence) | Arch official repos, 2026-11-30 | Difference | Plan |
|---|---|---|---|---|
| Python | 3.10.12 | **3.14.10** (core) | +4 minor versions; `distutils` removed in 3.12 | **run experiments on CPython 3.10.12** in a dedicated environment (§3); system Python untouched |
| Mininet | 2.3.0 (apt) | **not in official repos**; AUR unverified | — | **upstream tag 2.3.0** from source, into the 3.10 environment |
| Open vSwitch | 2.17.12 | **4.0.0** (extra) | major version jump | validate 4.0.0 (parsers, smoke, precheck). Fall back to building 2.17.12 only on a discrepancy (§5, B3) |
| iperf3 | 3.9 | **3.22.1** (extra) | 13 minor versions (JSON, UDP pacing, multi-threading since 3.16) | **build 3.9 from the upstream tag** to /usr/local (§3); don't install Arch's iperf3 |
| iproute2 (`ip`, `tc`) | 5.15.0 | **7.3.0** (core) | text and JSON output may differ | keep (tied to the kernel); **parser checks** in V2 decide |
| iputils (`ping`) | 20211215 | **20250605** (core) | output wording may differ | keep; **parser checks** (incl. route-unreachable) decide |
| Kernel | 6.6 (WSL2) | `linux` **7.3.6**, `linux-lts` **6.18.65** | netem, htb, openvswitch datapath | use **linux-lts**; modules checked by `modinfo` |
| bash | 5.1.16 | 5.3.20 | `$EPOCHREALTIME` present since 5.0 | keep |
| util-linux (`nsenter`) | 2.37.2 | 2.42.4 | — | keep |
| net-tools (`ifconfig`, `route`) | installed as a Mininet dependency | 2.10 (core), **not in a minimal install** | Mininet 2.3.0 calls `ifconfig` (27×) and `route` | **install** |
| psmisc (`killall`) | installed | not in a minimal install | Mininet calls `killall` | **install** |

**Principle:** where a component is cheap to pin and directly shapes measurements, it is pinned
to the reference version: Python, Mininet and iperf3, which generates and measures the
background flow. Components tied to the kernel or base system (iproute2, iputils, kernel, OVS
first) are **not assumed equivalent**. They are proved by the project's own parsers on live output
(V2), the RSTP smoke test (V4), the canaries (V5) and the precheck (V6), against the reference
magnitudes in §6.

## 2. Kernel and networking features (Arch `linux-lts`)

- Required:
  - network namespaces and `veth` (built in);
  - modules `openvswitch`, `sch_netem` and `sch_htb` (stock Arch kernels build them as modules).
- Load them at boot with `/etc/modules-load.d/smartmall.conf`.
- `check_environment.py` verifies each with `modinfo` (read-only), and `--functional` exercises
  them live.
- **RSTP:** the code configures RSTP inside the bridge-creating `ovs-vsctl` transaction and reads
  `ovs-appctl rstp/show`.
  - OVS 4.0's RSTP behaviour and output format are **unverified**.
  - V2 runs `l2safety.parse_rstp_show` on live output.
  - V4 must reproduce the declared tree (root DSW-1; L2, L5, L10, L15, L20, L25, L30, L35 and L40
    blocked) and the measured reconvergence behaviour of Phase 2.
  - V6 must reproduce the reroute magnitudes.
- **OVS services on Arch:** `ovsdb-server.service` and `ovs-vswitchd.service`. Ubuntu uses
  `openvswitch-switch`; the checker accepts either.

## 3. Minimal, reproducible installation (no desktop)

### 3.1 The VM (on the hypervisor side; your decision)

- **CPU:** 6 vCPUs, never more than physical cores minus 2 (8 logical CPUs on the laptop, so at
  most 6). Don't overcommit.
- **Memory and disk:** 8 GB RAM; 30 GB disk; NAT networking with outbound UDP 123 (NTP).
- **Exactly one guest time discipline.** Recommended: chrony in the guest **and** the
  hypervisor's guest time synchronisation **off**. Either:
  - VirtualBox: no Guest Additions, or the host-time feature disabled;
  - VMware: `tools.syncTime = "FALSE"`;
  - Hyper-V: the "Time synchronization" integration service unchecked.

  This is the exact failure mode found on WSL2.
- No shared folders for evidence: the repository and evidence live on the VM's own disk.

### 3.2 Base system (archinstall "minimal" profile, or a manual install)

```bash
# base install: base linux-lts linux-lts-headers openssh sudo chrony (no xorg/wayland/desktop)
# 1. reproducibility: pin the repositories to one Arch Linux Archive snapshot for the whole study
echo 'Server = https://archive.archlinux.org/repos/2026/11/30/$repo/os/$arch' | sudo tee /etc/pacman.d/mirrorlist
sudo pacman -Syyuu --noconfirm
# 2. tools (no Arch iperf3: version-pinned build below)
sudo pacman -S --needed --noconfirm base-devel git openvswitch iproute2 iputils net-tools psmisc \
     util-linux kmod ethtool chrony tmux rsync uv
pacman -Q > ~/packages_$(date +%F).txt            # record the exact package set
# 3. kernel modules at boot, OVS services
printf 'openvswitch\nsch_netem\nsch_htb\n' | sudo tee /etc/modules-load.d/smartmall.conf
sudo modprobe -a openvswitch sch_netem sch_htb
sudo systemctl enable --now ovsdb-server ovs-vswitchd
# 4. exactly one time discipline (chrony); timesyncd off
sudo systemctl disable --now systemd-timesyncd ; sudo systemctl enable --now chronyd
chronyc tracking                                   # 'Leap status: Normal', small offset
```

### 3.3 Pinned components

```bash
# iperf3 3.9 (reference), installed to /usr/local (on sudo's secure_path, ahead of nothing else)
git clone --depth 1 --branch 3.9 https://github.com/esnet/iperf.git ~/src/iperf-3.9
cd ~/src/iperf-3.9 && ./configure --prefix=/usr/local && make -j"$(nproc)" && sudo make install && sudo ldconfig
iperf3 --version                                   # must print: iperf 3.9

# CPython 3.10.12 (reference) in a dedicated environment; Arch's /usr/bin/python3 stays 3.14
sudo uv python install 3.10.12 --install-dir /opt/uv-python
sudo uv venv --python /opt/uv-python/cpython-3.10.12-*/bin/python3.10 /opt/smartmall-py310
/opt/smartmall-py310/bin/python --version          # Python 3.10.12

# Mininet 2.3.0 (reference) from the upstream tag, into that environment
git clone --depth 1 --branch 2.3.0 https://github.com/mininet/mininet.git ~/src/mininet-2.3.0
cd ~/src/mininet-2.3.0 && make mnexec && sudo install -m 755 mnexec /usr/local/bin/mnexec
sudo /opt/smartmall-py310/bin/python -m pip install --no-deps .
sudo ln -sf /opt/smartmall-py310/bin/mn /usr/local/bin/mn      # the campaign runner calls `mn -c`
sudo /opt/smartmall-py310/bin/python -c "import mininet.net; print(mininet.net.VERSION)"   # 2.3.0
```

### 3.4 Repository and interpreter convention

- Clone the repository, or a git bundle (§5 of the migration plan).
- **Every experiment command uses `sudo /opt/smartmall-py310/bin/python`** where the Ubuntu
  plan says `sudo /usr/bin/python3`. The campaign runner starts its children with
  `sys.executable`, so the whole run stays on 3.10.12.
- Tests: `/opt/smartmall-py310/bin/python -m unittest discover -s tests` (Mininet present, so 0
  skipped).

## 4. Clock and CPU-contention checks (before any project data is migrated)

Run only the code, never any data: `check_environment.py` and `check_clock.py` need nothing else.
The laptop host must be **idle**: browsers, IDEs, Docker stacks and this assistant not working.

| Check | Command | Pass |
|---|---|---|
| Read-only environment | `/opt/smartmall-py310/bin/python scripts/check_environment.py --python /opt/smartmall-py310/bin/python --out .../env_readonly.json` | no blocking problem. Verdict "READY (equivalence validation required)" is expected on Arch |
| Single time discipline | part of the above | exactly one of chronyd / timesyncd / Hyper-V sync / guest agent |
| CPU steal | part of the above (not always reported by type-2 hypervisors) | < 2 % |
| Scheduling jitter | part of the above: 2000 × 1 ms sleeps | p99 < 1 ms, max < 5 ms (WSL2 laptop: 1.6 / 13.4 ms, which failed). Reported as a warning, but **a failure here means V3/V6 will very likely fail: fix host load first** |
| Clock gate | `/opt/smartmall-py310/bin/python scripts/check_clock.py --reference ntp --duration 300 --out .../gate_N.json`, twice | **2 consecutive PASS**: raw and kernel rate within 0.1 % (including reference uncertainty), 0 steps > 5 ms, windows ±0.2 %, loopback traffic ±0.5 % |

## 5. Blockers and risks (identified before any installation)

| # | Item | Severity | Resolution |
|---|---|---|---|
| B1 | **Mininet absent from official repos**; AUR status unverified | blocking until resolved | build upstream tag 2.3.0 (§3.3). No AUR package is relied upon |
| B2 | **Mininet 2.3.0 imports `distutils`** (`mininet/node.py:60`, `StrictVersion`); removed from Python ≥ 3.12, so `import mininet.node` fails on Arch's Python 3.14 | **blocking** with system Python | run on CPython **3.10.12** (§3.3); checked by `mininet_imports_with_python`. Not recommended: a setuptools `distutils` shim on 3.14 (untested interpreter for all measurements) |
| B3 | **OVS 4.0.0 vs 2.17.12**: RSTP behaviour and `rstp/show` format unverified | high | V2 parser check + V4 tree and reconvergence + V6 reroute magnitudes. If any differ, build OVS 2.17.12 userspace from the upstream tag against the in-kernel datapath, and repeat V2–V6. Its build on a 2026 toolchain is itself unverified |
| B4 | iperf3 3.22 JSON and UDP behaviour vs 3.9 | high if unpinned | pinned build 3.9 (§3.3). V2 runs the receiver parsers with the runner's exact flags |
| B5 | iproute2 7.3 / iputils 20250605 output formats | medium | V2 runs the project's parsers on live output: `parse_ping` (incl. route-unreachable), `parse_tc_qdisc`, `parse_tc_class_rate_mbps`, batched collector. Any failure stops the migration until the parser is adapted **with fixtures from both versions** and the SMALL regression stays byte-identical |
| B6 | Rolling release: versions change under the study | medium | archive snapshot 2026-11-30 (§3.2); **no `pacman -Syu` from V2 until the end of the 225 runs**; `pacman -Q` recorded per tranche |
| B7 | **Local VM on the same laptop**: the host CPU contention (57 % busy with SmartMall idle) and guest time-sync conflicts that broke WSL2 can recur in any VM | **highest scientific risk** | dedicated vCPUs, one time discipline (§3.1), idle host, then the §4 jitter and clock gates and the V6 timing criteria. If they fail, the local VM is not a valid environment and a separate machine is needed |
| B8 | `/usr/bin/python3` is 3.14 | low | always call `/opt/smartmall-py310/bin/python` (§3.4); `mn` and `mnexec` on root's PATH via /usr/local/bin |
| B9 | OVS 4.0 may need `dpdk` (a package dependency); the kernel datapath is used, not DPDK | low | nothing to configure; record versions |

## 6. Validation: same requirements, plus explicit equivalence with the reference

The V0–V7 sequence of `docs/environment/LINUX_EXPERIMENT_ENVIRONMENT_MIGRATION.md` §6 applies unchanged,
with the Arch interpreter, and these additions.

- **V2 functional check** (`sudo /opt/smartmall-py310/bin/python scripts/check_environment.py --functional`):
  every `parser:*` check must pass, along with netem +18–23 ms and cleanup complete.
- **V4 RSTP smoke** (`validate_large_forwarding.py --steps all`):
  - the tree is identical to the declared and predicted one;
  - every event reconverges with the same forwarding outcome as in
    `docs/large/LARGE_PHASE2_EMULATION_VALIDATION.md`;
  - convergence *times* are reported next to the WSL2 values. A different time is a finding to
    review, not a silent pass.
- **V5 canaries:** as specified (audits incl. `clock_integrity` PASS; delay +40 ± 1 ms; receiver
  ≈ 5 Mb/s).
- **V6 precheck, equivalence table.** Each must match the accepted WSL2 precheck
  (`docs/large/LARGE_PHASE4B_PRECHECK_VALIDATION.md`) within the audit's own tolerances:

  | Condition | WSL2 reference | Required on Arch |
  |---|---|---|
  | LINK_DELAY L1 +20 ms | +39.98 ms on 15 pairs | +40 ± 1 ms on the same 15 pairs |
  | LINK_FAILURE L14 | +4.15 ms on 2 pairs | the same 2 pairs, +4 ± 1 ms |
  | LINK_FAILURE L4 | ±2.08 ms | the same pairs, ±2 ± 0.5 ms |
  | LINK_LOSS L14 5 % | ICMP loss 9.5 % | consistent with 2 × 5 % (audit check) |
  | LINK_BANDWIDTH L28 10 Mb/s (F2 @40) | goodput 9.50 Mb/s | 95–96 % of cap ± audit tolerance |
  | LINK_BANDWIDTH L6 20 Mb/s (F3 @40) | goodput 19.15 Mb/s, +48 ms | the same ± audit tolerance |
  | All 16 | 16/16 audits, 16/16 predictions | 16/16 and 16/16 |
  | Timing | collection median 0.29 s; windows 4.24–4.85 s; 0 overruns | 0 overruns; collection median ≤ 0.29 s **reported** (faster is fine) |

  Any difference outside these bounds stops the migration and is investigated. It is never
  absorbed by changing a tolerance.
- **V7 report:** `docs/environment/LINUX_ENVIRONMENT_VALIDATION.md` gets an Arch section with the package
  list, the built versions and the equivalence table.

The 225-run launch steps are those of the migration plan §7, with
`sudo /opt/smartmall-py310/bin/python` in place of `sudo /usr/bin/python3`.

## 7. What the repository already provides for this

- `scripts/check_environment.py` is now distribution-neutral:
  - it reads versions with pacman or dpkg, accepts Arch OVS unit names, and records version
    differences instead of rejecting;
  - it blocks on missing `ifconfig`, `route`, `killall` or `mnexec`, and on Mininet not
    importing with the experiment interpreter (`--python`);
  - it measures steal, busy time and scheduling jitter, and counts guest-agent time sync;
  - `--functional` runs the project's own parsers on live output.

  Validated read-only on the WSL2 reference host: all reference versions match, the only
  blocking item is `not_wsl`, and jitter is flagged.
- `scripts/check_clock.py --reference ntp`: portable gate, thresholds unchanged.
- Tests: `tests/test_environment_check.py` (version logic for dpkg and pacman, pinned reference,
  Mininet runtime tools) and `tests/test_clock_gate.py`.
