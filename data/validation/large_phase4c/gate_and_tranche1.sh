#!/bin/bash
# Final 5-min clock gate (corrected triplet); only if it PASSES, launch tranche 1/5 as a new campaign.
cd "$(dirname "$0")/../../.."
D=data/validation/large_phase4c
echo "## $(date -u +%FT%TZ) timesyncd enabled=$(systemctl is-enabled systemd-timesyncd 2>&1) active=$(systemctl is-active systemd-timesyncd 2>&1); bridges=$(sudo ovs-vsctl list-br | wc -l) netns=$(ip netns list | wc -l)"
python3 scripts/check_clock.py --windows-python "${SMARTMALL_WINDOWS_PYTHON:?}" --duration 300 --out $D/gate_final_tranche1.json
rc=$?
echo "## $(date -u +%FT%TZ) gate exit=$rc"
if [ $rc -ne 0 ]; then echo "GATE FAILED: tranche 1 NOT launched"; exit 10; fi
echo "## $(date -u +%FT%TZ) launching tranche 1/5"
sudo /usr/bin/python3 scripts/run_small_scenario_campaign.py configs/large_phase4_dataset.json --tranche 1/5 2>&1 | grep -v quantum
echo "## $(date -u +%FT%TZ) campaign exit=${PIPESTATUS[0]}; bridges=$(sudo ovs-vsctl list-br | wc -l) netns=$(ip netns list | wc -l) mnprocs=$(pgrep -f mnexec | wc -l)"
