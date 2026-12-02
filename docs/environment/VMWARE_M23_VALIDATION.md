# Phase M2.3 experimental toolchain preparation

**PASS. GO for functional qualification.** The Ubuntu toolchain is installed and V0 passed with zero skips on smartmallVX. M2.1 and M2.2 remain the accepted clock and archive checkpoints. Experimental collection still requires the full VMware qualification sequence.

## Selected toolchain

| Component | Installed version and path | Evidence |
|---|---|---|
| Python | Ubuntu Python 3.14.4 at `/usr/bin/python3` | The core uses the standard library. Ubuntu's packaged Mininet imports with the existing `python3-packaging`. A separate interpreter and pip packages are unnecessary for the preparation checks. |
| Mininet and mnexec | Ubuntu Resolute Universe `2.3.0-1.1build1`, `/usr/bin/mn` and `/usr/bin/mnexec` | Candidate verified against the cached APT SHA-256. Its patched `mininet.node` imports `packaging.version.Version`. The exact candidate was extracted outside the system and imported under Python 3.14.4. |
| Open vSwitch | Ubuntu Resolute Main `openvswitch-switch=3.7.1-2` and `openvswitch-common=3.7.1-2`. `ovs-vsctl`, `ovs-appctl` and `ovs-ofctl` under `/usr/bin`, `ovs-vswitchd` and `ovsdb-server` under `/usr/sbin`. | Userspace 3.7.1 and DB schema 8.8.0. The kernel datapath and basic RSTP output passed their preparation probes. |
| iperf3 | ESnet `3.22.1` at `/usr/local/bin/iperf3` | Ubuntu's native candidate is `3.20-2`. Security fixes shipped after 3.9 and 3.20. The selected upstream release can be built without replacing a system library or running a persistent daemon. |
| Networking utilities and kernel | Existing iproute2 6.19, iputils 20250605, util-linux, kmod and Ubuntu kernel 7.0.0-44-generic. Mininet pulls in `net-tools` and iperf 2. | `/usr/sbin/ip`, `/usr/sbin/tc`, `/usr/bin/ping`, `/usr/bin/nsenter`, `/usr/sbin/modinfo`, `/usr/sbin/ifconfig`, `/usr/sbin/route` and `/usr/bin/killall` resolve under sudo. Modules `openvswitch`, `veth`, `sch_netem` and `sch_htb` loaded on the running kernel. |

The reference toolchain was Ubuntu 22.04 with Python 3.10, Mininet 2.3.0, OVS 2.17 and iperf3 3.9. Version differences require the existing functional equivalence sequence. The APT transaction installed eleven new packages with zero removals and zero upgrades from the configured Ubuntu Resolute Main, Universe and Updates indexes. In addition to Mininet and the two OVS packages, it installed `cgroup-tools`, `iperf` 2.2.1, `libcgroup3`, `libevent-2.1-7t64`, `libunbound8`, `libxdp1`, `net-tools` and `socat`. The iperf 2 dependency is separate from the project's `iperf3` executable. [Reference inventory](../../data/validation/large_phase4c/reference_toolchain_wsl2.txt) · [Ubuntu Mininet](https://packages.ubuntu.com/source/resolute/mininet) · [Ubuntu iperf3 candidate](https://packages.ubuntu.com/resolute/iperf3) · [ESnet releases](https://github.com/esnet/iperf/releases)

The iperf3 source tarball matched ESnet's published SHA-256 `de018b5252e2a7068c89fac8b35a295d83334f2b7814aa9532a2a8107b04a4a9`. It was built with `./configure --disable-shared --enable-static --without-openssl` using the guest compiler. The single staged binary has SHA-256 `97db32948c16082bb8b5b3c2919ad0d2a166fa5265a487d56e2d0b649b534404`. The build includes libiperf and links dynamically to the Ubuntu C runtime. The campaign uses unauthenticated per-experiment flows. [Upstream 3.22.1 release](https://github.com/esnet/iperf/releases/tag/3.22.1)

## Verified before system installation

- Upstream iperf3 `make check` passed all five tests.
- A one-shot loopback UDP compatibility probe used the project runner's flags and unchanged receiver checks. The receiver parser accepted all eight timestamped intervals and measured **5.0013 Mb/s**, zero packet loss, and zero rejected intervals. The sender parser reported **5.0004 Mb/s**. The server summary reported zero bytes with nonzero packets. The existing fallback correctly used receiver interval bytes.
- The checksum-verified Ubuntu Mininet package imported with Python 3.14.4 using an isolated extraction. All **193 project tests passed with zero skips** against those extracted modules and the recovered archive. The installed package was tested separately afterward.
- Chrony was synchronized before installation. No repository code change was needed for the checks above.

## Installation and post-install checks

The operator ran `bash ~/smartmall-m23-build/install-and-probe.sh` at the VMware console and authenticated interactively. The script simulated the package transaction and checked for proposed upgrades and removals before running the following commands. The local transcript is at `~/smartmall-m23-build/install-and-probe.log`.

```bash
sudo apt-get install --no-install-recommends mininet=2.3.0-1.1build1 openvswitch-switch=3.7.1-2
sudo install -m 0755 -o root -g root \
  "$HOME/smartmall-m23-build/iperf-3.22.1/src/iperf3" /usr/local/bin/iperf3
sudo systemctl enable --now openvswitch-switch
```

The script verifies the binary digest before and after installing, then checks OVS services, creates and removes a temporary OVS kernel bridge with no attached physical port, and probes veth and qdisc creation in an ephemeral namespace. It records the privileged executable paths, system Mininet imports and Chrony synchronization. The iperf3 installation is a standalone file and can be removed independently. No Chrony settings, VMware Tools, or general package upgrades are part of this phase.

- `openvswitch-switch` is enabled. It, `ovsdb-server` and `ovs-vswitchd` are active. An isolated bridge with no attached external port appeared under `system@ovs-system`, and the project's RSTP parser recognized it as the root. The temporary bridge was removed.
- An ephemeral network namespace supported a veth pair and both qdiscs. The project's parsers accepted the live netem **20 ms** and HTB **10 Mb/s** configuration. No temporary interface or named namespace remained.
- The installed iperf3 executable matches the tested binary digest and resolves to `/usr/local/bin/iperf3` under sudo. No listener remained on its default port. V1's package-manager version field will have no iperf3 package entry for this standalone build. The executable version and hash above identify the tool.
- `/usr/bin/python3` imported the installed Mininet modules from `/usr/lib/python3/dist-packages`. With the recovered archive and no `PYTHONPATH` override, **V0 ran 193 tests in 5.978 s, all passed, zero skips**. No project code changes were required. The complete output is at `~/smartmall-m23-build/installed-v0.log`.
- After installation, Chrony showed normal leap status and about **0.62 ms** remaining correction. `timedatectl` reported `NTPSynchronized=yes`.

The later V2/V4–V6 qualification must still cover live RSTP with ports, veth/namespace behavior, netem and HTB effect and timing, UDP receiver JSON and pacing under the experiment's actual load, and precheck equivalence. [Migration validation sequence](LINUX_EXPERIMENT_ENVIRONMENT_MIGRATION.md#138)
