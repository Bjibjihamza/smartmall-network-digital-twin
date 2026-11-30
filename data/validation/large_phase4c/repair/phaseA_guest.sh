#!/bin/bash
# Phase A (read-only): guest time services, clocksource, kernel discipline, hv_utils.
cd "$(dirname "$0")/../../../.."
{
echo "## $(date -u +%FT%TZ) guest"; uname -a; cat /proc/cmdline; uptime
echo "## clocksource"; cat /sys/devices/system/clocksource/clocksource0/current_clocksource /sys/devices/system/clocksource/clocksource0/available_clocksource
echo "## timesyncd"; systemctl is-enabled systemd-timesyncd; systemctl is-active systemd-timesyncd
systemctl show systemd-timesyncd -p ActiveState,SubState,UnitFileState,MainPID,ExecMainStartTimestamp
timedatectl status; timedatectl timesync-status 2>&1; timedatectl show-timesync 2>&1
grep -v "^#" /etc/systemd/timesyncd.conf | grep .; ls /etc/systemd/timesyncd.conf.d 2>&1
echo "## other time daemons"
for u in chrony chronyd ntp ntpd ntpsec openntpd; do printf "%s: " $u; systemctl is-active $u 2>&1 | head -1; done
ps -eo pid,comm,args | grep -iE "chrony|ntpd|timesync|openntpd|hv_|ptp" | grep -v grep
echo "## hv_utils / ptp"; ls /sys/module/hv_utils/parameters 2>&1; grep . /sys/module/hv_utils/parameters/* 2>&1
ls -l /dev/ptp* 2>&1; cat /sys/class/ptp/ptp*/clock_name 2>&1
echo "## adjtimex"; python3 -c 'import sys;sys.path.insert(0,"src");from smartmall import clockcheck as CK;print(CK.kernel_discipline())'
echo "## journal (timesync/hv, last 30 min)"; journalctl --since "-30min" --no-pager | grep -iE "timesync|hv_utils|clock change" | tail -12
echo "## time-related units"; systemctl list-units --all --no-pager | grep -iE "time|ntp|clock"
} 2>&1
