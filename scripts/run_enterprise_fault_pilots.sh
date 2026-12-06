#!/usr/bin/env bash
# Phase 4.3: the eight fault pilots P1 to P8 as one batch, each one from a clean VM (run as root).
# Evidence: one folder per pilot under $OUT (default /tmp/smf_pilots/<UTC time>).
set -u
cd "$(dirname "$0")/.."
OUT="${1:-/tmp/smf_pilots/$(date -u +%Y%m%dT%H%M%SZ)}"
mkdir -p "$OUT"
python3 scripts/enterprise_integrated_trial.py check-clean > "$OUT/clean_before.json"; echo $? > "$OUT/clean_before.rc"
for P in P1 P2 P3 P4 P5 P6 P7 P8; do
  python3 scripts/enterprise_fault_pilots.py pilot "$P" --out "$OUT/$P" > "$OUT/$P.log" 2>&1; echo $? > "$OUT/$P.rc"
  python3 scripts/enterprise_fault_pilots.py down > /dev/null 2>&1
done
python3 scripts/enterprise_integrated_trial.py check-clean > "$OUT/clean_after.json"; echo $? > "$OUT/clean_after.rc"
echo "$OUT"
