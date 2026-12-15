# Installing and running SmartMall

## 1. Workstation

| Need | Version |
|---|---|
| Windows + PowerShell | Windows 10/11, PowerShell 5.1 or later |
| Python | **3.13.2**, matching the frozen model's manifest |
| Python packages | [`requirements-models.txt`](../requirements-models.txt): numpy 2.2.3, scikit-learn 1.9.0, joblib 1.5.3 |
| Node.js | 18 or later, only for the JavaScript tests and the presentation-document generator |
| Browser | Microsoft Edge or another recent browser |
| OpenSSH client | `ssh` and `scp` on the PATH, for live mode only |

```powershell
py -3.13 -m venv .venv
.venv\Scripts\python -m pip install -r requirements-models.txt
```

**Which Python the launcher uses**, in this order:

1. the `SMARTMALL_PYTHON` environment variable;
2. `"python"` in `smartmall.local.json`;
3. the project's `.venv`;
4. `python` on the PATH.

**Version check.** The launcher compares the Python, numpy, scikit-learn and joblib versions with the manifest, and reports any difference. It never hides it. With other versions, scikit-learn may emit `InconsistentVersionWarning` when it loads the artefacts.

## 2. Experiment VM (live mode only)

- **System.** An Ubuntu VM reachable over SSH with key authentication. The SSH user needs passwordless `sudo -n`, because the topology is built as root.
- **Packages.** `openvswitch-switch`, `iproute2`, `iptables`, `tcpdump`, `dnsmasq`, `busybox` (for `udhcpc`), `bind9-dnsutils` (for `dig`) and `python3`.
- **Deployment.** The launcher copies the collector scripts into `~/sml-72/` on the VM. The collector works in `/tmp/sml_72/`.
- **Connection settings.** Use either the variables `SMARTMALL_VM` (`user@host`) and `SMARTMALL_VM_CLE` (private key path), or the local file `smartmall.local.json`, created from [`smartmall.example.json`](../smartmall.example.json).
  - That file is git-ignored.
  - Never commit a key, a key path or a password.

## 3. Start, use, stop

| Command | Effect |
|---|---|
| `.\smartmall.ps1` | live mode if the VM answers, otherwise replay only (it says which) |
| `.\smartmall.ps1 -Regie` | live mode with the operator control room |
| `.\smartmall.ps1 -Mode rejeu` | replay only, no VM needed |
| `.\smartmall.ps1 -SansNavigateur` | do not open the browser |
| `.\smartmall.ps1 -Etat` | state of the local server and of the VM session |
| `.\smartmall.ps1 -Arreter` | stop the VM session cleanly (end of window, topology torn down, checked), then the server |

**Address and logs.** The viewer is at `http://127.0.0.1:8767/`. Server logs go to `.smartmall/`, which is git-ignored.

**Live session timing.**

- The first window arrives 40–55 s after the start.
- The control room offers: start, inject the SW-SEC fault, restore, suspend, resume and stop.
- Suspend and stop ask for confirmation, because they interrupt the data.

**Keyboard.**

| Key | Effect |
|---|---|
| `1` `2` `3` | 3D, 2D or combined view |
| `P` | guided presentation |
| `M` | map of the sequences |
| `N` | presenter notes |
| `R` | resume the sequence after free exploration |
| `F` | full screen |
| `Page Up` / `Page Down` | previous or next sequence |

**Presentation documents.** The defense guide is [`presentation/GUIDE_SOUTENANCE.md`](presentation/GUIDE_SOUTENANCE.md); the complete tour's guide is [`presentation/GUIDE_DEMONSTRATION.md`](presentation/GUIDE_DEMONSTRATION.md). The maps and spoken scripts of both (`PRESENTATION_MAP.md`, `PRESENTATION_SCRIPT.md`, `SOUTENANCE_SCRIPT.md`) are generated from `viewer/enterprise/presentation_script.js` by `node scripts/build_presentation_docs.js`.

**If the VM is unavailable**, the launcher falls back to replay and says so; chapters 1 to 4 of the presentation remain fully playable.

## 4. Lower-level commands

```powershell
.venv\Scripts\python scripts/smartmall_server.py --rejeu                       # server alone, replay only
.venv\Scripts\python scripts/smartmall_server.py --vm USER@HOST --cle KEY --regie
.venv\Scripts\python scripts/diagnostic_6_4.py diagnose data/examples/diagnostic_6_4/2_panne_cause_proposee.entree.json
.venv\Scripts\python scripts/live_server_7_2.py commande panne                  # operator word to the VM collector (SMARTMALL_VM, SMARTMALL_VM_CLE)
```

Scripted live checks, which only read the server and the VM:

```powershell
.venv\Scripts\python scripts/run_live_cycles.py --vm USER@HOST --cle KEY --port 8767 --observer 2700 --cycles 3 --sortie cycles.jsonl
.venv\Scripts\python scripts/check_live_session.py --vm USER@HOST --cle KEY --port 8767 --sortie checks.jsonl --toutes 300 --duree 5700
```

`run_live_cycles.py` sends operator commands through the same path as the control room, so use it only on a test session.

On the VM, from a copy of the repository, the healthy-operation trials run as root:

```bash
sudo bash scripts/run_enterprise_integrated_trials.sh
```

## 5. Troubleshooting

| Symptom | Meaning and action |
|---|---|
| *VM indisponible* | SSH failed. The launcher retries every 5 s; check the VM, the address and the key. Replay keeps working. |
| *Attente de la première fenêtre* for more than 60 s | Check `.\smartmall.ps1 -Etat`, and `/tmp/sml_72.log` on the VM. |
| *Données périmées* or *Flux interrompu* | Windows are late or no longer arriving. The last result is greyed out and marked historical; only a new valid window clears it. |
| *Serveur injoignable* | The local server stopped; run `.\smartmall.ps1` again. |
| Version warning at start | The environment differs from the manifest; reinstall `requirements-models.txt` in `.venv`. |
