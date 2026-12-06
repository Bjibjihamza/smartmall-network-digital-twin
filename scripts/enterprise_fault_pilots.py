#!/usr/bin/env python3
"""SmartMall Enterprise, phase 4.3: the eight fault pilots P1 to P8 of the catalogue (commit 52e914e), as one batch.

Each pilot runs alone, from a clean VM, on the integrated topology of scripts/enterprise_integrated_trial.py
(same namespaces, bridges, addresses, services and usage programs). A pilot is a series of windows:

    sain -> panne A -> rétabli A [-> panne B -> rétabli B ...]

In every window the four usages run: payment from POS-A, video (continuous CAM-ENTREE stream recorded by the
NVR, and PC-SEC viewing the latest image), parking (periodic position reports, remote command from PC-SEC, and a
local badge at IOT-GW), Wi-Fi (GUEST-1 starts without an address; STAFF-1 keeps the lease it got first).

Evidence of one pilot, two separate parts:
    verite_terrain.json   prediction (written before the fault), injected commands and their times, restore
                          commands, configuration snapshots, the label of every window. Never a diagnostic input.
    mesures/              what a diagnosis may read: usage logs, service logs, interface counters (G2 only:
                          packets, bytes, errors), NAT and access-rule counters, window boundaries without labels.

    python3 scripts/enterprise_fault_pilots.py plan            # injections, restores and predictions, no root
    sudo python3 scripts/enterprise_fault_pilots.py pilot P4 --out DIR
    python3 scripts/enterprise_fault_pilots.py analyze DIR     # re-run the analysis on recorded evidence
"""
from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import json
import os
import shutil
import signal
import statistics
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
CATALOG = REPO / "docs" / "enterprise_study" / "fault_catalog" / "catalog.json"


def _load(name: str, file: str):
    spec = importlib.util.spec_from_file_location(name, HERE / file)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


IT = _load("smi_pilot_base", "enterprise_integrated_trial.py")
PAY, CAM, PARK, WIFI = IT.PAY, IT.CAM, IT.PARK, IT.WIFI
NS, BR, ADDR, RUN = IT.NS, IT.BR, IT.ADDR, IT.RUN
ip_only = IT.ip_only

WINDOW_MIN_S = 16.0          # T: each window lasts at least this long (32 images, 8 periodic reports)
SETTLE_S = 1.5               # T: pause between an injection or a restore and the start of the window
CAMERA_COUNT = 4000          # the stream runs for the whole pilot and is stopped at the end
SERIES_FLOWS = ("PAIEMENT:POS-A", "VIDEO:CAM-ENTREE", "CONSULTATION:PC-SEC", "PARKING:PC-SEC",
                "WIFI_VISITEURS:AP-GUEST-A:dhcp", "WIFI_VISITEURS:AP-GUEST-A:web",
                "WIFI_PERSONNEL:dhcp-dns", "WIFI_PERSONNEL:intranet", "WIFI_PERSONNEL:web")
NAT_RULE = ["-o", "re-wan", "-s", "10.20.31.0/28", "-j", "SNAT", "--to-source", IT.NAT_TO]
ACL_P8 = ["-i", "d1-svi81", "-s", "10.20.81.0/27", "-d", "10.20.70.0/27", "-m", "comment", "--comment",
          "SEC-05-deny-iot", "-j", "REJECT", "--reject-with", "icmp-admin-prohibited"]


def nsx(host: str, *a) -> list[str]:
    return ["ip", "netns", "exec", NS[host], *map(str, a)]


# --------------------------------------------------------------------------------------------- the pilots (pure)
def cmd(*argv):
    return {"cmd": list(map(str, argv))}


PILOTS = {
    "P1": {"titre": "Coupure de UP1-SW-IOT sur la topologie intégrée",
           "faults": [{"scenario": "F-CUT-UP1-SW-IOT", "inject": [cmd("ip", "link", "set", "d1-diot", "down")],
                       "restore": [cmd("ip", "link", "set", "d1-diot", "up")]}],
           "attendu": "seul le parking est coupé (commande et rapports périodiques) ; le badge local ouvre toujours ; "
                      "paiement, vidéo, consultation et Wi-Fi restent sains"},
    "P2": {"titre": "Coupure du lien d'accès de POS-A, puis extinction de POS-A, sous le même trafic",
           "faults": [{"scenario": "F-CUT-ACC-POS-A", "inject": [cmd("ip", "link", "set", "swn-p1", "down")],
                       "restore": [cmd("ip", "link", "set", "swn-p1", "up")]},
                      {"scenario": "F-OFF-POS-A", "off": ["POS-A"],
                       "inject": [cmd(*nsx("POS-A", "ip", "link", "set", "posa-eth0", "down"))],
                       "restore": [cmd(*nsx("POS-A", "ip", "link", "set", "posa-eth0", "up")),
                                   cmd(*nsx("POS-A", "ip", "route", "replace", "default", "via", ADDR["POS-A"]["gw"]))]}],
           "attendu": "le paiement seul tombe dans les deux cas ; hors G3, les mesures centrales sont identiques "
                      "(aucune requête au service, compteur NAT immobile, port de SW-COM-N muet)"},
    "P3": {"titre": "Extinction de SW-SEC, puis trou noir de SW-SEC, sous le même trafic",
           "faults": [{"scenario": "F-OFF-SW-SEC",
                       "inject": [cmd("ip", "link", "set", p, "down") for p in ("ssec-p1", "ssec-p2", "ssec-up1")],
                       "restore": [cmd("ip", "link", "set", p, "up") for p in ("ssec-p1", "ssec-p2", "ssec-up1")]},
                      {"scenario": "F-BH-SW-SEC", "inject": [cmd("ovs-ofctl", "add-flow", BR["SW-SEC"], "priority=100,actions=drop")],
                       "restore": [cmd("ovs-ofctl", "--strict", "del-flows", BR["SW-SEC"], "priority=100")]}],
           "attendu": "vidéo, consultation et parking tombent dans les deux cas ; paiement et Wi-Fi sains ; "
                      "le trou noir laisse les ports actifs : les compteurs d'entrée de SW-SEC montent encore"},
    "P4": {"titre": "VLAN 81 retiré de UP1-SW-SEC",
           "faults": [{"scenario": "F-VLAN-UP1-SW-SEC-VLAN_81", "inject": [cmd("ovs-vsctl", "set", "port", "d1-dsec", "trunks=999,80")],
                       "restore": [cmd("ovs-vsctl", "set", "port", "d1-dsec", "trunks=999,80,81")]}],
           "attendu": "l'enregistrement vidéo (VLAN 80) continue ; la consultation et la commande de la barrière (VLAN 81) "
                      "échouent ; les rapports périodiques vers PC-SEC aussi"},
    "P5": {"titre": "DHCP de SRV-INFRA arrêté, DNS gardé",
           "faults": [{"scenario": "F-SVC-SRV-INFRA-DHCP", "inject": [{"service": "infra", "variant": "sans_dhcp"}],
                       "restore": [{"service": "infra", "variant": "normal"}]}],
           "staff_renew": True,
           "attendu": "le client qui démarre (GUEST-1) n'obtient pas de bail ; le client qui a déjà un bail (STAFF-1) "
                      "continue (DNS, intranet, Web) mais échoue s'il tente un renouvellement"},
    "P6": {"titre": "Règle NAT du VLAN 31 retirée",
           "faults": [{"scenario": "F-NAT-R-EDGE-NAT_VLAN_31",
                       "inject": [cmd(*nsx("R-EDGE", "iptables", "-t", "nat", "-D", "POSTROUTING", *NAT_RULE))],
                       "restore": [cmd(*nsx("R-EDGE", "iptables", "-t", "nat", "-I", "POSTROUTING", "1", *NAT_RULE))]}],
           "attendu": "le paiement échoue (délai d'attente : R-ISP n'a pas de route de retour) ; le Web des visiteurs "
                      "et du personnel passe ; les compteurs NAT des VLAN 50 et 55 montent"},
    "P7": {"titre": "Perte de 3 % sur UP1-SW-SRV, dans les deux sens, trois cycles",
           "faults": [{"scenario": "F-LOSS-UP1-SW-SRV",
                       "inject": [cmd("tc", "qdisc", "add", "dev", d, "root", "netem", "loss", "3%") for d in ("d1-dsrv", "ssrv-up1")],
                       "restore": [cmd("tc", "qdisc", "del", "dev", d, "root") for d in ("d1-dsrv", "ssrv-up1")]}],
           "cycles": 3,
           "attendu": "aucun usage interrompu ; des reprises TCP allongent quelques envois d'images et peut-être la "
                      "consultation ; DNS et DHCP en UDP peuvent échouer ponctuellement ; effet faible face à la variation normale"},
    "P8": {"titre": "Refus 81 vers 70 ajouté par erreur sur DSW-1",
           "faults": [{"scenario": "F-ACL-DSW-1-ACL_81_vers_70",
                       "inject": [cmd(*nsx("DSW-1", "iptables", "-I", "FORWARD", "1", *ACL_P8))],
                       "restore": [cmd(*nsx("DSW-1", "iptables", "-D", "FORWARD", *ACL_P8))]}],
           "attendu": "la commande de la barrière est refusée (ICMP 13) ; la consultation depuis PC-SEC passe ; "
                      "les rapports périodiques de IOT-GW vers PC-SEC (sens 70 vers 81) continuent ; le compteur de la règle monte"},
}


