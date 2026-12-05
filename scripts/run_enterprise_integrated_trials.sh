#!/bin/bash
# SmartMall Enterprise: two integrated healthy-operation trials (payment, camera, parking, Wi-Fi at once on one topology), each from a clean environment.
# Run from anywhere on the experiment VM:  sudo bash scripts/run_enterprise_integrated_trials.sh
# Results go to $OUT (default: results/integrated_<UTC timestamp> under the checkout) and are handed back to the sudo user.
set -u
ROOT="$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)"
cd "$ROOT"
T=scripts/enterprise_integrated_trial.py
R="${OUT:-results/integrated_$(date -u +%Y%m%dT%H%M%SZ)}"
mkdir -p "$R"
echo "== preflight";            python3 -B $T preflight   > "$R/preflight.json";      echo "rc=$?" | tee "$R/preflight.rc"
echo "== clean before trial 1"; python3 -B $T check-clean > "$R/clean_before_1.json"; echo "rc=$?" | tee "$R/clean_before_1.rc"
echo "== trial 1";              python3 -B $T trial --out "$R/trial1";                 echo "rc=$?" | tee "$R/trial1.rc"
echo "== cleanup";              python3 -B $T down        > "$R/down.json";            echo "rc=$?" | tee "$R/down.rc"
echo "== clean before trial 2"; python3 -B $T check-clean > "$R/clean_before_2.json"; echo "rc=$?" | tee "$R/clean_before_2.rc"
echo "== trial 2";              python3 -B $T trial --out "$R/trial2";                 echo "rc=$?" | tee "$R/trial2.rc"
echo "== clean after";          python3 -B $T check-clean > "$R/clean_after.json";     echo "rc=$?" | tee "$R/clean_after.rc"
[ -n "${SUDO_USER:-}" ] && chown -R "$SUDO_USER:$SUDO_USER" "$R"
echo "== results in $R"
