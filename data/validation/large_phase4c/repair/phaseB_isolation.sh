#!/bin/bash
# Phase B (controlled isolation test, 2026-11-30): temporarily STOP systemd-timesyncd (no disable,
# no mask, no config change); Hyper-V time sync untouched; Windows untouched. One WSL session, so
# the distro cannot restart in between. Restores the initial state on ANY exit (trap).
set -u
cd "$(dirname "$0")/../../../.."
D=data/validation/large_phase4c/repair
GATE="python3 scripts/check_clock.py --windows-python ${SMARTMALL_WINDOWS_PYTHON:?}"
LOG=$D/phaseB.log
UNIT=systemd-timesyncd
log() { echo "$(date -u +%FT%TZ) $*" | tee -a "$LOG"; }

INIT_ENABLED=$(systemctl is-enabled $UNIT 2>&1)
INIT_ACTIVE=$(systemctl is-active $UNIT 2>&1)
log "initial state: enabled=$INIT_ENABLED active=$INIT_ACTIVE"
STOPPED=0

restore() {
    if [ "$STOPPED" = 1 ] && [ "$INIT_ACTIVE" = active ]; then
        log "restoring: systemctl start $UNIT"
        sudo systemctl start $UNIT
    fi
    log "final state: enabled=$(systemctl is-enabled $UNIT 2>&1) active=$(systemctl is-active $UNIT 2>&1) (initial enabled=$INIT_ENABLED active=$INIT_ACTIVE)"
}
trap restore EXIT

gate() {   # gate <label> <seconds>
    log "gate $1 (${2}s) start; adjtimex: $(python3 -c 'import sys;sys.path.insert(0,"src");from smartmall import clockcheck as CK;print(CK.kernel_discipline())')"
    $GATE --duration "$2" --out "$D/gate_$1.json" > "$D/gate_$1.summary.json"
    log "gate $1 exit=$? $(python3 -c "import json;s=json.load(open('$D/gate_$1.summary.json'));print(s['verdict'],'raw',s['raw_vs_host'],'mono',s['mono_vs_host'],'steps',s['realtime_steps'],'maxstep',s['max_abs_step_s'],'win',s['max_abs_window_mono_vs_host'],'tick',s['tick_range'],'flow',s['flow_rate_dev_unloaded'])")"
}
unsafe() {  # abort if the test made things clearly worse
    python3 -c "import json,sys;s=json.load(open('$D/gate_$1.summary.json'));sys.exit(0 if (s['max_abs_step_s']>1.0 or abs(s['mono_vs_host'])>0.10) else 1)"
}

gate A_baseline 300
log "STOP $UNIT (temporary; unit file, enablement and configuration unchanged)"
sudo systemctl stop $UNIT && STOPPED=1
log "after stop: enabled=$(systemctl is-enabled $UNIT 2>&1) active=$(systemctl is-active $UNIT 2>&1)"
sleep 30
for i in 1 2 3; do
    gate B_stopped_$i 300
    if unsafe B_stopped_$i; then log "ABORT: larger time errors than baseline"; exit 3; fi
done
restore; STOPPED=0; trap - EXIT
sleep 30
gate C_restored 120
log "done"