# ---- phase 4.4: loss sweeps (1, 3, 5 %) against healthy windows of the same length under the same load.
# Each fault has a key (scenario@intensity); the order rotates from one cycle to the next (no fixed order effect).
def _loss(scenario: str, ifaces: tuple, pct: int) -> dict:
    return {"scenario": scenario, "cle": f"{scenario}@{pct}%", "parametre": f"{pct}%",
            "inject": [cmd("tc", "qdisc", "add", "dev", d, "root", "netem", "loss", f"{pct}%") for d in ifaces],
            "restore": [cmd("tc", "qdisc", "del", "dev", d, "root") for d in ifaces]}


def _sweep(title: str, scenario: str, ifaces: tuple, use: str) -> dict:
    faults = [_loss(scenario, ifaces, x) for x in (1, 3, 5)]
    k = [f["cle"] for f in faults]
    return {"titre": title, "faults": faults, "usage_de_la_serie": use,
            "ordre": k + k[1:] + k[:1] + k[2:] + k[:2] + k,        # 4 cycles: 1 3 5 | 3 5 1 | 5 1 3 | 1 3 5
            "attendu": "à 1 % : peu ou pas d'effet ; à 3 et 5 % : accusés vidéo tardifs (reprises TCP) ; "
                       "aucun usage interrompu ; les autres flux passent par leurs reprises"}


SRV_LINK, SEC_LINK = ("d1-dsrv", "ssrv-up1"), ("d1-dsec", "ssec-up1")
SWEEPS = {
    "P7-A": _sweep("Balayage de perte 1, 3, 5 % sur UP1-SW-SRV, série de calibration", "F-LOSS-UP1-SW-SRV", SRV_LINK, "calibration"),
    "P7-B": _sweep("Balayage de perte 1, 3, 5 % sur UP1-SW-SRV, série de validation", "F-LOSS-UP1-SW-SRV", SRV_LINK, "validation"),
    "P7-C": _sweep("Balayage de perte 1, 3, 5 % sur UP1-SW-SEC, série de validation", "F-LOSS-UP1-SW-SEC", SEC_LINK, "validation"),
}


def spec(pid: str) -> dict:
    return PILOTS.get(pid) or SWEEPS[pid]


def windows_of(pilot: dict) -> list[dict]:
    """The window plan of one pilot: label and fault of each window (ground truth)."""
    w = [{"label": "sain", "scenario": None}]
    by = {f.get("cle", f["scenario"]): f for f in pilot["faults"]}
    order = pilot.get("ordre") or [f.get("cle", f["scenario"]) for _ in range(pilot.get("cycles", 1)) for f in pilot["faults"]]
    for key in order:
        f = by[key]
        x = {"scenario": f["scenario"]}
        if "cle" in f:
            x.update(cle=key, parametre=f["parametre"])
        w += [{"label": "panne", **x}, {"label": "retabli", **x}]
    for i, x in enumerate(w, 1):
        x["fenetre"] = f"w{i:02d}"
    return w


def catalog() -> dict:
    return json.loads(CATALOG.read_text(encoding="utf-8"))


def flows_of(usages_vm: dict) -> set[str]:
    return {f"{u}:{x}" for u, xs in usages_vm.items() if not u.endswith("#note") for x in xs}


def prediction(pid: str, cat: dict | None = None) -> dict:
    """What the catalogue predicts for each fault of the pilot, written before the fault is applied."""
    cat = cat or catalog()
    by = {s["id"]: s for s in cat["scenarios"]}
    P = spec(pid)
    out = {"pilote": pid, "titre": P["titre"], "attendu": P["attendu"], "pannes": []}
    for f in P["faults"]:
        s = by[f["scenario"]]
        touched = flows_of(s["usages_touches"]["vm"])
        out["pannes"].append({"scenario": s["id"], **({"cle": f["cle"], "parametre": f["parametre"]} if "cle" in f else {}), "cible": s["verite_terrain"]["cible"], "objet": s["verite_terrain"]["objet"],
                              "famille": s["verite_terrain"]["famille"], "flux_touches_prevus": sorted(touched),
                              "flux_preserves_prevus": sorted(set(SERIES_FLOWS) - touched),
                              "confusions_du_catalogue": s["confusions"], "signaux_pilote": s["signaux_pilote"]})
    return out


def plan() -> dict:
    cat = catalog()
    return {pid: {"fenetres": windows_of(p), "pannes": [{"scenario": f["scenario"], "injection": f["inject"],
                                                        "retablissement": f["restore"], "eteints": f.get("off", [])}
                                                       for f in p["faults"]], "prediction": prediction(pid, cat)}
            for pid, p in PILOTS.items()}


# --------------------------------------------------------------------------------------------- execution (root)
def run(argv, log=None, check=True, timeout=30, env=None):
    return IT.run(argv, log, check=check, timeout=timeout, env=env)


