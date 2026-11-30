#!/bin/bash
# Tranche-1 pre-flight (read-only) + 5-min clock gate. Exit code = gate exit code.
cd "$(dirname "$0")/../../.."
echo "## $(date -u +%FT%TZ) pre-flight"
echo "timesyncd: enabled=$(systemctl is-enabled systemd-timesyncd 2>&1) active=$(systemctl is-active systemd-timesyncd 2>&1)"
echo "ovs bridges: $(sudo ovs-vsctl list-br | wc -l); netns: $(ip netns list | wc -l); mininet procs: $(pgrep -f mnexec | wc -l); -eth ifaces: $(ip -o link | grep -c -- '-eth')"
df -h /mnt/c / | tail -2
python3 scripts/run_small_scenario_campaign.py configs/large_phase4_dataset.json --tranche 1/5 --dry-run 2>&1 | grep -E 'Tranche|Estimated|DRY'
python3 scripts/check_clock.py --windows-python "${SMARTMALL_WINDOWS_PYTHON:?}" --duration 300 --out data/validation/large_phase4c/gate_preflight_tranche1.json
