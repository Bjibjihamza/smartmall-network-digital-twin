#!/bin/bash
# Apply the approved durable fix (2026-11-30), let the kernel settle, run two 5-min gates.
# Rollback: sudo systemctl enable --now systemd-timesyncd
set -u
cd "$(dirname "$0")/../../../.."
D=data/validation/large_phase4c/repair
LOG=$D/fix.log
log() { echo "$(date -u +%FT%TZ) $*" | tee -a "$LOG"; }
disc() { python3 -c 'import sys;sys.path.insert(0,"src");from smartmall import clockcheck as CK;print(CK.kernel_discipline())'; }
log "before: enabled=$(systemctl is-enabled systemd-timesyncd 2>&1) active=$(systemctl is-active systemd-timesyncd 2>&1)"
sudo systemctl disable --now systemd-timesyncd 2>&1 | tee -a "$LOG"
log "after: enabled=$(systemctl is-enabled systemd-timesyncd 2>&1) active=$(systemctl is-active systemd-timesyncd 2>&1); timedatectl NTP=$(timedatectl show -p NTP --value) synced=$(timedatectl show -p NTPSynchronized --value)"
log "adjtimex at fix: $(disc)"
for i in $(seq 1 7); do sleep 60; log "settling +${i} min adjtimex: $(disc)"; done
for g in 1 2; do
    python3 scripts/check_clock.py --windows-python "${SMARTMALL_WINDOWS_PYTHON:?}" --duration 300 --out "$D/gate_fix_$g.json" > "$D/gate_fix_$g.summary.json"
    rc=$?
    log "gate_fix_$g exit=$rc $(python3 -c "import json;s=json.load(open('$D/gate_fix_$g.summary.json'));print(s['verdict'],s['failures'],'raw',s['raw_vs_host'],'mono',s['mono_vs_host'],'steps',s['realtime_steps'],'win',s['max_abs_window_mono_vs_host'],'tick',s['tick_range'],'flow',s['flow_rate_dev_unloaded'])")"
done
log "final: enabled=$(systemctl is-enabled systemd-timesyncd 2>&1) active=$(systemctl is-active systemd-timesyncd 2>&1)"