def iface_counters() -> dict:
    """G2 counters of every interface of the topology: packets, bytes, errors. State and drops are left out (G3)."""
    def parse(js):
        out = {}
        for x in json.loads(js or "[]"):
            s = x.get("stats64", {})
            r, t = s.get("rx", {}), s.get("tx", {})
            out[x["ifname"]] = {"rx_packets": r.get("packets", 0), "rx_bytes": r.get("bytes", 0), "rx_errors": r.get("errors", 0),
                                "tx_packets": t.get("packets", 0), "tx_bytes": t.get("bytes", 0), "tx_errors": t.get("errors", 0)}
        return out
    names = {n for a, _, b, _, _ in IT.VETH for n in (a, b)} | {f"d1-svi{v}" for v in IT.SVI} | {f"d1-svi{v}b" for v in IT.SVI}
    res = {k: v for k, v in parse(run(["ip", "-s", "-j", "link", "show"], check=False).stdout).items() if k in names}
    for h, ns in NS.items():
        for k, v in parse(run(["ip", "-n", ns, "-s", "-j", "link", "show"], check=False).stdout).items():
            if k in names:
                res[k] = v
    return res


def rule_counters() -> dict:
    """Packet counters of the NAT rules of R-EDGE and of the access rules of DSW-1 (by comment or source)."""
    nat = {}
    for line in run(nsx("R-EDGE", "iptables", "-t", "nat", "-L", "POSTROUTING", "-v", "-x", "-n"), check=False).stdout.splitlines():
        p = line.split()
        if len(p) > 8 and p[2] == "SNAT":
            nat[p[7]] = int(p[0])
    acl = {}
    for line in run(nsx("DSW-1", "iptables", "-L", "-v", "-x", "-n"), check=False).stdout.splitlines():
        if "/*" in line and line.split() and line.split()[0].isdigit():
            acl[line.split("/*")[1].split("*/")[0].strip()] = int(line.split()[0])
    return {"nat": nat, "acl": acl}


def config_snapshot() -> dict:
    """Configuration that a restore must bring back exactly (ground truth side)."""
    ipt = lambda host, *t: "\n".join(l for l in run(nsx(host, "iptables-save", *t), check=False).stdout.splitlines()
                                     if not l.startswith("#") and not l.startswith(":"))
    return {"ovs_ports": {br: run(["ovs-vsctl", "--format=json", "--columns=name,tag,trunks,vlan_mode", "list", "port"], check=False).stdout
                          for br in ["*"]},
            "ovs_flows": {br: sorted(l.strip() for l in run(["ovs-ofctl", "--no-stats", "dump-flows", br], check=False).stdout.splitlines()
                                     if "NXST" not in l and "OFPST" not in l) for br in BR.values()},
            "liens_actifs": sorted(l.split()[0].split("@")[0] for l in run(["ip", "-br", "link"], check=False).stdout.splitlines()
                                   if l.split() and " UP " in f" {l} " and l.split()[0].split("@")[0] in {n for a, _, b, _, _ in IT.VETH for n in (a, b)}),
            "liens_actifs_ns": {h: sorted(l.split()[0].split("@")[0] for l in run(["ip", "-n", ns, "-br", "link"], check=False).stdout.splitlines()
                                          if l.split() and l.split()[1] in ("UP", "UNKNOWN")) for h, ns in NS.items()},
            "routes": {h: run(["ip", "-n", ns, "-4", "route"], check=False).stdout for h, ns in NS.items() if h not in ("GUEST-1", "STAFF-1")},
            "iptables_dsw1": ipt("DSW-1"), "nat_r_edge": ipt("R-EDGE", "-t", "nat"),
            "tc": run(["tc", "qdisc", "show"], check=False).stdout.count("netem")}


