#!/usr/bin/env python3
"""SmartMall Enterprise, phase 4.4: the inputs of the future diagnostic model, and the verdicts they allow.

From the evidence of a pilot (scripts/enterprise_fault_pilots.py), this module builds two separate things:

    entrees   one record per window, the only thing a model may read. Fixed format, the same in healthy and
              fault windows. No pilot name, no injector marker, no launcher event, no label, no window order.
    verite    one record per window, ground truth: scenario, intensity, label. Never joined to the inputs
              except by the evaluation.

Availability during a fault follows a collection model (INPUT_SPEC, COLLECTOR). It is applied here, on the
emulator side, because the VM pilots collected every log locally; in phase 5 the logs travel over the
emulated network and the model is replaced by what actually arrives.

The verdicts use the inputs, the catalogue and the topology only:
    detect()     is the window abnormal?
    localize()   which VM-testable scenarios of the catalogue remain compatible?

    python scripts/enterprise_diagnostic_inputs.py evaluate data/validation/enterprise_fault_pilots/<run>
    python scripts/enterprise_diagnostic_inputs.py spec
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import importlib.util
import json
import re
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent


def _load(name: str, file: str):
    spec = importlib.util.spec_from_file_location(name, HERE / file)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


FP = _load("pilots_for_inputs", "enterprise_fault_pilots.py")
IT = FP.IT

# --------------------------------------------------------------------------------------------------------
# 1. The inputs. Class of source:
#   A  network equipment (switches, AP bridges, DSW-1, R-EDGE), read out of band: unavailable only when the
#      equipment itself is off (hypothesis H-OOB; with in-band management it would also be lost behind a cut)
#   B  server logs (SRV-INFRA, SRV-APP, NVR): reach the collector through the network
#   C  usage probes on end devices (tills, camera, PC-SEC, IOT-GW, Wi-Fi clients): reach the collector through
#      the network; nothing is read from a device that cannot reach it during the window
COLLECTOR = "SW-SRV"          # the collector sits in the server zone (VLAN 60)
INPUT_SPEC = {
    "U-PAY": ("C", "POS-A", "journal de la caisse : transactions tentées, confirmées, forme et délai de l'échec"),
    "U-VID": ("C", "CAM-ENTREE", "journal de la caméra : images produites, accusées, échecs d'envoi, délais des accusés"),
    "S-NVR": ("B", "NVR", "journal du NVR : images enregistrées"),
    "U-CONS": ("C", "PC-SEC", "consultation de la dernière image : réussite, âge, forme et délai de l'échec"),
    "U-PARK-CMD": ("C", "PC-SEC", "commande de la barrière : accusé et confirmation, forme et délai de l'échec"),
    "U-PARK-RAP": ("C", "PC-SEC", "rapports de position reçus (sens 70 vers 81) et plus long silence"),
    "S-IOTGW": ("C", "IOT-GW", "journal du contrôleur : commandes reçues, badge local accepté"),
    "U-WIFI-V": ("C", "GUEST-1", "visiteur qui arrive : bail, durée du bail, DNS, Web, intranet refusé"),
    "U-WIFI-P": ("C", "STAFF-1", "personnel : adresse, renouvellement si tenté, DNS interne et externe, intranet, Web"),
    "S-DHCP": ("B", "SRV-INFRA", "journal de SRV-INFRA : requêtes et réponses DHCP, requêtes DNS"),
    "S-INTRANET": ("B", "SRV-APP", "journal du serveur intranet : requêtes servies"),
    "S-RELAIS": ("A", "DSW-1", "journal du relais DHCP de DSW-1 : requêtes relayées par VLAN"),
    "CNT-IF": ("A", "*", "compteurs G2 des interfaces des équipements réseau : paquets, octets, erreurs reçus et émis"),
    "CNT-NAT": ("A", "R-EDGE", "paquets traduits par classe de trafic (liste fixe NAT_CLASSES)"),
    "CNT-ACL": ("A", "DSW-1", "paquets comptés par règle d'accès de la référence (liste fixe ACL_RULES)"),
}
# What never enters the inputs (checked on every record by sanitized()).
REMOVED = {
    "launcher": "bornes des fenêtres sous forme d'événements, ordre et numéro des fenêtres, situation des clients Wi-Fi, "
                "adresse MAC tirée par le lanceur, instantanés NAT pris autour du paiement, tentative de renouvellement "
                "du bail (lancée dans un seul pilote)",
    "injector": "lignes de démarrage et d'arrêt des services (redémarrage de dnsmasq), règles ajoutées par l'injection, "
                "règles absentes (la classe reste, à 0), état administratif, porteuse, files tc (G3)",
    "pilot": "référence de transaction qui contient le pilote et la fenêtre, nom des pilotes, étiquettes",
    "outside": "journaux de SRV-EXTERNAL et du DNS extérieur (hors du réseau exploité), compteurs des hôtes et de R-ISP",
}
FORBIDDEN = re.compile(r"PILOTE|(?-i:\bP[1-8]\b|P7-[A-C])|scenario|label|etiquette|SIGTERM|started|exiting|situation|"
                       r"TX-POSA|retabli|panne|sain|F-[A-Z]+-", re.I)
NAT_CLASSES = ["10.20.31.0/28", "10.20.32.0/28", "10.20.50.0/24", "10.20.55.0/27", "10.20.60.11"]
ACL_RULES = ["GUEST-05-permit-dhcp-srv-infra", "GUEST-10-deny-reseaux-internes", "GUEST-20-permit-exterieur",
             "STAFF-05-permit-dhcp-srv-infra", "STAFF-10-permit-dns-srv-infra-udp", "STAFF-11-permit-dns-srv-infra-tcp",
             "STAFF-20-permit-intranet-srv-app", "STAFF-30-deny-autres-internes", "STAFF-40-permit-web-exterieur"]
FAST_FAIL_S = 0.5             # an error within this delay is a refusal (ICMP or RST), not a timeout or ARP failure


# --------------------------------------------------------------------------------------------------------
# 2. The VM topology, from the integrated trial: nodes, cables, owners of every interface, VLAN of every node.
def _node_of(where) -> str:
    kind, name = where[0], where[1]
    inv = {v: k for k, v in (IT.NS if kind == "ns" else IT.BR).items()}
    return inv[name]


class VM:
    def __init__(self):
        self.owner, self.cable_if, self.cables = {}, {}, {}
        for a, wa, b, wb, cable in IT.VETH:
            na, nb = _node_of(wa), _node_of(wb)
            self.owner[a], self.owner[b] = na, nb
            if cable == "EXT":
                continue
            key = cable or (f"SVI {a.removeprefix('d1-svi')}" if a.startswith("d1-svi") else f"RADIO {na}")
            self.cables[key] = (na, nb)
            self.cable_if[key] = [a, b]
        self.network = set(IT.BR) | {"DSW-1", "R-EDGE"}
        self.vlan = _vlans()
        self.measured = {i for i, n in self.owner.items() if n in self.network and not i.startswith("isp-")}

    def between(self, x: str, y: str) -> str | None:
        return next((c for c, ends in self.cables.items() if set(ends) == {x, y}), None)

    def path_cables(self, nodes: list[str]) -> list[str]:
        """Cables of a node path, with the SVIs crossed where DSW-1 routes between VLANs or towards R-EDGE."""
        out = []
        for i, (x, y) in enumerate(zip(nodes, nodes[1:])):
            c = self.between(x, y)
            if c:
                out.append(c)
            if y == "DSW-1" and i + 2 < len(nodes):
                src, dst = self.vlan.get(nodes[0]), self.vlan.get(nodes[-1])
                if nodes[-1] == "R-EDGE" or (src and dst and src != dst):
                    out += [f"SVI {v}" for v in (src, dst) if v and f"SVI {v}" in self.cables]
        return out


def _vlans() -> dict:
    fc = _load("fc_for_inputs", "build_fault_catalog.py")
    v = dict(fc.VLAN)
    v.update({"GUEST-1": 50, "STAFF-1": 55, "AP-GUEST-A": 50, "AP-STAFF": 55})
    return v


def flows(vm: VM, cat: dict) -> dict:
    """VM flows: id -> nodes from the initiator. The Wi-Fi client is put in front of its AP; the parking reports
    (IOT-GW to PC-SEC) are a flow of their own."""
    out = {}
    for u in cat["usages"].values():
        for f in u["flux"]:
            if f["dans_la_vm"]:
                p = list(f["chemin"])
                if p[0] == "AP-GUEST-A":
                    p = ["GUEST-1"] + p
                if p[0] == "AP-STAFF":
                    p = ["STAFF-1"] + p
                out[f["id"]] = p
    out["PARKING:rapports"] = list(reversed(out["PARKING:PC-SEC"]))
    return out


# --------------------------------------------------------------------------------------------------------
# 3. The effect of a scenario on the VM, from its ground-truth fields (used for availability and predictions).
def _effect(s: dict | None) -> dict:
    if not s:
        return {"famille": None, "cible": None, "objet": None}
    vt = s["verite_terrain"]
    return {"famille": vt["famille"], "cible": vt["cible"], "objet": vt["objet"]}


def broken(vm: VM, e: dict, nodes: list[str]) -> int | None:
    """Index (in the node path) where the scenario stops traffic of a host of this path, or None."""
    fam, t, obj = e["famille"], e["cible"], e["objet"]
    if fam not in ("COUPURE", "EXTINCTION", "TROU_NOIR", "VLAN_TRUNK", "SVI"):
        return None
    for i, n in enumerate(nodes):
        if fam in ("EXTINCTION", "TROU_NOIR") and n == t:
            return i
        if i + 1 < len(nodes):
            c = vm.between(n, nodes[i + 1])
            if c == t and (fam == "COUPURE" or (fam == "VLAN_TRUNK" and vm.vlan.get(nodes[0]) == int(obj.split()[-1]))):
                return i + 0.5
        if fam == "SVI" and n == "DSW-1" and f"SVI {obj.split()[-1]}" in vm.path_cables(nodes):
            return i
    return None


def reaches_collector(vm: VM, e: dict, node: str) -> bool:
    """Can a log of this node reach the collector during the window (sources of class B and C)?"""
    if e["famille"] in ("EXTINCTION",) and e["cible"] == node:
        return False
    if node in ("GUEST-1",) and (e["famille"], e["objet"]) in (("SERVICE", "DHCP"), ("SERVICE", "relais DHCP"),
                                                             ("ACL", "ACL visiteurs, DHCP")):
        return False                       # the visitor arrives without an address and gets none
    acc = {"GUEST-1": ["GUEST-1", "AP-GUEST-A", "SW-WIFI"], "STAFF-1": ["STAFF-1", "AP-STAFF", "SW-ADM"]}.get(node)
    if not acc:
        sw = next((b for c, (a, b) in vm.cables.items() if a == node and c.startswith("ACC-")), None)
        acc = [node, sw]
    path = acc if acc[-1] == COLLECTOR else acc + ["DSW-1", COLLECTOR]
    if broken(vm, e, path) is not None:
        return False
    if e["famille"] == "SVI" and acc[-1] != COLLECTOR and int(e["objet"].split()[-1]) in (vm.vlan.get(node), 60):
        return False
    return True


def availability(vm: VM, e: dict) -> dict:
    """Source -> available, under the collection model."""
    out = {}
    for k, (cls, owner, _) in INPUT_SPEC.items():
        if cls == "A":
            out[k] = not (e["famille"] == "EXTINCTION" and e["cible"] in ({owner} if owner != "*" else set()))
        else:
            out[k] = reaches_collector(vm, e, owner)
    return out


# --------------------------------------------------------------------------------------------------------
# 4. Building the records.
def _ts(s: str) -> float:
    return dt.datetime.fromisoformat(s).timestamp()


def _syslog_t(line: str, year: int) -> float | None:
    m = re.match(r"(\w{3})\s+(\d+) (\d\d:\d\d:\d\d) ", line)
    if not m:
        return None
    return dt.datetime.strptime(f"{year} {m.group(1)} {m.group(2)} {m.group(3)}", "%Y %b %d %H:%M:%S").replace(
        tzinfo=dt.timezone.utc).timestamp()


def _form(err: str | None, delay: float | None) -> str | None:
    if not err:
        return None
    if delay is not None and delay < FAST_FAIL_S:
        return "refus_immediat"
    if "timed out" in err or "Timeout" in err:
        return "delai"
    if "113" in err or "No route" in err:
        return "injoignable"
    if "111" in err or "refused" in err:
        return "refus"
    return "autre"


def _attempts(events: list, start: str, ok: callable) -> dict:
    """Attempts, successes, and the form and delay of the first failure, from an end-device journal."""
    t0, n, good, fail = None, 0, 0, None
    for e in events:
        if e.get("evenement") == start:
            t0, n = _ts(e["horodatage"]), n + 1
        if ok(e):
            good += 1
        if e.get("evenement") == "echec" and fail is None:
            d = round(_ts(e["horodatage"]) - t0, 3) if t0 else None
            fail = {"forme": _form(e.get("erreur"), d), "delai_s": d}
    return {"tentatives": n, "reussies": good, "echec_forme": fail and fail["forme"], "echec_delai_s": fail and fail["delai_s"]}


def window_inputs(run: Path, win: str, vm: VM, avail: dict, m: dict) -> dict:
    """The input record of one window (measures only, plus the availability mask)."""
    a, b = m["fenetres"][win]
    ts = m["ts"]
    inw = lambda lst: [e for e in lst if a <= ts(e) <= b]
    v = FP.window_view(m, win)
    M = run / "mesures"
    rec = {"essai": hashlib.sha1(f"{run.parent.name}/{run.name}".encode()).hexdigest()[:12],
           "fenetre": hashlib.sha1(f"{run.parent.name}/{run.name}:{win}".encode()).hexdigest()[:12],
           "duree_s": v["duree_s"], "disponible": avail, "mesures": {}}
    R = rec["mesures"]
    nil = lambda k, x: x if avail[k] else None
    till = inw(m["till"])
    R["U-PAY"] = nil("U-PAY", _attempts(till, "demande_envoyee", lambda e: e.get("etat") == "Paiement confirmé"))
    vid = v["video"]
    lat = sorted(_ack_delays(inw(m["camera"]), ts))
    R["U-VID"] = nil("U-VID", {"images_produites": vid["images_produites"], "images_accusees": vid["images_accusees"],
                               "echecs_envoi": vid["echecs_envoi"], "accuse_median_s": statistics.median(lat) if lat else None,
                               "accuse_max_s": lat[-1] if lat else None, "accuses_au_dela_0_15_s": sum(x > 0.15 for x in lat),
                               "accuses_au_dela_0_5_s": sum(x > 0.5 for x in lat)})
    R["S-NVR"] = nil("S-NVR", {"images_enregistrees": vid["images_enregistrees_nvr"]})
    pc = inw(m["pcsec_camera"])
    c = _attempts(pc, "demande_derniere_image", lambda e: e.get("evenement") == "image_consultee" and all(e["verification"].values()))
    c["age_s"] = v["consultation"]["age_s"]
    R["U-CONS"] = nil("U-CONS", c)
    pk = inw(m["pcsec_parking"])
    R["U-PARK-CMD"] = nil("U-PARK-CMD", _attempts(pk, "commande_envoyee",
                                                  lambda e: e.get("evenement") == "verification" and all(e["verification"].values())))
    R["U-PARK-RAP"] = nil("U-PARK-RAP", {"rapports_recus": v["parking"]["rapports_periodiques_recus"],
                                         "plus_long_silence_s": v["parking"]["plus_long_silence_s"]})
    R["S-IOTGW"] = nil("S-IOTGW", {"commandes_recues": v["parking"]["commandes_vues_par_iot_gw"],
                                   "badge_local_accepte": v["parking"]["badge_local_accepte"]})
    w = v.get("wifi", {})
    R["U-WIFI-V"] = nil("U-WIFI-V", {"bail": bool(w.get("visiteur_bail")), "bail_s": w.get("visiteur_dhcp_s"),
                                     "dns": w.get("visiteur_dns_externe"), "web": w.get("visiteur_web"),
                                     "intranet_refuse": w.get("visiteur_intranet_refuse")})
    # the renewal attempt ran in one pilot only (P5): a launcher choice, not a usage of every window. Masked here;
    # phase 5 makes it part of the traffic profile of every window.
    R["U-WIFI-P"] = nil("U-WIFI-P", {"adresse": bool(w.get("personnel_adresse")), "renouvellement": None,
                                     "dns_interne": w.get("personnel_dns_interne"), "dns_externe": w.get("personnel_dns_externe"),
                                     "intranet": w.get("personnel_intranet"), "web": w.get("personnel_web")})
    year = dt.datetime.fromtimestamp(a, dt.timezone.utc).year
    lines = lambda f: [(t, l) for l in (M / "wifi" / f).read_text(encoding="utf-8", errors="replace").splitlines()
                       if (t := _syslog_t(l, year)) is not None and a - 1 <= t <= b] if (M / "wifi" / f).exists() else []
    srv = lines("srv-infra_dnsmasq.log")
    R["S-DHCP"] = nil("S-DHCP", {"dhcp_requetes": sum(bool(re.search(r"DHCP(DISCOVER|REQUEST)\(", l)) for _, l in srv),
                                 "dhcp_reponses": sum(bool(re.search(r"DHCP(OFFER|ACK|NAK)\(", l)) for _, l in srv),
                                 "dns_requetes": sum("query[" in l for _, l in srv),
                                 "dns_reponses": sum(bool(re.search(r"\b(reply|config|forwarded)\b", l)) for _, l in srv)})
    rel = lines("dsw1_relais_dhcp.log")
    R["S-RELAIS"] = nil("S-RELAIS", {f"relayees_vlan_{vl}": sum(f"relay at 10.20.{vl}.2 " in l for _, l in rel) for vl in (50, 55)})
    app = inw(m.get("app_http", [])) if "app_http" in m else _jl_in(M / "wifi" / "srv-app_http.jsonl", a, b)
    R["S-INTRANET"] = nil("S-INTRANET", {"requetes": len(app)})
    ifs = v.get("interfaces", {})
    R["CNT-IF"] = {i: (ifs[i] if avail_if(vm, i, avail) else None) for i in sorted(vm.measured) if i in ifs}
    rules = v.get("regles", {"nat": {}, "acl": {}})
    read = bool(rules.get("nat")) or bool(rules.get("acl"))
    R["CNT-NAT"] = {k: ({"paquets": rules["nat"].get(k, 0), "disponible": True} if avail["CNT-NAT"] and read
                        else {"paquets": None, "disponible": False}) for k in NAT_CLASSES}
    R["CNT-ACL"] = {k: ({"paquets": rules["acl"].get(k, 0), "disponible": True} if avail["CNT-ACL"] and read
                        else {"paquets": None, "disponible": False}) for k in ACL_RULES}
    return rec


def avail_if(vm: VM, iface: str, avail: dict) -> bool:
    return avail.get(f"EQ:{vm.owner[iface]}", True)


def _jl_in(p: Path, a: float, b: float) -> list:
    return [e for e in FP._jl(p) if a <= _ts(e["horodatage"]) <= b]


def _ack_delays(cam: list, ts) -> list:
    prod = {e["sequence"]: ts(e) for e in cam if e.get("evenement") == "image_produite"}
    return [round(ts(e) - prod[e["sequence"]], 3) for e in cam
            if e.get("evenement") == "image_envoyee" and e.get("accuse_conforme") and e["sequence"] in prod]


def sanitized(rec: dict) -> list[str]:
    """Forbidden strings left in an input record (must be empty)."""
    return sorted(set(FORBIDDEN.findall(json.dumps(rec, ensure_ascii=False))))


def build(run: Path, cat: dict, vm: VM | None = None) -> tuple[list, list]:
    """(entrees, verite) of one pilot folder."""
    vm = vm or VM()
    gt = json.loads((run / "verite_terrain.json").read_text(encoding="utf-8"))
    by = {s["id"]: s for s in cat["scenarios"]}
    m = FP.load_measures(run)
    ins, truth = [], []
    for w in gt["fenetres"]:
        if w["fenetre"] not in m["fenetres"]:
            continue
        s = by.get(w["scenario"]) if w["label"] == "panne" else None
        e = _effect(s)
        avail = availability(vm, e)
        if e["famille"] == "EXTINCTION" and e["cible"] in vm.network:
            avail[f"EQ:{e['cible']}"] = False
        rec = window_inputs(run, w["fenetre"], vm, avail, m)
        ins.append(rec)
        truth.append({"essai": rec["essai"], "fenetre": rec["fenetre"], "pilote": gt["pilote"], "fenetre_du_pilote": w["fenetre"],
                      "etiquette": w["label"], "scenario": w["scenario"] if w["label"] == "panne" else None,
                      "parametre": w.get("parametre"), "cle": w.get("cle", w["scenario"])})
    return ins, truth


# --------------------------------------------------------------------------------------------------------
# 5. Observed features (inputs only) and detection.
def baseline(records: list) -> set:
    """Cables active (> 5 packets on a measured end) in every given window: the healthy reference."""
    vm = VM()
    act = None
    for r in records:
        ifs = r["mesures"]["CNT-IF"]
        now = {c for c, ii in vm.cable_if.items()
               if any(ifs.get(i) and ifs[i]["rx_packets"] + ifs[i]["tx_packets"] > 5 for i in ii if i in vm.measured)}
        act = now if act is None else act & now
    return act or set()


def observe(rec: dict, base: set, vm: VM, late_s: float = 0.5, late_n: int = 1) -> dict:
    R = rec["mesures"]
    ifs = R["CNT-IF"]
    o = {"indisponibles": sorted(k for k, ok in rec["disponible"].items() if not ok and not k.startswith("EQ:")),
         "equipements_muets": sorted(n for n in vm.network if any(vm.owner[i] == n and ifs.get(i, 0) is None for i in ifs))}
    muted = set()
    for c in base:
        meas = [ifs[i] for i in vm.cable_if[c] if i in vm.measured and ifs.get(i) is not None]
        if meas and all(x["rx_packets"] + x["tx_packets"] == 0 for x in meas):
            muted.add(c)
    o["liens_muets"] = sorted(muted)
    bh = []
    for n in vm.network - {"R-EDGE"}:
        ports = [ifs[i] for i in ifs if vm.owner[i] == n and ifs[i] is not None and not i.startswith("d1-svi")]
        if ports and sum(p["tx_packets"] for p in ports) == 0 and sum(p["rx_packets"] for p in ports) > 0:
            bh.append(n)
    o["entrees_sans_sortie"] = sorted(bh)
    o["svi_recoit"] = {int(c.split()[1]): (ifs.get(f"d1-svi{c.split()[1]}") or {}).get("rx_packets", 0) > 0
                       for c in vm.cables if c.startswith("SVI ")}
    o["nat_nul"] = sorted(k for k, x in R["CNT-NAT"].items() if x["disponible"] and x["paquets"] == 0)
    st = {}
    pay = R["U-PAY"]
    st["PAIEMENT:POS-A"] = None if pay is None or not pay["tentatives"] else ("ok" if pay["reussies"] >= pay["tentatives"] else "ko")
    vid, nvr = R["U-VID"], R["S-NVR"]
    if vid is None:
        st["VIDEO:CAM-ENTREE"] = None
    elif vid["echecs_envoi"] or (nvr and vid["images_produites"] and nvr["images_enregistrees"] < 0.8 * vid["images_produites"]):
        st["VIDEO:CAM-ENTREE"] = "ko"
    else:
        n_late = vid["accuses_au_dela_0_5_s"] if late_s == 0.5 else vid["accuses_au_dela_0_15_s"]
        st["VIDEO:CAM-ENTREE"] = "degrade" if n_late >= late_n else "ok"
    cons = R["U-CONS"]
    st["CONSULTATION:PC-SEC"] = None if cons is None else ("ok" if cons["reussies"] else "ko")
    cmd, rap = R["U-PARK-CMD"], R["U-PARK-RAP"]
    st["PARKING:commande"] = None if cmd is None else ("ok" if cmd["reussies"] else "ko")
    st["PARKING:rapports"] = None if rap is None else ("ok" if rap["rapports_recus"] >= 3 else "ko")
    st["PARKING:PC-SEC"] = None if cmd is None and rap is None else (
        "ko" if "ko" in (st["PARKING:commande"], st["PARKING:rapports"]) else "ok")
    g = R["U-WIFI-V"]
    st["WIFI_VISITEURS:AP-GUEST-A:dhcp"] = None if g is None else ("ok" if g["bail"] else "ko")
    st["WIFI_VISITEURS:AP-GUEST-A:web"] = None if g is None else ("ok" if g["dns"] and g["web"] else "ko")
    p = R["U-WIFI-P"]
    # a client that keeps its lease exercises DHCP only when it renews: without a renewal, only DNS is observed
    st["WIFI_PERSONNEL:dhcp-dns"] = None if p is None else (
        "ko" if not (p["dns_interne"] and p["dns_externe"]) or p["renouvellement"] is False else
        "ok" if p["renouvellement"] else None)
    st["WIFI_PERSONNEL:intranet"] = None if p is None else ("ok" if p["intranet"] else "ko")
    st["WIFI_PERSONNEL:web"] = None if p is None else ("ok" if p["web"] else "ko")
    o["flux"] = st
    o["formes"] = {k: (R[s] or {}).get("echec_forme") for k, s in (("PAIEMENT:POS-A", "U-PAY"), ("CONSULTATION:PC-SEC", "U-CONS"),
                                                                    ("PARKING:commande", "U-PARK-CMD"))}
    d, rl = R["S-DHCP"], R["S-RELAIS"]
    o["relais_actif"] = None if rl is None else sum(rl.values()) > 0
    o["dhcp_sans_reponse"] = None if d is None or rl is None else (sum(rl.values()) > 0 and d["dhcp_reponses"] == 0)
    o["dns_srv_infra_repond"] = None if d is None else d["dns_requetes"] > 0
    o["accuse_median_s"] = vid and vid["accuse_median_s"]
    return o


def detect(o: dict) -> dict:
    """Abnormal window? The reasons are inputs only; no reference to a labelled window."""
    why = [f"flux {k} : {v}" for k, v in o["flux"].items() if v in ("ko", "degrade") and k != "PARKING:PC-SEC"]
    why += [f"source indisponible : {k}" for k in o["indisponibles"]]
    why += [f"équipement sans réponse : {k}" for k in o["equipements_muets"]]
    why += [f"lien muet : {k}" for k in o["liens_muets"]]
    why += [f"entrées sans sortie : {k}" for k in o["entrees_sans_sortie"]]
    if o["dhcp_sans_reponse"]:
        why.append("DHCP relayé sans réponse")
    return {"anormale": bool(why), "raisons": why}


# --------------------------------------------------------------------------------------------------------
# 6. Localisation: the VM-testable scenarios whose predicted observations match.
def predict(s: dict, vm: VM, F: dict, base: set) -> dict:
    e = _effect(s)
    fam, t, obj = e["famille"], e["cible"], e["objet"]
    touched = FP.flows_of(s["usages_touches"]["vm"])
    p = {"famille": fam, "touches": set(touched)}
    if "PARKING:PC-SEC" in touched:
        if fam == "ACL" and obj == "ACL 81 vers 70":
            p["touches"] |= {"PARKING:commande"}
        else:
            p["touches"] |= {"PARKING:commande", "PARKING:rapports"}
    av = availability(vm, e)
    p["indisponibles"] = sorted(k for k, ok in av.items() if not ok)
    p["equipements_muets"] = [t] if fam == "EXTINCTION" and t in vm.network else []
    # cables that must be silent, may be silent, must stay active
    must, active = set(), set()
    if fam == "COUPURE" and t in vm.cables:
        must.add(t)
    if fam == "EXTINCTION":
        for c, (a, b) in vm.cables.items():
            if t in (a, b) and (t not in vm.network or c.startswith("UP1-")):
                must.add(c)
    if fam == "SVI":
        must.add(f"SVI {obj.split()[-1]}")
    interrupted = {f for f in p["touches"] if fam not in ("DELAI", "PERTE", "DEBIT")}
    for f, nodes in F.items():
        i = broken(vm, e, nodes)
        if f in interrupted and i is not None and not (fam == "EXTINCTION" and nodes[0] == t):
            cab = vm.path_cables(nodes[: int(i) + 1]) if i >= 1 else []
            active |= {c for c in cab if c in base and c not in must}
    alive = {f for f in F if f not in interrupted}
    keep = {c for f in alive for c in vm.path_cables(F[f])}
    may = {c for c in base if c not in keep} | must
    p["liens_doivent_etre_muets"], p["liens_peuvent_etre_muets"], p["liens_actifs"] = must, may, active
    p["entrees_sans_sortie"] = [t] if fam == "TROU_NOIR" else []
    # a switch cut off from DSW-1 (its uplink cut, or the only VLAN of its uplink removed) still receives from
    # its hosts and sends nothing: the same pattern, allowed but not required (pilot P1)
    p["entrees_sans_sortie_possibles"] = {t.removeprefix("UP1-")} if fam in ("COUPURE", "VLAN_TRUNK") and t.startswith("UP1-") else set()
    v = obj.split()[-1] if fam == "NAT" else None
    p["nat_nul_svi_active"] = {"31": "10.20.31.0/28", "50": "10.20.50.0/24", "55": "10.20.55.0/27"}.get(v)
    p["refus_immediat"] = fam == "ACL"
    p["dhcp_sans_reponse"] = (fam, obj) == ("SERVICE", "DHCP") or broken(vm, e, ["SW-SRV", "SRV-INFRA"]) is not None or \
        (fam in ("COUPURE", "EXTINCTION", "TROU_NOIR") and t in ("UP1-SW-SRV", "SW-SRV", "ACC-SRV-INFRA", "SRV-INFRA"))
    p["relais_muet"] = (fam, obj) in (("SERVICE", "relais DHCP"), ("ACL", "ACL visiteurs, DHCP"))
    p["median_monte"] = fam == "DELAI"
    return p


def consistent(o: dict, p: dict, healthy_median: float | None) -> list[str]:
    """Reasons why an observation contradicts a prediction (empty: compatible)."""
    bad = []
    for f, st in o["flux"].items():
        if st is None or f == "PARKING:PC-SEC" and ("PARKING:commande" in o["flux"]):
            continue
        hit = f in p["touches"]
        if p["famille"] in ("DELAI", "PERTE", "DEBIT"):
            if hit and st not in ("degrade", "ko") or not hit and st != "ok":
                bad.append(f"flux {f}")
        elif hit and st != "ko" or not hit and st != "ok":
            bad.append(f"flux {f}")
    if set(o["indisponibles"]) != set(p["indisponibles"]):
        bad.append("disponibilité")
    if set(o["equipements_muets"]) != set(p["equipements_muets"]):
        bad.append("équipements sans réponse")
    m = set(o["liens_muets"])
    if not p["liens_doivent_etre_muets"] <= m:
        bad.append("lien qui devrait être muet")
    if not m <= p["liens_peuvent_etre_muets"]:
        bad.append("lien muet inexpliqué")
    if m & p["liens_actifs"]:
        bad.append("lien muet en amont de la panne")
    e = set(o["entrees_sans_sortie"])
    if not set(p["entrees_sans_sortie"]) <= e or not e <= set(p["entrees_sans_sortie"]) | p["entrees_sans_sortie_possibles"]:
        bad.append("entrées sans sortie")
    if p["nat_nul_svi_active"]:
        v = int(p["nat_nul_svi_active"].split(".")[2])
        if p["nat_nul_svi_active"] not in o["nat_nul"] or not o["svi_recoit"].get(v):
            bad.append("NAT")
    elif any(o["flux"].get(f) == "ko" for f in p["touches"] if f.startswith("PAIEMENT")) and o["svi_recoit"].get(31) \
            and "10.20.31.0/28" in o["nat_nul"] and p["famille"] not in ("NAT", "ROUTE"):
        bad.append("le trafic arrive à la SVI 31 et n'est pas traduit")
    forms = {k: v for k, v in o["formes"].items() if v}
    observable = [k for k in o["formes"] if k in p["touches"] and o["flux"].get(k) is not None]
    if p["refus_immediat"] and observable and not any(forms.get(k) == "refus_immediat" for k in observable):
        bad.append("pas de refus immédiat")
    if not p["refus_immediat"] and "refus_immediat" in forms.values():
        bad.append("refus immédiat inexpliqué")
    if o["dhcp_sans_reponse"] is not None and o["dhcp_sans_reponse"] != p["dhcp_sans_reponse"]:
        bad.append("DHCP")
    if o["relais_actif"] is not None and p["relais_muet"] and o["relais_actif"]:
        bad.append("relais")
    if p["median_monte"] and healthy_median is not None and (o["accuse_median_s"] or 0) < healthy_median + 0.01:
        bad.append("délai médian")
    return bad


def localize(o: dict, cat: dict, vm: VM, F: dict, base: set, healthy_median: float | None) -> dict:
    deg = any(v == "degrade" for v in o["flux"].values()) and not any(v == "ko" for v in o["flux"].values())
    cand, why = [], {}
    for s in cat["scenarios"]:
        if not s["testable_vm"]:
            continue
        if deg != (s["verite_terrain"]["famille"] in ("DELAI", "PERTE", "DEBIT")):
            continue
        bad = consistent(o, predict(s, vm, F, base), healthy_median)
        if bad:
            why[s["id"]] = bad
        else:
            cand.append(s["id"])
    return {"causes": sorted(cand), "rejets": why}


# --------------------------------------------------------------------------------------------------------
# 7. Evaluation of recorded pilots.
ACCEPTED_GROUPS = [{"F-CUT-ACC-POS-A", "F-OFF-POS-A"}]   # the attainable level for P2: the POS-A segment


def evaluate(runs: list[Path], cat: dict) -> dict:
    vm = VM()
    F = flows(vm, cat)
    data = {r: build(r, cat, vm) for r in runs}
    out = {"fenetres": [], "par_panne": {}}
    for r, (ins, truth) in data.items():
        # healthy reference from the OTHER runs (training side): never the run under evaluation
        ref = [i for q, (ii, tt) in data.items() if q != r for i, t in zip(ii, tt) if t["etiquette"] == "sain"]
        base = baseline(ref)
        med = [i["mesures"]["U-VID"]["accuse_median_s"] for i in ref if i["mesures"]["U-VID"]]
        hmed = statistics.median([x for x in med if x is not None]) if med else None
        for rec, t in zip(ins, truth):
            o = observe(rec, base, vm)
            d = detect(o)
            row = {**t, "detectee": d["anormale"], "raisons": d["raisons"]}
            if t["etiquette"] == "panne":
                loc = localize(o, cat, vm, F, base, hmed)
                c = set(loc["causes"])
                row["causes"] = loc["causes"]
                row["localisation"] = ("exacte" if c == {t["scenario"]} else
                                       "groupe accepté" if t["scenario"] in c and any(c <= g for g in ACCEPTED_GROUPS) else
                                       f"{len(c)} causes, dont la vraie" if t["scenario"] in c else "vraie cause écartée")
                if t["scenario"] not in c:
                    row["rejet_de_la_vraie_cause"] = loc["rejets"].get(t["scenario"])
            out["fenetres"].append(row)
    return out


def summary(ev: dict) -> dict:
    rows = ev["fenetres"]
    faults = [r for r in rows if r["etiquette"] == "panne"]
    healthy = [r for r in rows if r["etiquette"] != "panne"]
    return {"fenetres_en_panne": len(faults), "detectees": sum(r["detectee"] for r in faults),
            "fenetres_saines_ou_retablies": len(healthy), "fausses_alertes": sum(r["detectee"] for r in healthy),
            "fausses_alertes_detail": [(r["pilote"], r["fenetre_du_pilote"], r["raisons"]) for r in healthy if r["detectee"]],
            "localisation": {f"{r['pilote']} {r['scenario']}" + (f" {r['parametre']}" if r.get("parametre") else "") + f" ({r['fenetre_du_pilote']})":
                             {"verdict": r["localisation"], "causes": r["causes"]} for r in faults}}


def wilson(k: int, n: int, z: float = 1.96) -> list:
    if not n:
        return [None, None]
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    w = z * (p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5 / d
    return [round(max(0.0, c - w), 2), round(min(1.0, c + w), 2)]


def sweep(runs: list[Path], cat: dict, late_s: float = 0.5, late_n: int = 1) -> dict:
    """Loss sweeps: per window the video measures and the verdict of the rule; per intensity the detection rate."""
    vm = VM()
    rows = []
    for r in runs:
        ins, tr = build(r, cat, vm)
        for i, t in zip(ins, tr):
            v, c = i["mesures"]["U-VID"], i["mesures"]["CNT-IF"]
            link = "d1-dsec" if t["pilote"] == "P7-C" else "d1-dsrv"      # the DSW-1 end of the lossy link
            n_late = v["accuses_au_dela_0_5_s"] if late_s == 0.5 else v["accuses_au_dela_0_15_s"]
            others = {k: x for k, x in observe(i, set(), vm)["flux"].items()
                      if x not in ("ok", None) and k not in ("VIDEO:CAM-ENTREE", "PARKING:PC-SEC")}
            rows.append({"serie": t["pilote"], "fenetre": t["fenetre_du_pilote"], "etiquette": t["etiquette"],
                         "perte": t.get("parametre") if t["etiquette"] == "panne" else None,
                         "images_produites": v["images_produites"], "accuses_au_dela_0_15_s": v["accuses_au_dela_0_15_s"],
                         "accuses_au_dela_0_5_s": v["accuses_au_dela_0_5_s"], "accuse_max_s": v["accuse_max_s"],
                         "accuse_median_s": v["accuse_median_s"], "paquets_lien": c[link]["rx_packets"] + c[link]["tx_packets"],
                         "octets_lien": c[link]["rx_bytes"] + c[link]["tx_bytes"], "alerte": n_late >= late_n, "autres_flux_en_echec": others})
    stats = {}
    for serie in sorted({x["serie"] for x in rows}):
        R = [x for x in rows if x["serie"] == serie]
        h = [x for x in R if x["etiquette"] != "panne"]
        st = {"fenetres_saines_ou_retablies": len(h), "fausses_alertes": sum(x["alerte"] for x in h),
              "fausses_alertes_ic95": wilson(sum(x["alerte"] for x in h), len(h)),
              "paquets_par_fenetre_saine": [min(x["paquets_lien"] for x in h), max(x["paquets_lien"] for x in h)]}
        for pct in ("1%", "3%", "5%"):
            f = [x for x in R if x["perte"] == pct]
            st[pct] = {"fenetres": len(f), "detectees": sum(x["alerte"] for x in f), "ic95": wilson(sum(x["alerte"] for x in f), len(f)),
                       "autres_flux_en_echec": sum(bool(x["autres_flux_en_echec"]) for x in f)}
        stats[serie] = st
    return {"regle": {"seuil_s": late_s, "accuses_min": late_n}, "series": stats, "fenetres": rows}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("action", choices=["spec", "evaluate", "export", "sweep"])
    ap.add_argument("batch", nargs="?", type=Path)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args(argv)
    if a.action == "spec":
        print(json.dumps({"sources": INPUT_SPEC, "retire": REMOVED, "nat": NAT_CLASSES, "acl": ACL_RULES}, indent=1, ensure_ascii=False))
        return 0
    cat = FP.catalog()
    runs = sorted(p for p in a.batch.iterdir() if p.is_dir() and (p / "verite_terrain.json").exists())
    if a.action == "export":
        out = a.out or a.batch / "entrees"
        out.mkdir(parents=True, exist_ok=True)
        vm = VM()
        E, T = [], []
        for r in runs:
            i, t = build(r, cat, vm)
            E += i; T += t
        bad = [x for x in E if sanitized(x)]
        if bad:
            print("forbidden strings:", sanitized(bad[0]), file=sys.stderr); return 1
        (out / "entrees.jsonl").write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in E), encoding="utf-8")
        (out / "verite.jsonl").write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in T), encoding="utf-8")
        print(f"{len(E)} windows -> {out}")
        return 0
    if a.action == "sweep":
        res = sweep(runs, cat)
        print(json.dumps(res["series"], indent=1, ensure_ascii=False))
        if a.out:
            a.out.write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
        return 0
    ev = evaluate(runs, cat)
    print(json.dumps(summary(ev), indent=1, ensure_ascii=False))
    if a.out:
        a.out.write_text(json.dumps({"synthese": summary(ev), **ev}, indent=1, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
