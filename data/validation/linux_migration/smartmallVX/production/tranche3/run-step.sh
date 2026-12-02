#!/usr/bin/env bash
# One production step (tranche, resume or retry campaign) with pre-flight, snapshots and post-processing.
# usage: run-step.sh <evidence dir> <campaign args...>   (args passed to run_small_scenario_campaign.py)
set -euo pipefail
export LC_ALL=C PYTHONDONTWRITEBYTECODE=1
cd "$HOME/projects/smartmall-network-digital-twin"
out=$1; shift
test ! -e "$out/console.txt"
mkdir -p "$out"
sudo -n true
snapshot() {
    ip netns list | sort
    ip -j link show | /usr/bin/python3 -B -c 'import json,sys; print(*sorted(x["ifname"] for x in json.load(sys.stdin)),sep="\n")'
    sudo -n ovs-vsctl --timeout=5 list-br | sort
    sudo -n ovs-dpctl show 2>/dev/null | grep -c '^system@' | sed 's/^/datapaths=/' || true
    pgrep -a -x 'iperf3|mn|mnexec' || test "$?" -eq 1
    ps -eo pid,comm | grep -E 'mininet:' || test "$?" -eq 1
}
clock_status() {
    date -u -Ins
    chronyc tracking
    timedatectl show -p NTPSynchronized
    test "$(timedatectl show -p NTPSynchronized --value)" = yes
}
echo "preflight $(date -u -Is)" >"$out/status"
clock_status >"$out/clock-before.txt"
systemctl show ovs-vswitchd -p MainPID -p ExecMainStartTimestamp >"$out/ovs-before.txt"
snapshot >"$out/resources-before.txt"
test "$(cat "$out/resources-before.txt")" = $'ens33\nlo\ndatapaths=0'
sudo -n /usr/bin/python3 -B scripts/check_environment.py --python /usr/bin/python3 --out "$out/preflight.json" >"$out/preflight.txt"
/usr/bin/python3 -B scripts/check_clock.py --reference ntp --duration 300 --out "$out/clock-gate.json" >"$out/clock-gate.txt"
/usr/bin/python3 -B scripts/run_small_scenario_campaign.py "$@" --dry-run >"$out/dry-run.txt"
echo "running $(date -u -Is)" >"$out/status"
finish() {
    rc=$?
    trap - EXIT
    snapshot >"$out/resources-after.txt" || rc=1
    diff -u "$out/resources-before.txt" "$out/resources-after.txt" >"$out/cleanup.diff" || rc=1
    clock_status >"$out/clock-after.txt" || rc=1
    systemctl show ovs-vswitchd -p MainPID -p ExecMainStartTimestamp >"$out/ovs-after.txt"
    cmp -s "$out/ovs-before.txt" "$out/ovs-after.txt" || rc=1
    echo "done rc=$rc campaign_rc=${campaign_rc:-none} $(date -u -Is)" >"$out/status"
    exit "$rc"
}
trap finish EXIT
campaign_rc=0
sudo -n /usr/bin/python3 -B -u scripts/run_small_scenario_campaign.py "$@" |& tee "$out/console.txt" || campaign_rc=$?
manifest=$(sed -n 's/^Manifest: //p' "$out/console.txt")
test -f "$manifest"
campaign=$(dirname "$manifest")
echo "$campaign" >"$out/campaign.txt"
/usr/bin/python3 -B scripts/audit_small_scenario.py --campaign "$campaign" --out-dir "$out/re-audit" >"$out/re-audit.txt" || true
/usr/bin/python3 -B scripts/analyze_large_pilot.py "$campaign" \
  --compare-design data/validation/large_phase4/design_check.json --out "$out/analysis.json" >"$out/analysis.txt"