def pilot(pid: str, out: Path) -> int:
    P = spec(pid)
    out.mkdir(parents=True, exist_ok=True)
    M = out / "mesures"
    shutil.rmtree(M, ignore_errors=True)
    for sub in ("paiement", "camera", "parking", "wifi", "compteurs"):
        (M / sub).mkdir(parents=True)
    gt = {"pilote": pid, "titre": P["titre"], "prediction": prediction(pid),
          "prediction_ecrite_a": dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds"),
          "fenetres": [], "injections": [], "preflight": IT.preflight()}
    gt_file = out / "verite_terrain.json"
    save_gt = lambda: gt_file.write_text(json.dumps(gt, indent=1, ensure_ascii=False, default=list), encoding="utf-8")
    save_gt()                                                     # the prediction exists before anything runs
    if not gt["preflight"]["ok"]:
        print("preflight failed:", gt["preflight"]["missing"], file=sys.stderr); return 2
    gt["propre_avant"] = IT.leftovers()
    if not IT.is_clean(gt["propre_avant"]):
        save_gt(); print("environment not clean", gt["propre_avant"], file=sys.stderr); return 2
    cmdlog: list = []
    procs: dict = {}
    lock = threading.Lock()
    F = {"till": M / "paiement" / "caisse_POS-A.jsonl", "service": M / "paiement" / "service_SRV-EXTERNAL.jsonl",
         "camera": M / "camera" / "camera_CAM-ENTREE.jsonl", "nvr": M / "camera" / "nvr_NVR.jsonl",
         "pcsec_camera": M / "camera" / "poste_PC-SEC.jsonl", "gw": M / "parking" / "iot-gw_controleur.jsonl",
         "pcsec_parking": M / "parking" / "poste_PC-SEC.jsonl", "wifi": M / "wifi" / "deroulement.jsonl",
         "app_http": M / "wifi" / "srv-app_http.jsonl", "ext_http": M / "wifi" / "srv-external_http.jsonl",
         "fenetres": M / "fenetres.jsonl", "compteurs": M / "compteurs" / "compteurs.jsonl"}
    RUN.mkdir(parents=True, exist_ok=True); WIFI.RUN.mkdir(parents=True, exist_ok=True)
    dns = {k: WIFI.RUN / n for k, n in (("infra", "srv-infra_dnsmasq.log"), ("relay", "dsw1_relais_dhcp.log"),
                                        ("ext_dns", "srv-external_dns.log"), ("leases", "srv-infra_baux.leases"))}

    def jlog(path, **k):
        k = {"horodatage": dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds"), "t": time.time(), **k}
        with lock, path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(k, ensure_ascii=False) + "\n")
        return k

    def start(name, argv):
        p = subprocess.Popen(argv, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        procs[name] = p
        (RUN / f"{name}.proc.pid").write_text(str(p.pid))
        return p

    def stop(name):
        p = procs.pop(name, None)
        if p and p.poll() is None:
            p.send_signal(signal.SIGTERM)
            try:
                p.wait(5)
            except subprocess.TimeoutExpired:
                p.kill()

    def infra_argv(variant):
        a = WIFI.infra_command(dns["infra"], dns["leases"])
        if variant == "sans_dhcp":                     # DNS kept, DHCP removed: no range, no option, no lease file
            a = [x for x in a if not (x.startswith("--dhcp") or x == "--log-dhcp")]
        return a

    def py(host, name, *args, timeout=40):
        return run(nsx(host, sys.executable, "-B", str(RUN / name), *args), cmdlog, check=False, timeout=timeout)

    def wait_port(host, proto, port, timeout=10.0):
        end = time.time() + timeout
        while time.time() < end:
            if f":{port} " in run(nsx(host, "ss", f"-l{proto}n"), check=False).stdout:
                return True
            time.sleep(0.1)
        return False

    def gwlog():
        return [json.loads(l) for l in F["gw"].read_text(encoding="utf-8").splitlines() if l.strip()] if F["gw"].exists() else []

    def wait_closed(after, timeout=10.0):
        end = time.time() + timeout
        while time.time() < end:
            if any(e.get("evenement") == "capteur" and e.get("position") == "fermée" and IT._ts(e["horodatage"]) > after + PARK.TRAVEL_S
                   for e in gwlog()):
                return True
            time.sleep(0.1)
        return False

    def apply(steps, what, scenario):
        for s in steps:
            t = time.time()
            if "cmd" in s:
                r = run(s["cmd"], cmdlog, check=False)
                rec = {"etape": what, "scenario": scenario, "t": t, "commande": s["cmd"], "rc": r.returncode, "err": r.stderr.strip()[-300:]}
            else:
                stop(s["service"])
                time.sleep(0.3)
                start(s["service"], infra_argv(s["variant"]))
                ok = wait_port("SRV-INFRA", "u", 53)
                rec = {"etape": what, "scenario": scenario, "t": t, "service": s["service"], "variante": s["variant"],
                       "argv": infra_argv(s["variant"]), "dns_pret": ok, "dhcp_ecoute": wait_port("SRV-INFRA", "u", 67, 2.0)}
            gt["injections"].append(rec)
        save_gt()

    staff_has_lease = {"v": False}

    # ---- the usages of one window
    def payment(win, off):
        if "POS-A" in off:
            return
        before = rule_counters()["nat"]
        py("POS-A", "pay_till.py", F["till"], f"http://{ip_only(ADDR['SRV-EXTERNAL']['ip'])}:{PAY.SERVICE_PORT}/paiement",
           PAY.new_ref().replace("TX-POSA-", f"TX-POSA-{pid}{win}-"), timeout=30)
        jlog(M / "paiement" / "nat_R-EDGE.jsonl", fenetre=win, avant=before, apres=rule_counters()["nat"])

    def consult(win, off):
        py("PC-SEC", "cam_pcsec.py", F["pcsec_camera"], f"http://{ip_only(ADDR['NVR']['ip'])}:{CAM.PORT}/cameras/{CAM.CAMERA}/latest",
           CAM.CAMERA, M / "camera" / f"pc-sec_image_{win}.png", CAM.FRESHNESS_S, timeout=30)

    def parking(win, off):
        py("PC-SEC", "park_known.py", F["pcsec_parking"], RUN / "pcsec_position.json", f"{win}_avant", PARK.FRESH_S)
        t = time.time()
        py("PC-SEC", "park_cmd.py", F["pcsec_parking"], ip_only(ADDR["IOT-GW"]["ip"]), PARK.CMD_PORT, PARK.CONFIRM_TIMEOUT_S + 2)
        wait_closed(t)
        t = time.time()                                    # the local badge, at the reader of IOT-GW (no network)
        with (RUN / "lecteur_badge").open("w", encoding="utf-8") as f:
            f.write(PARK.BADGE_OK + "\n")
        wait_closed(t)
        py("PC-SEC", "park_known.py", F["pcsec_parking"], RUN / "pcsec_position.json", f"{win}_apres", PARK.FRESH_S)

    def wifi(win, off):
        def dhcp(client, script, extra=()):
            k = WIFI.CLIENTS[client]
            env = dict(os.environ, SMW_EVENTS=str(WIFI.RUN / client), SMW_RESOLV=str(IT.ETC_NETNS / k["ns"] / "resolv.conf"))
            for f in (WIFI.RUN / client).glob("*.env"):
                f.unlink()
            t0 = time.time()
            p = run(nsx(client, "busybox", "udhcpc", "-i", k["dev"], "-f", "-q", "-n", "-t", "4", "-T", "2", "-A", "1",
                        "-s", str(script), "-x", f"hostname:{client}", *extra), cmdlog, check=False, timeout=40, env=env)
            ev = [WIFI.env_parse(f.read_text()) for f in sorted((WIFI.RUN / client).glob("*.env"))]
            return {"rc": p.returncode, "t_debut": t0, "t_fin": time.time(), "evenements_udhcpc": ev,
                    "bail": next((e.get("ip") for e in ev if e.get("event") == "bound"), None)}

        def addr(client):
            k = WIFI.CLIENTS[client]
            a = json.loads(run(nsx(client, "ip", "-4", "-j", "addr", "show", "dev", k["dev"]), cmdlog).stdout or "[]")
            return [i["local"] for x in a for i in x.get("addr_info", []) if i.get("family") == "inet"]

        def dig(client, name):
            t0 = time.time()
            q = run(nsx(client, "dig", "+tries=1", "+time=3", "A", name), cmdlog, check=False)
            return {"nom": name, "rc": q.returncode, "duree_s": round(time.time() - t0, 3), **WIFI.dig_parse(q.stdout)}

        def http(client, ip, spec):
            p = py(client, "wifi_client.py", ip, spec["name"], spec["path"], spec["mark"], timeout=15)
            try:
                return json.loads(p.stdout)
            except json.JSONDecodeError:
                return {"statut": None, "erreur": "client"}

        acl0 = rule_counters()["acl"]
        k = WIFI.CLIENTS["GUEST-1"]                         # the visitor arrives: no address yet
        run(nsx("GUEST-1", "ip", "-4", "addr", "flush", "dev", k["dev"]), cmdlog, check=False)
        mac = "02:50:" + ":".join(f"{x:02x}" for x in os.urandom(4))     # a new visitor device every window
        for argv in (("down",), ("address", mac), ("up",)):
            run(nsx("GUEST-1", "ip", "link", "set", "dev", k["dev"], *argv), cmdlog, check=False)
        (IT.ETC_NETNS / k["ns"] / "resolv.conf").write_text("")
        g = {"client": "GUEST-1", "situation": "démarre sans adresse, nouvelle adresse MAC", "mac": mac,
             "dhcp": dhcp("GUEST-1", RUN / "udhcpc.sh")}
        g["adresse"] = addr("GUEST-1")
        g["dns_externe"] = dig("GUEST-1", WIFI.EXTERNAL["name"])
        g["http_externe"] = http("GUEST-1", (g["dns_externe"].get("reponses") or [WIFI.EXTERNAL["ip"]])[0], WIFI.EXTERNAL)
        g["http_intranet"] = http("GUEST-1", WIFI.INTRANET["ip"], WIFI.INTRANET)
        s = {"client": "STAFF-1"}
        if not staff_has_lease["v"]:
            s["situation"] = "premier bail"
            s["dhcp"] = dhcp("STAFF-1", RUN / "udhcpc.sh")
            staff_has_lease["v"] = bool(s["dhcp"]["bail"])
        else:
            s["situation"] = "garde son bail"
        s["adresse"] = addr("STAFF-1")
        if P.get("staff_renew") and s["situation"] == "garde son bail" and s["adresse"]:
            s["renouvellement"] = dhcp("STAFF-1", RUN / "udhcpc_journal.sh", ("-r", s["adresse"][0]))
        s["dns_intranet"] = dig("STAFF-1", WIFI.INTRANET["name"])
        s["dns_externe"] = dig("STAFF-1", WIFI.EXTERNAL["name"])
        s["http_intranet"] = http("STAFF-1", (s["dns_intranet"].get("reponses") or [WIFI.INTRANET["ip"]])[0], WIFI.INTRANET)
        s["http_externe"] = http("STAFF-1", (s["dns_externe"].get("reponses") or [WIFI.EXTERNAL["ip"]])[0], WIFI.EXTERNAL)
        jlog(F["wifi"], fenetre=win, visiteur=g, personnel=s, acl_avant=acl0, acl_apres=rule_counters()["acl"])

    def window(w):
        win, off = w["fenetre"], w.get("eteints", [])
        jlog(F["fenetres"], fenetre=win, evenement="debut")
        jlog(F["compteurs"], fenetre=win, moment="debut", interfaces=iface_counters(), regles=rule_counters())
        t0 = time.time()
        errors = []

        def guard(name, fn):
            def go():
                try:
                    fn(win, off)
                except Exception as e:
                    errors.append({"usage": name, "erreur": repr(e)})
            return go
        ths = []
        for name, fn, delay in (("wifi", wifi, 0.0), ("consultation", consult, 1.0), ("parking", parking, 1.5), ("paiement", payment, 2.0)):
            time.sleep(max(0.0, t0 + delay - time.time()))
            th = threading.Thread(target=guard(name, fn)); th.start(); ths.append(th)
        for th in ths:
            th.join(120)
        time.sleep(max(0.0, t0 + WINDOW_MIN_S - time.time()))
        jlog(F["compteurs"], fenetre=win, moment="fin", interfaces=iface_counters(), regles=rule_counters())
        jlog(F["fenetres"], fenetre=win, evenement="fin")
        return errors

    rc = 1
    try:
        for argv in IT.up_commands():
            run(argv, cmdlog)
        code = {"pay_till.py": PAY.TILL_CODE, "ext_http.py": IT.external_http_code(), "cam_nvr.py": CAM.NVR_CODE,
                "cam_camera.py": CAM.CAMERA_CODE, "cam_pcsec.py": CAM.PCSEC_CODE, "park_gw.py": PARK.CONTROLLER_CODE,
                "park_listen.py": PARK.LISTEN_CODE, "park_known.py": PARK.KNOWN_CODE, "park_cmd.py": PARK.COMMAND_CODE,
                "wifi_http.py": WIFI.HTTP_CODE, "wifi_client.py": WIFI.CLIENT_CODE, "udhcpc.sh": WIFI.UDHCPC_SCRIPT,
                # renewal test of a client that keeps its lease: record the DHCP events, never touch the interface
                "udhcpc_journal.sh": '#!/bin/sh\nf="$SMW_EVENTS/$(date +%s.%N)_$1.env"\n{ echo "event=$1"; env | grep -E \'^(ip|lease|serverid|message)=\' | sort; } > "$f"\nexit 0\n'}
        for name, src in code.items():
            (RUN / name).write_text(src)
        for s in ("udhcpc.sh", "udhcpc_journal.sh"):
            (RUN / s).chmod(0o755)
        for fifo in ("lecteur_badge", "console"):
            os.mkfifo(RUN / fifo)
        for client, k in WIFI.CLIENTS.items():
            nd = IT.ETC_NETNS / k["ns"]; nd.mkdir(parents=True, exist_ok=True); (nd / "resolv.conf").write_text("")
            (WIFI.RUN / client).mkdir(exist_ok=True)
        (M / "camera" / "nvr_stockage").mkdir()
        start("nvr", nsx("NVR", sys.executable, "-B", str(RUN / "cam_nvr.py"), F["nvr"], M / "camera" / "nvr_stockage", CAM.PORT))
        start("ext_http", nsx("SRV-EXTERNAL", sys.executable, "-B", str(RUN / "ext_http.py"), F["service"], F["ext_http"], 80,
                              "Site extérieur de test", WIFI.EXTERNAL["mark"]))
        start("app_http", nsx("SRV-APP", sys.executable, "-B", str(RUN / "wifi_http.py"), F["app_http"], 80, "Intranet SmartMall", WIFI.INTRANET["mark"]))
        start("dns_ext", WIFI.external_dns_command(dns["ext_dns"]))
        start("infra", infra_argv("normal"))
        start("relais", WIFI.relay_command(dns["relay"]))
        start("park_listen", nsx("PC-SEC", sys.executable, "-B", str(RUN / "park_listen.py"), F["pcsec_parking"], RUN / "pcsec_position.json", PARK.POS_PORT))
        start("park_gw", nsx("IOT-GW", sys.executable, "-B", str(RUN / "park_gw.py"), F["gw"], RUN / "lecteur_badge", RUN / "console", PARK.CMD_PORT,
                             ip_only(ADDR["PC-SEC"]["ip"]), PARK.POS_PORT, PARK.PERIOD_S, PARK.TRAVEL_S, PARK.HOLD_S,
                             PARK.CONFIRM_TIMEOUT_S, PARK.BADGE_OK, ip_only(ADDR["PC-SEC"]["ip"])))
        ready = {"nvr": wait_port("NVR", "t", CAM.PORT), "ext": wait_port("SRV-EXTERNAL", "t", 80), "app": wait_port("SRV-APP", "t", 80),
                 "infra": wait_port("SRV-INFRA", "u", 67), "relais": wait_port("DSW-1", "u", 67), "gw": wait_port("IOT-GW", "t", PARK.CMD_PORT),
                 "pcsec": wait_port("PC-SEC", "u", PARK.POS_PORT), "dns_ext": wait_port("SRV-EXTERNAL", "u", 53)}
        gt["services_prets"] = ready
        if not all(ready.values()):
            raise RuntimeError(f"services not ready: {ready}")
        time.sleep(2 * PARK.PERIOD_S)
        start("camera", nsx("CAM-ENTREE", sys.executable, "-B", str(RUN / "cam_camera.py"), F["camera"],
                            f"http://{ip_only(ADDR['NVR']['ip'])}:{CAM.PORT}/images/{CAM.CAMERA}", CAM.CAMERA, CAMERA_COUNT,
                            IT.IMAGE_INTERVAL_S, RUN / "camera_images"))
        time.sleep(1.0)
        gt["configuration_reference"] = config_snapshot()
        faults = {f.get("cle", f["scenario"]): f for f in P["faults"]}
        errors = []
        for w in windows_of(P):
            f = faults.get(w.get("cle", w["scenario"]))
            if w["label"] == "panne":
                apply(f["inject"], "injection", f["scenario"])
                w["eteints"] = f.get("off", [])
                time.sleep(SETTLE_S)
            elif w["label"] == "retabli":
                apply(f["restore"], "retablissement", f["scenario"])
                time.sleep(SETTLE_S)
                snap = config_snapshot()
                w["configuration_retablie"] = snap == gt["configuration_reference"]
                if not w["configuration_retablie"]:
                    w["ecarts_configuration"] = {k: [gt["configuration_reference"][k], snap[k]] for k in snap
                                                 if snap[k] != gt["configuration_reference"][k]}
            w["t_debut"] = time.time()
            errors += window(w)
            w["t_fin"] = time.time()
            gt["fenetres"].append(w)
            save_gt()
        gt["erreurs"] = errors
        rc = 0 if not errors else 1
    finally:
        for name in list(procs):
            stop(name)
        for k, f in dns.items():
            if f.exists():
                shutil.copyfile(f, M / "wifi" / f.name); (M / "wifi" / f.name).chmod(0o644)
        IT.down(cmdlog)
        gt["propre_apres"] = IT.leftovers()
        gt["commandes"] = len(cmdlog)
        save_gt()
        (out / "commandes.json").write_text(json.dumps(cmdlog, indent=1, ensure_ascii=False), encoding="utf-8")
        for p in (M / "camera" / "nvr_stockage").rglob("*.png") if (M / "camera" / "nvr_stockage").exists() else []:
            p.unlink()                                              # images: the NVR log keeps their hashes
    res = analyze(out)
    (out / "analyse.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(res["synthese"], indent=1, ensure_ascii=False))
    return rc if IT.is_clean(gt["propre_apres"]) else 1


# --------------------------------------------------------------------------------------------- analysis (pure)
def _jl(path: Path) -> list[dict]:
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()] if path.exists() else []


def load_measures(out: Path) -> dict:
    M = out / "mesures"
    w = {}
    for e in _jl(M / "fenetres.jsonl"):
        w.setdefault(e["fenetre"], {})[e["evenement"]] = e["t"]
    ts = lambda e: IT._ts(e["horodatage"])
    return {"fenetres": {k: (v.get("debut"), v.get("fin")) for k, v in w.items()},
            "till": _jl(M / "paiement" / "caisse_POS-A.jsonl"), "service": _jl(M / "paiement" / "service_SRV-EXTERNAL.jsonl"),
            "nat": _jl(M / "paiement" / "nat_R-EDGE.jsonl"), "camera": _jl(M / "camera" / "camera_CAM-ENTREE.jsonl"),
            "nvr": _jl(M / "camera" / "nvr_NVR.jsonl"), "pcsec_camera": _jl(M / "camera" / "poste_PC-SEC.jsonl"),
            "gw": _jl(M / "parking" / "iot-gw_controleur.jsonl"), "pcsec_parking": _jl(M / "parking" / "poste_PC-SEC.jsonl"),
            "wifi": _jl(M / "wifi" / "deroulement.jsonl"), "compteurs": _jl(M / "compteurs" / "compteurs.jsonl"), "ts": ts}


def _in(e, a, b, ts):
    t = ts(e)
    return a <= t <= b


def window_view(m: dict, win: str) -> dict:
    """Everything the diagnosis can read about one window, summarised per flow (measures only)."""
    a, b = m["fenetres"][win]
    ts = m["ts"]
    inw = lambda lst: [e for e in lst if _in(e, a, b, ts)]
    v = {}
    till = inw(m["till"])
    sent = [e for e in till if e.get("evenement") == "demande_envoyee"]
    conf = [e for e in till if e.get("etat") == "Paiement confirmé"]
    v["paiement"] = {"tentatives": len(sent), "confirmes": len(conf),
                     "echecs": [e.get("erreur") for e in till if e.get("evenement") == "echec"],
                     "duree_s": round(ts(conf[0]) - ts(sent[0]), 3) if conf and sent else None,
                     "requetes_vues_par_le_service": sum(1 for e in inw(m["service"]) if e.get("evenement") == "requete_recue"),
                     "nat_pos31": next(((x["apres"].get("10.20.31.0/28", 0) - x["avant"].get("10.20.31.0/28", 0)) for x in m["nat"] if x["fenetre"] == win), None)}
    cam = inw(m["camera"])
    prod = {e["sequence"]: ts(e) for e in cam if e.get("evenement") == "image_produite"}
    ok = {e["sequence"]: ts(e) for e in cam if e.get("evenement") == "image_envoyee" and e.get("accuse_conforme")}
    lat = sorted(round(ok[s] - prod[s], 3) for s in ok if s in prod)
    rec = [e for e in inw(m["nvr"]) if e.get("evenement") == "image_enregistree"]
    v["video"] = {"images_produites": len(prod), "images_accusees": len(ok),
                  "echecs_envoi": sum(1 for e in cam if e.get("evenement") == "echec_envoi"),
                  "images_enregistrees_nvr": len(rec),
                  "latence_accuse_s": {"mediane": statistics.median(lat) if lat else None, "max": lat[-1] if lat else None,
                                       "au_dela_0_15_s": sum(1 for x in lat if x > 0.15)}}
    pc = inw(m["pcsec_camera"])
    seen = [e for e in pc if e.get("evenement") == "image_consultee"]
    v["consultation"] = {"ok": bool(seen) and all(seen[0]["verification"].values()), "age_s": seen[0]["age_s"] if seen else None,
                         "echec": next((e.get("erreur") for e in pc if e.get("evenement") == "echec"), None)}
    pk = inw(m["pcsec_parking"])
    rep = sorted(ts(e) for e in pk if e.get("evenement") == "position_periodique_recue")
    gaps = [round(y - x, 2) for x, y in zip(rep, rep[1:])]
    ver = [e for e in pk if e.get("evenement") == "verification"]
    gw = inw(m["gw"])
    v["parking"] = {"commande_ok": bool(ver) and all(ver[0]["verification"].values()),
                    "commande_echec": next((e.get("erreur") for e in pk if e.get("evenement") == "echec"), None),
                    "accuse_s": next((e.get("delai_depuis_commande_s") for e in pk if e.get("evenement") == "accuse_recu"), None),
                    "rapports_periodiques_recus": len(rep), "plus_long_silence_s": max(gaps) if gaps else None,
                    "badge_local_accepte": any(e.get("evenement") == "badge_accepte" for e in gw),
                    "commandes_vues_par_iot_gw": sum(1 for e in gw if e.get("evenement") == "commande_recue")}
    wf = next((e for e in m["wifi"] if e["fenetre"] == win), None)
    if wf:
        g, s = wf["visiteur"], wf["personnel"]
        ok200 = lambda r: r.get("statut") == 200 and r.get("marqueur")
        v["wifi"] = {"visiteur_bail": g["dhcp"]["bail"], "visiteur_dhcp_s": round(g["dhcp"]["t_fin"] - g["dhcp"]["t_debut"], 2),
                     "visiteur_dns_externe": bool(g["dns_externe"].get("reponses")), "visiteur_web": bool(ok200(g["http_externe"])),
                     "visiteur_intranet_refuse": g["http_intranet"].get("statut") is None,
                     "personnel_situation": s["situation"], "personnel_adresse": s["adresse"],
                     "personnel_renouvellement": (s["renouvellement"]["bail"] is not None) if "renouvellement" in s else None,
                     "personnel_dns_interne": bool(s["dns_intranet"].get("reponses")), "personnel_dns_externe": bool(s["dns_externe"].get("reponses")),
                     "personnel_intranet": bool(ok200(s["http_intranet"])), "personnel_web": bool(ok200(s["http_externe"])),
                     "acl": {k: wf["acl_apres"].get(k, 0) - wf["acl_avant"].get(k, 0) for k in wf["acl_apres"]}}
    c = {e["moment"]: e for e in m["compteurs"] if e["fenetre"] == win}
    if "debut" in c and "fin" in c:
        d0, d1 = c["debut"]["interfaces"], c["fin"]["interfaces"]
        v["interfaces"] = {k: {x: d1[k][x] - d0[k].get(x, 0) for x in d1[k]} for k in d1 if k in d0}
        r0, r1 = c["debut"]["regles"], c["fin"]["regles"]
        v["regles"] = {"nat": {k: r1["nat"].get(k, 0) - r0["nat"].get(k, 0) for k in r1["nat"]},
                       "acl": {k: r1["acl"].get(k, 0) - r0["acl"].get(k, 0) for k in r1["acl"]}}
    v["duree_s"] = round(b - a, 2)
    return v


def flow_status(v: dict, healthy: dict | None = None) -> dict:
    """ok / ko / degrade per flow of the series, from the measures of one window (and a healthy reference)."""
    w = v.get("wifi", {})
    vid = v["video"]
    expected = max(1, int(v["duree_s"] / IT.IMAGE_INTERVAL_S) - 2)
    st = {
        "PAIEMENT:POS-A": "ok" if v["paiement"]["confirmes"] else "ko",
        "VIDEO:CAM-ENTREE": "ok" if vid["images_enregistrees_nvr"] >= 0.9 * expected and not vid["echecs_envoi"] else "ko",
        "CONSULTATION:PC-SEC": "ok" if v["consultation"]["ok"] else "ko",
        "PARKING:PC-SEC": "ok" if v["parking"]["commande_ok"] and v["parking"]["rapports_periodiques_recus"] >= 3 else "ko",
        "WIFI_VISITEURS:AP-GUEST-A:dhcp": "ok" if w.get("visiteur_bail") else "ko",
        "WIFI_VISITEURS:AP-GUEST-A:web": "ok" if w.get("visiteur_dns_externe") and w.get("visiteur_web") else "ko",
        "WIFI_PERSONNEL:dhcp-dns": "ok" if w.get("personnel_dns_interne") and w.get("personnel_dns_externe") and w.get("personnel_renouvellement") is not False else "ko",
        "WIFI_PERSONNEL:intranet": "ok" if w.get("personnel_intranet") else "ko",
        "WIFI_PERSONNEL:web": "ok" if w.get("personnel_web") else "ko",
    }
    if healthy:            # degraded: still working, but clearly slower than the healthy window
        lat, lat0 = vid["latence_accuse_s"], healthy["video"]["latence_accuse_s"]
        if st["VIDEO:CAM-ENTREE"] == "ok" and lat["au_dela_0_15_s"] > max(2, 3 * lat0["au_dela_0_15_s"]):
            st["VIDEO:CAM-ENTREE"] = "degrade"
    return st


def silent_interfaces(v: dict, healthy: dict) -> list[str]:
    """Interfaces that carried traffic in the healthy window and carry none in this one (G2 only)."""
    out = []
    for k, d in v.get("interfaces", {}).items():
        h = healthy.get("interfaces", {}).get(k)
        if h and (h["rx_packets"] + h["tx_packets"]) > 5 and d["rx_packets"] + d["tx_packets"] == 0:
            out.append(k)
    return sorted(out)


def compatible(observed_ko: set, cat: dict, degraded: bool = False) -> list[str]:
    """VM-testable catalogue scenarios whose predicted affected flows equal the observed ones."""
    out = []
    for s in cat["scenarios"]:
        if not s["testable_vm"]:
            continue
        fam = s["verite_terrain"]["famille"]
        if degraded != (fam in ("DELAI", "PERTE", "DEBIT")):
            continue
        if flows_of(s["usages_touches"]["vm"]) == observed_ko:
            out.append(s["id"])
    return sorted(out)


def analyze(out: Path, cat: dict | None = None) -> dict:
    cat = cat or catalog()
    gt = json.loads((out / "verite_terrain.json").read_text(encoding="utf-8"))
    m = load_measures(out)
    views = {w["fenetre"]: window_view(m, w["fenetre"]) for w in gt["fenetres"] if w["fenetre"] in m["fenetres"]}
    label = {w["fenetre"]: w for w in gt["fenetres"]}
    healthy = views.get("w01")
    status = {k: flow_status(v, healthy) for k, v in views.items()}
    pred = {p["scenario"]: p for p in gt["prediction"]["pannes"]}
    res = {"pilote": gt["pilote"], "fenetres": {}, "pannes": [], "synthese": {}}
    for k, v in views.items():
        res["fenetres"][k] = {"etiquette": label[k]["label"], "scenario": label[k]["scenario"], "flux": status[k], "mesures": v,
                              "interfaces_muettes": silent_interfaces(v, healthy) if healthy and k != "w01" else []}
    for f0 in spec(gt["pilote"])["faults"]:
        scen, key = f0["scenario"], f0.get("cle", f0["scenario"])
        ws = [w for w in gt["fenetres"] if w.get("cle", w["scenario"]) == key]
        pairs = [(a["fenetre"], b["fenetre"]) for a, b in zip(ws, ws[1:]) if a["label"] == "panne" and b["label"] == "retabli"]
        per = []
        for pw, rw in pairs:
            before = _previous_ok(gt, pw)
            ko = {f for f, s in status[pw].items() if s == "ko" and status[before][f] == "ok"}
            deg = {f for f, s in status[pw].items() if s == "degrade"}
            per.append({"panne": pw, "retabli": rw, "reference": before, "flux_touches": sorted(ko | deg), "flux_degrades": sorted(deg),
                        "flux_preserves": sorted(f for f, s in status[pw].items() if s == "ok"),
                        "retour_normal": all(s == "ok" for s in status[rw].values()),
                        "configuration_retablie": label[rw].get("configuration_retablie"),
                        "detectee": bool(ko or deg)})
        p = pred[scen]
        touched = set(per[0]["flux_touches"]) if per else set()
        degraded_only = bool(per) and set(per[0]["flux_degrades"]) == touched and touched
        comp = compatible(touched, cat, degraded=bool(degraded_only)) if touched else []
        res["pannes"].append({"scenario": key, "fenetres": per, "prevu_touches": p["flux_touches_prevus"],
                              "observe_touches": sorted(touched), "conforme_au_catalogue": sorted(touched) == p["flux_touches_prevus"],
                              "causes_compatibles_par_les_usages": comp, "nombre_causes_compatibles": len(comp)})
    res["synthese"] = {p["scenario"]: {"observe": p["observe_touches"], "prevu": p["prevu_touches"],
                                       "conforme": p["conforme_au_catalogue"], "detectee": any(x["detectee"] for x in p["fenetres"]),
                                       "retour_normal": all(x["retour_normal"] for x in p["fenetres"]),
                                       "configuration_retablie": all(x["configuration_retablie"] for x in p["fenetres"]),
                                       "causes_compatibles": p["nombre_causes_compatibles"]} for p in res["pannes"]}
    res["synthese"]["sain_w01"] = status.get("w01")
    res["synthese"]["propre_apres"] = not any(gt.get("propre_apres", {}).values()) if gt.get("propre_apres") else None
    return res


FLOW_LABEL = {"PAIEMENT:POS-A": "paiement", "VIDEO:CAM-ENTREE": "enregistrement vidéo", "CONSULTATION:PC-SEC": "consultation vidéo",
              "PARKING:PC-SEC": "parking (commande et rapports)", "WIFI_VISITEURS:AP-GUEST-A:dhcp": "Wi-Fi visiteur : bail",
              "WIFI_VISITEURS:AP-GUEST-A:web": "Wi-Fi visiteur : DNS et Web", "WIFI_PERSONNEL:dhcp-dns": "Wi-Fi personnel : DNS (et renouvellement)",
              "WIFI_PERSONNEL:intranet": "Wi-Fi personnel : intranet", "WIFI_PERSONNEL:web": "Wi-Fi personnel : Web"}


def symptoms(ref: dict, v: dict) -> list[str]:
    """Measured differences between a reference window and a fault window (measures only)."""
    out = []
    p0, p = ref["paiement"], v["paiement"]
    if p["confirmes"] < p0["confirmes"] or p["tentatives"] < p0["tentatives"]:
        out.append(f"paiement : {p['confirmes']} confirmé sur {p['tentatives']} tentative(s)"
                   + (f", erreur {p['echecs'][0]}" if p["echecs"] else "")
                   + f" ; requêtes reçues par le service {p['requetes_vues_par_le_service']} ; compteur NAT du VLAN 31 +{p['nat_pos31'] or 0}")
    c0, c = ref["video"], v["video"]
    if c["images_enregistrees_nvr"] < 0.9 * c0["images_enregistrees_nvr"] or c["echecs_envoi"]:
        out.append(f"vidéo : {c['images_enregistrees_nvr']} images enregistrées par le NVR sur {c['images_produites']} produites, "
                   f"{c['echecs_envoi']} échecs d'envoi")
    if c["latence_accuse_s"]["au_dela_0_15_s"] > c0["latence_accuse_s"]["au_dela_0_15_s"]:
        out.append(f"vidéo : {c['latence_accuse_s']['au_dela_0_15_s']} accusés au-delà de 0,15 s (référence "
                   f"{c0['latence_accuse_s']['au_dela_0_15_s']}), maximum {c['latence_accuse_s']['max']} s")
    if not v["consultation"]["ok"] and ref["consultation"]["ok"]:
        out.append(f"consultation : aucune image ({v['consultation']['echec']})")
    k0, k = ref["parking"], v["parking"]
    if not k["commande_ok"] and k0["commande_ok"]:
        out.append(f"parking : commande non confirmée ({k['commande_echec']}), commandes reçues par IOT-GW {k['commandes_vues_par_iot_gw']}")
    if k["rapports_periodiques_recus"] < k0["rapports_periodiques_recus"] - 1:
        out.append(f"parking : {k['rapports_periodiques_recus']} rapports de position reçus (référence {k0['rapports_periodiques_recus']})")
    if not k["badge_local_accepte"]:
        out.append("parking : badge local non accepté")
    w0, w = ref.get("wifi", {}), v.get("wifi", {})
    for key, txt in (("visiteur_bail", "visiteur : pas de bail"), ("visiteur_web", "visiteur : pas de Web"),
                     ("personnel_dns_interne", "personnel : DNS interne en échec"), ("personnel_intranet", "personnel : intranet en échec"),
                     ("personnel_web", "personnel : Web en échec")):
        if w0.get(key) and not w.get(key):
            out.append(txt)
    if w.get("personnel_renouvellement") is False:
        out.append("personnel : renouvellement du bail refusé ou sans réponse")
    if w and not w.get("visiteur_intranet_refuse"):
        out.append("visiteur : intranet accessible (règle d'accès contournée)")
    if w.get("visiteur_bail") and w0.get("visiteur_dhcp_s") and w["visiteur_dhcp_s"] > 2 * w0["visiteur_dhcp_s"] + 1:
        out.append(f"visiteur : bail obtenu en {w['visiteur_dhcp_s']} s (référence {w0['visiteur_dhcp_s']} s)")
    return out


def report_md(results: dict) -> str:
    """One table per pilot, from the analyses of a batch (pilot id -> analyse.json content)."""
    L = []
    for pid in sorted(results):
        r = results[pid]
        L += [f"### {pid} — {PILOTS[pid]['titre']}", ""]
        for p in r["pannes"]:
            f = p["fenetres"][0]
            fw, ref = r["fenetres"][f["panne"]], r["fenetres"][f["reference"]]
            sym = symptoms(ref["mesures"], fw["mesures"])
            L += [f"| `{p['scenario']}` | |", "|---|---|",
                  f"| Usages touchés (observés) | {', '.join(FLOW_LABEL[x] for x in p['observe_touches']) or 'aucun'} |",
                  f"| Usages touchés (prévus par le catalogue) | {', '.join(FLOW_LABEL[x] for x in p['prevu_touches']) or 'aucun'} |",
                  f"| Usages préservés | {', '.join(FLOW_LABEL[x] for x in f['flux_preserves'])} |",
                  f"| Symptômes mesurés (fenêtre {f['panne']} contre {f['reference']}) | {'<br>'.join(sym) or 'aucun'} |",
                  f"| Interfaces muettes (compteurs G2) | {', '.join(fw['interfaces_muettes']) or 'aucune'} |",
                  f"| Causes compatibles avec les usages touchés | {len(p['causes_compatibles_par_les_usages'])} : {', '.join(p['causes_compatibles_par_les_usages']) or '—'} |",
                  f"| Après rétablissement | {'retour au fonctionnement normal' if all(x['retour_normal'] for x in p['fenetres']) else 'pas de retour complet'} ; "
                  f"configuration {'identique à la référence' if all(x['configuration_retablie'] for x in p['fenetres']) else 'différente'} |",
                  f"| Détectée | {'oui' if any(x['detectee'] for x in p['fenetres']) else 'non'} |", ""]
    return "\n".join(L)


def _previous_ok(gt: dict, pw: str) -> str:
    """The window just before a fault window (healthy or restored): the reference of that fault."""
    ids = [w["fenetre"] for w in gt["fenetres"]]
    return ids[ids.index(pw) - 1]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("action", choices=["plan", "pilot", "analyze", "down"])
    ap.add_argument("pilote", nargs="?")
    ap.add_argument("--out", type=Path)
    a = ap.parse_args(argv)
    if a.action == "plan":
        print(json.dumps(plan(), indent=1, ensure_ascii=False)); return 0
    if a.action == "down":
        IT.down(); return 0 if IT.is_clean(IT.leftovers()) else 1
    if a.action == "analyze":
        out = Path(a.pilote)
        r = analyze(out); (out / "analyse.json").write_text(json.dumps(r, indent=1, ensure_ascii=False), encoding="utf-8")
        print(json.dumps(r["synthese"], indent=1, ensure_ascii=False)); return 0
    return pilot(a.pilote, a.out or Path(f"/tmp/smi_pilot_{a.pilote}"))


if __name__ == "__main__":
    sys.exit(main())
