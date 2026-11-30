#!/bin/bash
# Read-only snapshot of the toolchain that produced the accepted SMALL/LARGE evidence (WSL2).
echo "## captured $(date -u +%FT%TZ)"
. /etc/os-release; echo "os: $PRETTY_NAME"; echo "kernel: $(uname -r)"
echo "python3: $(/usr/bin/python3 --version 2>&1)"; echo "bash: $BASH_VERSION"
for p in mininet openvswitch-switch openvswitch-common iperf3 iproute2 iputils-ping util-linux ethtool python3; do
  printf "%s: " $p; dpkg-query -W -f='${Version}\n' $p 2>/dev/null || echo "not installed"
done
echo "mn: $(mn --version 2>&1 | tail -1)"; echo "ovs-vsctl: $(ovs-vsctl --version | head -1)"
echo "iperf3: $(iperf3 --version | head -1)"; echo "tc: $(tc -V 2>&1)"; echo "ping: $(ping -V 2>&1 | head -1)"
echo "python mininet module: $(/usr/bin/python3 -c 'import mininet.net as m;print(m.VERSION)' 2>&1)"
echo "kernel modules (loaded):"; lsmod | awk 'NR>1{print $1}' | grep -E "^(openvswitch|sch_netem|sch_htb|sch_tbf|veth|nf_conntrack)$" | tr "\n" " "; echo
echo "kernel config (built-in or module):"; for o in OPENVSWITCH NET_SCH_NETEM NET_SCH_HTB VETH NET_NS; do printf "%s=" $o; (zcat /proc/config.gz 2>/dev/null || cat /boot/config-$(uname -r) 2>/dev/null) | grep -E "^CONFIG_$o=" | cut -d= -f2 || echo "?"; done
echo "cpus: $(nproc)  mem: $(free -g | awk '/Mem/{print $2" GB"}')  clocksource: $(cat /sys/devices/system/clocksource/clocksource0/current_clocksource)"
