#!/bin/bash
# Read-only: 30-min observation, then two consecutive 5-min gates (2026-11-30). No system change.
set -u
cd "$(dirname "$0")/../../../.."
D=data/validation/large_phase4c/repair
LOG=$D/observe.log
log() { echo "$(date -u +%FT%TZ) $*" | tee -a "$LOG"; }
log "timesyncd: enabled=$(systemctl is-enabled systemd-timesyncd 2>&1) active=$(systemctl is-active systemd-timesyncd 2>&1)"
run() {
    python3 scripts/check_clock.py --windows-python "${SMARTMALL_WINDOWS_PYTHON:?}" --duration "$2" --out "$D/$1.json" > "$D/$1.summary.json"
    log "$1 exit=$? $(python3 -c "import json;s=json.load(open('$D/$1.summary.json'));print(s['verdict'],s['failures'])")"
}
run observe_30min 1800
run gate_final_1 300
run gate_final_2 300
