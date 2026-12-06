#!/usr/bin/env python3
"""SmartMall Enterprise fault catalogue (phase 4.2): scenarios, coverage matrix and counts.

Sources:
  - viewer/enterprise/inventory.js   the 80 elements of topology v1 (77 candidates), read through Node;
  - docs/enterprise_study/TARGET_CATALOG.md   roles, possible families, comparables, observation channels;
  - scripts/enterprise_integrated_trial.py (commit 5aa8bf5)   what the VM builds today (cables and hosts);
  - docs/enterprise_study/PHASE4_CAMPAIGN_REVIEW.md (commit a1224a7)   limits of SMALL and LARGE.

Every scenario keeps the injected ground truth (`verite_terrain`) apart from the measures a diagnosis may
use (`diagnostic`). The rules below are written per role and expanded over the exact targets of the
inventory, so each scenario names one element (and, for layer-3 and service faults, the object on it).

    python scripts/build_fault_catalog.py           # writes catalog.json and FAULT_CATALOG_SCENARIOS.md
    python scripts/build_fault_catalog.py --check   # compares with the committed files

Standard library and Node.js (to read the inventory).
"""
from __future__ import annotations

import argparse
import collections
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
OUT_JSON = REPO / "docs" / "enterprise_study" / "fault_catalog" / "catalog.json"
OUT_MD = REPO / "docs" / "enterprise_study" / "FAULT_CATALOG_SCENARIOS.md"
INVENTORY = REPO / "viewer" / "enterprise" / "inventory.js"

ZONES = {"ADM": "Administration", "NORD": "Galerie nord", "SUD": "Galerie sud", "OPS": "Exploitation",
         "SRV": "Salle serveurs", "WIFI": "Wi-Fi visiteurs", "SEC": "Sécurité", "IOT": "Bâtiment / IoT",
         "COEUR": "Cœur", "BORD": "Bordure"}

# VLAN of each wired host (TOPOLOGY_PROPOSAL.md §4, inventory.js).
VLAN = {"PC-ADM1": 10, "PC-ADM2": 10, "AP-STAFF": 55, "PC-SHOP-A": 21, "PC-SHOP-B": 22, "PC-SHOP-C": 23,
        "PC-SHOP-D": 24, "POS-A": 31, "POS-B": 32, "POS-C": 33, "POS-D": 34, "PC-IT": 40, "PRN-OPS": 40,
        "AP-GUEST-A": 50, "AP-GUEST-B": 50, "SRV-APP": 60, "SRV-INFRA": 60, "IOT-GW": 70, "CAM-ENTREE": 80,
        "CAM-PARKING": 80, "CAM-GALERIE": 80, "NVR": 80, "PC-SEC": 81}

# --------------------------------------------------------------------------------------------------------
# What the VM builds today: the integrated trial (5aa8bf5). Cable id -> interface used for the injection.
VM_LINKS = {
    "ACC-POS-A": "posa-eth0", "UP1-SW-COM-N": "d1-dn1", "ACC-CAM-ENTREE": "cam-eth0", "ACC-PC-SEC": "pcsec-eth0",
    "UP1-SW-SEC": "d1-dsec", "ACC-IOT-GW": "iotgw-eth0", "UP1-SW-IOT": "d1-diot", "ACC-SRV-INFRA": "infra-eth0",
    "ACC-SRV-APP": "app-eth0", "ACC-NVR": "nvr-eth0", "UP1-SW-SRV": "d1-dsrv", "ACC-AP-GUEST-A": "swwf-p1",
    "UP1-SW-WIFI": "d1-dwifi", "ACC-AP-STAFF": "sadm-p1", "UP1-SW-ADM": "d1-dadm", "EDGE-1": "d1-gi01",
    "WAN": "re-wan"}
VM_NODES = {   # element -> (network namespace, OVS bridge)
    "POS-A": ("smi-posa", None), "CAM-ENTREE": ("smi-cam", None), "PC-SEC": ("smi-pcsec", None),
    "NVR": ("smi-nvr", None), "IOT-GW": ("smi-iotgw", None), "SRV-INFRA": ("smi-infra", None),
    "SRV-APP": ("smi-app", None), "DSW-1": ("smi-dsw1", "smi-dsw1"), "R-EDGE": ("smi-redge", None),
    "SW-COM-N": (None, "smi-swcomn"), "SW-SEC": (None, "smi-swsec"), "SW-IOT": (None, "smi-swiot"),
    "SW-SRV": (None, "smi-swsrv"), "SW-WIFI": (None, "smi-swwifi"), "SW-ADM": (None, "smi-swadm"),
    "AP-GUEST-A": (None, "smi-apga"), "AP-STAFF": (None, "smi-apst")}
VM_TRUNKS = {"UP1-SW-COM-N": [31], "UP1-SW-SEC": [80, 81], "UP1-SW-IOT": [70], "UP1-SW-SRV": [60, 80],
             "UP1-SW-WIFI": [50], "UP1-SW-ADM": [55]}       # VLANs allowed on the built uplinks (native 999)
SERVICE_PROC = {("SRV-INFRA", "DHCP"): "DHCP de SRV-INFRA : dnsmasq relancé sans ses options --dhcp-*, DNS gardé",
                ("SRV-INFRA", "DNS"): "DNS de SRV-INFRA : dnsmasq relancé avec --port=0, DHCP gardé",
                ("SRV-APP", "Web"): "serveur Web de SRV-APP", ("NVR", "service d'enregistrement"): "serveur du NVR (port 8080)",
                ("IOT-GW", "application du contrôleur"): "programme réseau du contrôleur (ports 7000 et 7001)",
                ("CAM-ENTREE", "flux vidéo"): "émetteur d'images de la caméra", ("DSW-1", "relais DHCP"): "dnsmasq relais de DSW-1"}
ACL_RULE = {"ACL 81 vers 80": "refus de 10.20.81.0/27 vers 10.20.80.0/27 en entrée de la SVI 81",
            "ACL 81 vers 70": "refus de 10.20.81.0/27 vers 10.20.70.0/27 en entrée de la SVI 81",
            "ACL personnel, intranet": "refus de TCP 80 vers 10.20.60.10 dans ACL_STAFF_IN",
            "ACL visiteurs, DHCP": "refus d'UDP 67 dans ACL_GUEST_IN"}
VM_SVI = {31, 50, 55, 60, 70, 80, 81}            # SVI routed by DSW-1 in the integrated trial
VM_NAT = {31, 32, 50, 55, "SRV-INFRA"}           # ACL 10 sources + the provisional SRV-INFRA exception (C-02)

# --------------------------------------------------------------------------------------------------------
# Usages and their flows (TOPOLOGY_PROPOSAL.md §2 and §5). A flow is a node path over the primary links,
# plus the layer-3 and service objects it needs. `vm`: the flow instances the integrated trial runs.
def _pos(p, sw):
    return {"id": f"PAIEMENT:{p}", "path": [p, sw, "DSW-1", "R-EDGE"], "deps": [("DSW-1", f"SVI {VLAN[p]}"),
            ("DSW-1", "route par défaut"), ("R-EDGE", f"NAT VLAN {VLAN[p]}"), ("R-EDGE", "route de retour"),
            ("WAN", None)], "vm": p == "POS-A"}


USAGES = {
    "PAIEMENT": {"label": "Paiement des caisses", "measure": "APP-PAY",
                 "flows": [_pos("POS-A", "SW-COM-N"), _pos("POS-C", "SW-COM-N"), _pos("POS-B", "SW-COM-S"),
                           _pos("POS-D", "SW-COM-S")]},
    "VIDEO": {"label": "Enregistrement vidéo", "measure": "APP-VID",
              "flows": [{"id": f"VIDEO:{c}", "path": [c, "SW-SEC", "DSW-1", "SW-SRV", "NVR"],
                         "deps": [("NVR", "service d'enregistrement"), (c, "flux vidéo")], "vm": c == "CAM-ENTREE",
                         "continu": True}
                        for c in ("CAM-ENTREE", "CAM-PARKING", "CAM-GALERIE")]},
    "CONSULTATION": {"label": "Consultation vidéo depuis PC-SEC", "measure": "APP-VID",
                     "flows": [{"id": "CONSULTATION:PC-SEC", "path": ["PC-SEC", "SW-SEC", "DSW-1", "SW-SRV", "NVR"],
                                "deps": [("DSW-1", "SVI 81"), ("DSW-1", "SVI 80"), ("NVR", "service d'enregistrement"),
                                         ("DSW-1", "ACL 81 vers 80")], "vm": True}]},
    "PARKING": {"label": "Commande distante et retour de position de la barrière", "measure": "APP-PARK",
                "flows": [{"id": "PARKING:PC-SEC", "path": ["PC-SEC", "SW-SEC", "DSW-1", "SW-IOT", "IOT-GW"],
                           "deps": [("DSW-1", "SVI 81"), ("DSW-1", "SVI 70"), ("IOT-GW", "application du contrôleur"),
                                    ("DSW-1", "ACL 81 vers 70")], "vm": True}]},
    "WIFI_VISITEURS": {"label": "Accès Wi-Fi visiteurs", "measure": "APP-WIFI",
                       # a visitor arrives without an address: its Web needs a lease first (pilot P5, phase 4.3)
                       "flows": [{"id": f"WIFI_VISITEURS:{a}:{k}", "path": p, "deps": d, "vm": a == "AP-GUEST-A",
                                  "requiert": [f"WIFI_VISITEURS:{a}:dhcp"] if k == "web" else []}
                                 for a in ("AP-GUEST-A", "AP-GUEST-B") for k, p, d in (
                                     ("dhcp", [a, "SW-WIFI", "DSW-1", "SW-SRV", "SRV-INFRA"],
                                      [("DSW-1", "SVI 50"), ("DSW-1", "SVI 60"), ("DSW-1", "relais DHCP"),
                                       ("SRV-INFRA", "DHCP"), ("DSW-1", "ACL visiteurs, DHCP")]),
                                     ("web", [a, "SW-WIFI", "DSW-1", "R-EDGE"],
                                      [("DSW-1", "SVI 50"), ("DSW-1", "route par défaut"), ("R-EDGE", "NAT VLAN 50"),
                                       ("R-EDGE", "route de retour"), ("WAN", None)]))]},
    "WIFI_PERSONNEL": {"label": "Accès Wi-Fi personnel", "measure": "APP-WIFI",
                       "flows": [
                           {"id": "WIFI_PERSONNEL:dhcp-dns", "path": ["AP-STAFF", "SW-ADM", "DSW-1", "SW-SRV", "SRV-INFRA"],
                            "deps": [("DSW-1", "SVI 55"), ("DSW-1", "SVI 60"), ("DSW-1", "relais DHCP"),
                                     ("SRV-INFRA", "DHCP"), ("SRV-INFRA", "DNS")], "vm": True},
                           {"id": "WIFI_PERSONNEL:intranet", "path": ["AP-STAFF", "SW-ADM", "DSW-1", "SW-SRV", "SRV-APP"],
                            "deps": [("DSW-1", "SVI 55"), ("DSW-1", "SVI 60"), ("SRV-APP", "Web"),
                                     ("DSW-1", "ACL personnel, intranet")],
                            "vm": True},
                           {"id": "WIFI_PERSONNEL:web", "path": ["AP-STAFF", "SW-ADM", "DSW-1", "R-EDGE"],
                            "deps": [("DSW-1", "SVI 55"), ("DSW-1", "route par défaut"), ("R-EDGE", "NAT VLAN 55"),
                                     ("R-EDGE", "NAT SRV-INFRA"), ("R-EDGE", "route de retour"), ("WAN", None)],
                            "vm": True}]},
    "SUPERVISION": {"label": "Supervision depuis PC-IT (sondes, SSH)", "measure": "SONDE-IT",
                    "flows": [{"id": "SUPERVISION:PC-IT", "path": ["PC-IT", "SW-OPS", "DSW-1"],
                               "deps": [("DSW-1", "SVI 40"), ("DSW-1", "SVI 90")], "vm": False}]},
    "ADMINISTRATION": {"label": "Postes d'administration (DNS, intranet)", "measure": "APP-POSTES",
                       "flows": [{"id": f"ADMINISTRATION:{p}", "path": [p, "SW-ADM", "DSW-1", "SW-SRV", s],
                                  "deps": [("DSW-1", "SVI 10"), ("DSW-1", "SVI 60"), (s, srv)], "vm": False}
                                 for p in ("PC-ADM1", "PC-ADM2") for s, srv in (("SRV-INFRA", "DNS"), ("SRV-APP", "Web"))]},
    "COMMERCE": {"label": "Postes des boutiques (Web métier, FTP)", "measure": "APP-POSTES",
                 "flows": [{"id": f"COMMERCE:{p}", "path": [p, sw, "DSW-1", "SW-SRV", "SRV-APP"],
                            "deps": [("DSW-1", f"SVI {VLAN[p]}"), ("DSW-1", "SVI 60"), ("SRV-APP", "Web")], "vm": False}
                           for p, sw in (("PC-SHOP-A", "SW-COM-N"), ("PC-SHOP-C", "SW-COM-N"),
                                         ("PC-SHOP-B", "SW-COM-S"), ("PC-SHOP-D", "SW-COM-S"))]},
}

# --------------------------------------------------------------------------------------------------------
# Measures. `dispo`: vm = collected by the trials today; vm_a_collecter = present in the VM, not collected
# yet; extension = needs an extension below. `diagnostic`: whether a model may use it.
MEASURES = {
    "APP-PAY": ("Résultat et délai du paiement (journal de la caisse, journal du service)", "vm", "oui"),
    "APP-VID": ("Accusés du NVR, images enregistrées, âge de la dernière image consultée", "vm", "oui"),
    "APP-PARK": ("Accusé, confirmation par le capteur, âge des rapports de position", "vm", "oui"),
    "APP-WIFI": ("Bail DHCP, réponse DNS et résultat HTTP des clients Wi-Fi", "vm", "oui"),
    "APP-POSTES": ("Résultats DNS et HTTP des postes d'administration et des boutiques", "extension", "oui"),
    "CNT-IF": ("Compteurs de paquets et d'octets par interface et par port OVS (G2)", "vm", "oui"),
    "CNT-NAT": ("Compteurs des règles NAT de R-EDGE", "vm", "oui"),
    "CNT-ACL": ("Compteurs des règles d'accès des SVI de DSW-1", "vm", "oui"),
    "LOG-SVC": ("Journaux des services : DHCP et DNS de SRV-INFRA, relais de DSW-1, serveurs Web", "vm", "oui"),
    "SONDE-IT": ("Sondes ICMP de PC-IT vers la gestion (VLAN 90), les passerelles et les hôtes (E-05)", "extension", "oui"),
    "SONDE-BORD": ("Sondes vers les adresses de bordure de R-EDGE et des DSW (HC-10)", "extension", "oui"),
    "SONDE-2": ("Seconde source de sondes, hors exploitation (HC-11)", "extension", "oui"),
    "CTRL": ("Trafic de contrôle par port : BPDU, annonces de passerelle (HSRP ou équivalent)", "extension", "oui"),
    "CAPTURE": ("Captures aux points d'observation", "vm", "dérivées seulement"),
}
EXCLUDED_MEASURES = "G3 : état administratif, porteuse, files tc, route absente côté émetteur. Ils révèlent l'injection : vérité terrain, jamais entrée du diagnostic."

# Extensions: what is missing in the VM, and what each unblocks.
EXTENSIONS = {
    "X-REDOND": "DSW-2, trunk, 8 uplinks de secours, EDGE-2 et la bascule (arbre couvrant, passerelle HSRP ou VRRP) dans la VM (T-01b)",
    "X-HOTES": "les hôtes et switches non construits : SW-COM-S, SW-OPS, caisses B à D, PC, PC-IT, PRN-OPS, CAM-PARKING, CAM-GALERIE, AP-GUEST-B",
    "X-SUP": "VLAN 90 de gestion, PC-IT et ses sondes (E-05, HC-05)",
    "X-SONDE-BORD": "sondes vers les adresses de bordure (HC-10)",
    "X-SONDE-2": "seconde source de sondes hors exploitation (HC-11)",
    "X-CTRL": "collecte du trafic de contrôle par port (BPDU, passerelle)",
    "X-FLUX": "flux des postes d'administration et des boutiques, impression (T-08)",
    "X-CHARGE": "trafic soutenu sur les flux transactionnels de la VM (paiements, DNS, HTTP répétés) : une perte de 3 % n'y laisse aucun symptôme à une requête par fenêtre (pilote P7)",
    "X-SVI": "SVI des VLAN non routés dans l'essai intégré (10, 21 à 24, 32 à 34, 40, 90)",
}

# --------------------------------------------------------------------------------------------------------
FAMILIES = {
    "COUPURE": ("Coupure de lien", "L1/L2", "LINK_FAILURE (scenarios.py)", "ip link set {if} down"),
    "DELAI": ("Délai ajouté", "L1/L2", "LINK_DELAY", "tc qdisc add dev {if} root netem delay {p}"),
    "PERTE": ("Perte de paquets", "L1/L2", "LINK_LOSS", "tc qdisc add dev {if} root netem loss {p}"),
    "DEBIT": ("Débit plafonné", "L1/L2", "LINK_BANDWIDTH", "tc qdisc add dev {if} root tbf rate {p}"),
    "EXTINCTION": ("Extinction d'équipement", "L1/L2", "NODE_FAILURE", "toutes les interfaces de {if} down"),
    "TROU_NOIR": ("Trou noir (liens actifs, données jetées)", "L2", "SWITCH_BLACKHOLE", "ovs-ofctl add-flow {if} 'priority=100,actions=drop'"),
    "VLAN_TRUNK": ("VLAN retiré d'un trunk", "L2 (configuration)", "nouvelle", "ovs-vsctl set port {if} trunks=<liste sans le VLAN>"),
    "SVI": ("Passerelle d'un VLAN hors service (SVI)", "L3", "nouvelle", "ip link set {if} down"),
    "ROUTE": ("Route absente", "L3", "nouvelle", "ip route del {p} (dans {if})"),
    "NAT": ("Règle de traduction absente", "L3", "nouvelle", "iptables -t nat -D POSTROUTING <règle {p}> (dans {if})"),
    "ACL": ("Règle d'accès erronée (refus)", "L3", "nouvelle", "iptables -I <chaîne de la SVI> <refus {p}> (dans {if})"),
    "SERVICE": ("Service arrêté, équipement allumé", "service", "nouvelle", "arrêt du processus {p} (dans {if})"),
}


# --------------------------------------------------------------------------------------------------------
# Pilots proposed for phase 4.3: few, VM-testable, each answering a question the catalogue leaves open.
PILOTS = [
    {"id": "P1", "constat_4_3": "Conforme. Seul le parking tombe (commande en délai d'attente, 0 rapport de position au lieu de 8), badge local accepté ; les deux extrémités de UP1-SW-IOT se taisent pendant que siot-p1 reçoit encore : les compteurs localisent la panne sur ce lien (coupure ou VLAN 70 retiré).", "scenarios": ["F-CUT-UP1-SW-IOT"],
     "but": "Panne de référence, déjà vue seule dans l'essai parking : la refaire sur la topologie intégrée",
     "a_verifier": "seul le parking est coupé ; le badge local ouvre toujours ; vidéo, paiement et Wi-Fi restent sains ; délai de détection par les rapports de position (2 s)"},
    {"id": "P2", "constat_4_3": "Conforme pour les deux. Mêmes usages et mêmes interfaces muettes : les compteurs G2 ne séparent pas la coupure de l'extinction. Seul le journal de la caisse diffère (tentative en échec « No route to host » contre aucune tentative).", "scenarios": ["F-CUT-ACC-POS-A", "F-OFF-POS-A"],
     "but": "Groupe ambigu hôte ≡ lien d'accès",
     "a_verifier": "hors G3, les deux signatures sont-elles identiques (paiement, compteurs du port de SW-COM-N) ?"},
    {"id": "P3", "constat_4_3": "Conforme pour les deux, et séparés par les compteurs G2 : l'extinction rend muets tous les ports de SW-SEC, le trou noir garde des entrées sans sortie (ssec-p1 18 paquets reçus, 0 émis). Erreurs différentes aussi : « No route to host » contre délai d'attente.", "scenarios": ["F-OFF-SW-SEC", "F-BH-SW-SEC"],
     "but": "Groupe ambigu extinction ≡ trou noir d'un switch d'accès",
     "a_verifier": "avec un trou noir OVS, la porteuse reste active : les compteurs d'entrée montent-ils sans sortie, et suffisent-ils à séparer les deux ?"},
    {"id": "P4", "constat_4_3": "Conforme : la vidéo (VLAN 80) continue, consultation et commande (VLAN 81) échouent. PC-SEC et la SVI 81 émettent sans rien recevoir : le VLAN est retiré entre eux.", "scenarios": ["F-VLAN-UP1-SW-SEC-VLAN_81"],
     "but": "Panne partielle d'un trunk : un seul VLAN",
     "a_verifier": "l'enregistrement vidéo (VLAN 80) continue pendant que la consultation et la commande de la barrière (VLAN 81) échouent"},
    {"id": "P5", "constat_4_3": "Non conforme à la prédiction : le visiteur qui arrive sans adresse perd aussi DNS et Web ; le client qui garde son bail conserve DNS, intranet et Web, seul son renouvellement échoue. Le relais de DSW-1 transmet les requêtes, le serveur ne répond pas. Fiche corrigée : le Web visiteur requiert le bail.", "scenarios": ["F-SVC-SRV-INFRA-DHCP"],
     "but": "Panne de service, équipement allumé",
     "a_verifier": "les baux en cours (600 s) masquent-ils la panne ? un client qui redémarre échoue-t-il, et les journaux du relais le montrent-ils ?"},
    {"id": "P6", "constat_4_3": "Conforme : paiement en délai d'attente, aucune requête au service, compteur NAT du VLAN 31 à 0 pendant que la caisse émet et que la SVI 31 relaie ; Web visiteur et personnel intacts.", "scenarios": ["F-NAT-R-EDGE-NAT_VLAN_31"],
     "but": "Panne de couche 3 limitée à un usage",
     "a_verifier": "le paiement échoue (délai ou refus ?) pendant que le Web des visiteurs passe ; le compteur NAT du VLAN 50 continue à monter"},
    {"id": "P7", "constat_4_3": "Non conforme à la prédiction : seule la vidéo montre la perte (accusés au-delà de 0,15 s dans les 3 cycles, maximum 1 à 2 s, contre 0 dans les 4 fenêtres saines) ; consultation, DHCP, DNS et intranet passent. Fiche corrigée : à une requête par fenêtre, la perte ne touche que le flux continu ; X-CHARGE pour les autres.", "scenarios": ["F-LOSS-UP1-SW-SRV"],
     "but": "Dégradation sur un lien partagé par plusieurs usages",
     "a_verifier": "à 3 % de perte : reprises visibles dans la vidéo, la consultation et le DHCP ; seuil d'intensité utile à balayer (1, 3, 5 %)"},
    {"id": "P8", "constat_4_3": "Conforme : commande refusée (« No route to host », ICMP d'interdiction), consultation intacte, compteur de la règle +1 ; les rapports de position 70 vers 81 continuent, ce qui sépare ce refus d'une coupure côté IoT (P1).", "scenarios": ["F-ACL-DSW-1-ACL_81_vers_70"],
     "but": "Erreur de configuration d'accès",
     "a_verifier": "la commande de la barrière est refusée (ICMP code 13 ?), la consultation vidéo depuis le même poste passe ; le compteur de la règle monte"},
]


def read_inventory() -> dict:
    js = ("const I=require(process.argv[1]);process.stdout.write(JSON.stringify({nodes:I.NODES.map(n=>({id:n.id,"
          "kind:n.kind,zone:n.zone,candidate:n.candidate!==false,mgmt:n.mgmt||null})),links:I.LINKS.map(l=>({id:l.id,"
          "a:l.a,b:l.b,kind:l.kind,zone:l.zone,candidate:l.candidate!==false})),locals:I.LOCALS.map(x=>x.id)}))")
    r = subprocess.run(["node", "-e", js, str(INVENTORY)], capture_output=True, text=True, encoding="utf-8", check=True)
    return json.loads(r.stdout)


def role(el: dict) -> str:
    k, i = el["kind"], el["id"]
    if "a" in el:
        return {"wan": "WAN", "edge": "Bordure active", "edge-backup": "Bordure de secours",
                "trunk": "Trunk entre distributions", "uplink": "Uplink principal",
                "uplink-backup": "Uplink de secours (bloqué)", "access": "Lien d'accès"}[k]
    if i == "R-EDGE":
        return "Routeur de bordure"
    if i == "DSW-1":
        return "Distribution active"
    if i == "DSW-2":
        return "Distribution de secours"
    if k == "switch":
        return "Accès galerie" if i.startswith("SW-COM") else "Accès autres zones"
    if i == "PC-IT":
        return "Station de supervision"
    return {"pos": "Caisses", "pc": "PC", "server": "Serveurs", "ap": "Points d'accès", "camera": "Caméras",
            "printer": "Imprimante", "gateway": "Passerelle IoT"}[k]


class Topo:
    def __init__(self, inv: dict):
        self.nodes = {n["id"]: n for n in inv["nodes"]}
        self.links = {l["id"]: l for l in inv["links"]}
        self.locals = inv["locals"]
        self.between = {}
        for l in inv["links"]:
            if l["kind"] in ("uplink-backup", "edge-backup"):
                continue                                   # flows use the primary links
            self.between[frozenset((l["a"], l["b"]))] = l["id"]

    def flow_elements(self, flow: dict) -> list[str]:
        p = flow["path"]
        out = list(p)
        for a, b in zip(p, p[1:]):
            out.append(self.between[frozenset((a, b))])
        if "R-EDGE" in p:
            out.append("WAN")
        return out

    def hosts_behind(self, switch: str) -> list[str]:
        return sorted(l["a"] for l in self.links.values() if l["kind"] == "access" and l["b"] == switch)

    def access_switch(self, host: str) -> str:
        return next(l["b"] for l in self.links.values() if l["kind"] == "access" and l["a"] == host)

    def candidates(self) -> list[dict]:
        out = [dict(n, element="nœud") for n in self.nodes.values() if n["candidate"]]
        out += [dict(l, element="lien") for l in self.links.values() if l["candidate"]]
        return out


# --------------------------------------------------------------------------------------------------------
REDUNDANT_DESIGN = {"UP1": "interruption limitée à la reconvergence par l'uplink de secours, DSW-2 et le trunk [D, T-17]",
                    "DSW-1": "interruption limitée à la bascule de la passerelle vers DSW-2 et la route de secours EDGE-2 [D]"}


def usage_impact(topo: Topo, target: str, family: str, obj: str | None) -> dict:
    """Usages touched in the design topology and in today's VM, with the flow instances concerned."""
    design, vm = collections.defaultdict(list), collections.defaultdict(list)
    l2_interrupt = family in ("COUPURE", "EXTINCTION", "TROU_NOIR")
    degrade = family in ("DELAI", "PERTE", "DEBIT")
    flows = [(u, f) for u, spec in USAGES.items() for f in spec["flows"]]
    hits = {}
    for u, f in flows:
        hit = None
        if family in ("COUPURE", "EXTINCTION", "TROU_NOIR", "DELAI", "PERTE", "DEBIT"):
            if target in topo.flow_elements(f):
                # a black hole keeps the control plane alive: no failover, the flow stays cut
                if family in ("COUPURE", "EXTINCTION") and target.startswith("UP1-"):
                    hit = ("conception", REDUNDANT_DESIGN["UP1"])
                elif family == "EXTINCTION" and target == "DSW-1":
                    hit = ("conception", REDUNDANT_DESIGN["DSW-1"])
                else:
                    hit = ("interrompu" if l2_interrupt else "dégradé", None)
        elif family == "VLAN_TRUNK":
            vlan = int(obj.split()[-1])
            hosts = {h for h in topo.hosts_behind(target.removeprefix("UP1-")) if VLAN[h] == vlan}
            if target in topo.flow_elements(f) and hosts & set(f["path"]):
                hit = ("interrompu", None)
        else:
            if (target, obj) in f["deps"]:
                hit = ("interrompu", None)
        if hit:
            hits[f["id"]] = hit
    # a flow that needs another one first (a visitor's Web needs its lease, pilot P5) fails with it
    if not degrade:
        for u, f in flows:
            if f["id"] not in hits:
                req = [hits[r] for r in f.get("requiert", ()) if r in hits]
                if req:
                    hits[f["id"]] = req[0]
    for u, f in flows:
        if f["id"] not in hits:
            continue
        state, note = hits[f["id"]]
        design[u].append(f["id"].split(":", 1)[1] if ":" in f["id"] else f["id"])
        # pilot P7 (phase 4.3): at 3 % loss the VM's single request per window completes through
        # retransmissions; only the continuous video stream shows the loss (late acknowledgements)
        if f["vm"] and not (family == "PERTE" and not f.get("continu")):
            vm[u].append(f["id"].split(":", 1)[1])
        if state == "conception":
            design[u + "#note"] = note
    def fmt(d):
        return {k: sorted(set(v)) if isinstance(v, list) else v for k, v in d.items()}
    return {"conception": fmt(design), "vm": fmt(vm)}


# --------------------------------------------------------------------------------------------------------
# Rules per role: (role or predicate, family, mode, params, retained, exclusion reason)
def rules(topo: Topo):
    R = []
    links = topo.links.values()
    nodes = topo.nodes.values()

    def add(targets, family, mode, param, retained=True, reason=None, obj=None, rule=None):
        for t in targets:
            o = obj(t) if callable(obj) else obj
            for oo in (o if isinstance(o, list) else [o]):
                R.append({"target": t, "family": family, "mode": mode, "param": param, "retained": retained,
                          "exclusion": reason, "object": oo, "rule": rule})

    ids = lambda kind: [l["id"] for l in links if l["kind"] == kind and l["candidate"]]
    # --- links
    add(["WAN"], "COUPURE", "coupure franche", None, rule="R-WAN")
    add(["WAN"], "DELAI", "délai ajouté", "20 ms", rule="R-WAN")
    add(["WAN"], "PERTE", "perte aléatoire", "5 %", rule="R-WAN")
    add(["WAN"], "DEBIT", "débit plafonné sous la charge", "à fixer avec le trafic des visiteurs (T-08)", rule="R-WAN")
    add(["EDGE-1"], "COUPURE", "coupure franche", None, rule="R-EDGE1")
    add(["EDGE-1"], "DELAI", "délai ajouté", "20 ms", rule="R-EDGE1")
    add(["EDGE-1"], "PERTE", "perte aléatoire", "5 %", rule="R-EDGE1")
    add(["EDGE-1"], "DEBIT", "débit plafonné", "2 Mb/s", False, "les flux sortants de l'étude restent faibles (paiement, Web d'essai) : plafond non contraignant, comme L42 dans LARGE", rule="R-EDGE1")
    add(["EDGE-2"], "COUPURE", "coupure franche (route de secours)", None, rule="R-EDGE2")
    for f in ("DELAI", "PERTE", "DEBIT"):
        add(["EDGE-2"], f, "dégradation", None, False, "aucun trafic sur la route de secours en régime normal : aucun effet observable", rule="R-EDGE2")
    add(["TRUNK"], "COUPURE", "coupure franche", None, rule="R-TRUNK")
    for f in ("DELAI", "PERTE"):
        add(["TRUNK"], f, "dégradation", None, False, "trafic de contrôle seulement : sans effet métier, et une perte sur les BPDU a déplacé l'arbre dans LARGE (phase 3)", rule="R-TRUNK")
    add(["TRUNK"], "DEBIT", "plafond", None, False, "congestion entre switches exclue : perte de BPDU par saturation (LARGE phase 3)", rule="R-TRUNK")
    up1, up2 = ids("uplink"), ids("uplink-backup")
    add(up1, "COUPURE", "coupure franche", None, rule="R-UP1")
    add(up1, "DELAI", "délai ajouté", "20 ms", rule="R-UP1")
    add(up1, "PERTE", "perte aléatoire", "3 %", rule="R-UP1")
    add(up1, "DEBIT", "plafond", None, False, "congestion entre switches exclue : perte de BPDU par saturation (LARGE phase 3)", rule="R-UP1")
    add(up1, "VLAN_TRUNK", "VLAN métier retiré de la liste autorisée du trunk", None, rule="R-VLAN",
        obj=lambda t: [f"VLAN {v}" for v in sorted({VLAN[h] for h in topo.hosts_behind(t.removeprefix('UP1-'))})])
    add(up2, "COUPURE", "coupure franche d'un lien bloqué", None, rule="R-UP2")
    for f in ("DELAI", "PERTE", "DEBIT"):
        add(up2, f, "dégradation", None, False, "lien bloqué par l'arbre couvrant : une dégradation n'a aucun effet tant qu'il ne transmet pas", rule="R-UP2")
    acc = ids("access")
    add(acc, "COUPURE", "coupure franche", None, rule="R-ACC")
    add(acc, "DELAI", "délai ajouté", "20 ms", rule="R-ACC")
    add(acc, "PERTE", "perte aléatoire", "5 %", rule="R-ACC")
    heavy = [a for a in acc if a.removeprefix("ACC-") in ("CAM-ENTREE", "CAM-PARKING", "CAM-GALERIE", "NVR")]
    add(heavy, "DEBIT", "débit plafonné sous le débit vidéo", "à fixer avec le débit caméra (T-08)", rule="R-ACC-VID")
    add([a for a in acc if a not in heavy], "DEBIT", "plafond", None, False,
        "trafic faible sur ce lien : plafond non contraignant, invisible par conception (comme L42 dans LARGE)", rule="R-ACC")
    # --- nodes
    add(["R-EDGE"], "EXTINCTION", "extinction", None, rule="R-REDGE")
    add(["R-EDGE"], "NAT", "règle de traduction retirée pour une source", None, rule="R-NAT",
        obj=[f"NAT VLAN {v}" for v in (31, 32, 33, 34, 50, 55)] + ["NAT SRV-INFRA"])
    add(["R-EDGE"], "ROUTE", "route de retour 10.20.0.0/16 retirée", None, rule="R-ROUTE", obj="route de retour")
    add(["DSW-1"], "EXTINCTION", "extinction", None, rule="R-DSW1")
    add(["DSW-1"], "TROU_NOIR", "données jetées, liens et contrôle actifs", None, rule="R-DSW1")
    add(["DSW-1"], "SVI", "SVI arrêtée (passerelle du VLAN)", None, rule="R-SVI",
        obj=[f"SVI {v}" for v in (10, 21, 22, 23, 24, 31, 32, 33, 34, 40, 50, 55, 60, 70, 80, 81, 90)])
    add(["DSW-1"], "ROUTE", "route par défaut retirée", None, rule="R-ROUTE", obj="route par défaut")
    add(["DSW-1"], "SERVICE", "relais DHCP arrêté", None, rule="R-RELAIS", obj="relais DHCP")
    add(["DSW-1"], "ACL", "refus ajouté par erreur", None, rule="R-ACL",
        obj=["ACL 81 vers 80", "ACL 81 vers 70", "ACL personnel, intranet", "ACL visiteurs, DHCP"])
    add(["DSW-2"], "EXTINCTION", "extinction", None, rule="R-DSW2")
    add(["DSW-2"], "TROU_NOIR", "trou noir", None, False, "à définir pour un switch de niveau 3 de secours (T-07) ; sans trafic en régime normal, aucune signature au-delà de l'extinction", rule="R-DSW2")
    sw = [n["id"] for n in nodes if n["kind"] == "switch"]
    add(sw, "EXTINCTION", "extinction", None, rule="R-SW")
    add(sw, "TROU_NOIR", "données jetées, liens actifs", None, rule="R-SW")
    hosts = [n["id"] for n in nodes if n["kind"] in ("pos", "pc", "server", "ap", "camera", "printer", "gateway")]
    add(hosts, "EXTINCTION", "extinction", None, rule="R-HOTE")
    add(["SRV-INFRA"], "SERVICE", "service arrêté", None, rule="R-SVC", obj=["DHCP", "DNS"])
    add(["SRV-APP"], "SERVICE", "service arrêté", None, rule="R-SVC", obj="Web")
    add(["NVR"], "SERVICE", "service arrêté", None, rule="R-SVC", obj="service d'enregistrement")
    add(["IOT-GW"], "SERVICE", "application réseau du contrôleur arrêtée", None, rule="R-SVC",
        obj="application du contrôleur")
    add(["CAM-ENTREE", "CAM-PARKING", "CAM-GALERIE"], "SERVICE", "flux vidéo arrêté, caméra allumée", None,
        rule="R-SVC", obj="flux vidéo")
    return R


# --------------------------------------------------------------------------------------------------------
CONFUSIONS = {
    "R-ACC": lambda t, s: ([f"extinction de {t.removeprefix('ACC-')} (groupe hôte ≡ lien d'accès, distinct seulement par G3)",
                            f"panne du port de {s['switch']}"] if s["fam"] == "COUPURE" else
                           [f"lenteur ou charge de {t.removeprefix('ACC-')} ou du service qu'il joint",
                            f"même dégradation sur UP1-{s['switch']} quand {t.removeprefix('ACC-')} est le seul hôte actif de la zone"]),
    "R-ACC-VID": lambda t, s: ["débit vidéo de la caméra réduit à la source (réglage)", "saturation du NVR"],
    "R-HOTE": lambda t, s: [f"coupure de ACC-{t}", f"arrêt du seul service applicatif de {t} (si l'hôte en a un)"],
    "R-SVC": lambda t, s: [f"extinction de {t} ou coupure de ACC-{t} (mais l'hôte répond encore aux sondes et ses compteurs restent actifs)",
                           "règle d'accès qui refuse ce service", "erreur de configuration du service"],
    "R-UP1": lambda t, s: ([f"extinction ou trou noir de {s['switch']} (dans la VM, sans secours, mêmes usages coupés)",
                            f"coupure de tous les liens d'accès de {s['switch']}", "panne sur DSW-1 limitée à ce port"]
                           if s["fam"] == "COUPURE" else
                           [f"même dégradation sur chacun des liens d'accès actifs de {s['switch']}",
                            "dégradation sur un lien commun aux flux (UP1 du switch du serveur, EDGE-1)",
                            "lenteur des serveurs joints"]),
    "R-VLAN": lambda t, s: ["SVI du même VLAN arrêtée (pour les flux routés)", "règle d'accès qui refuse ce VLAN",
                            "coupure des liens d'accès de ce VLAN"],
    "R-UP2": lambda t, s: ["coupure d'un autre uplink de secours : les 8 forment un groupe ambigu",
                           "aucune panne (signature nulle sans X-CTRL)"],
    "R-TRUNK": lambda t, s: ["extinction de DSW-2 : DSW-2 répond encore aux sondes si seul le trunk est coupé",
                             "panne de l'annonce de passerelle"],
    "R-EDGE2": lambda t, s: ["aucune panne : invisible sans sonde de bordure (HC-10)"],
    "R-EDGE1": lambda t, s: (["extinction de R-EDGE", "route par défaut retirée de DSW-1", "coupure du WAN"]
                             if s["fam"] == "COUPURE" else ["même dégradation sur le WAN (signature identique vue de l'intérieur)"]),
    "R-WAN": lambda t, s: (["panne chez le fournisseur ou du service externe (hors candidats, HC-09)",
                            "extinction de R-EDGE", "route de retour retirée"] if s["fam"] == "COUPURE" else
                           ["même dégradation sur EDGE-1", "dégradation chez le fournisseur ou lenteur du service externe (hors candidats)"]),
    "R-REDGE": lambda t, s: ["coupure d'EDGE-1 ou du WAN", "route de retour retirée"],
    "R-NAT": lambda t, s: ["règle d'accès qui refuse la sortie de ce VLAN", "SVI du VLAN arrêtée (mais l'interne marche encore)",
                           "panne du service externe (hors candidats)"],
    "R-ROUTE": lambda t, s: ["coupure d'EDGE-1 ou du WAN", "extinction de R-EDGE", "toutes les règles NAT absentes"],
    "R-SVI": lambda t, s: ["VLAN retiré du trunk (pour les flux routés)", "règle d'accès qui refuse tout le VLAN",
                           "panne de tous les hôtes du VLAN"],
    "R-ACL": lambda t, s: ["service de destination arrêté", "SVI arrêtée", "erreur de l'application cliente"],
    "R-RELAIS": lambda t, s: ["DHCP de SRV-INFRA arrêté", "règle d'accès qui refuse le DHCP", "coupure d'ACC-SRV-INFRA"],
    "R-DSW1": lambda t, s: ["dans la VM, toute panne qui isole DSW-1", "en conception : bascule HSRP réussie (seule la gestion .2 se tait)"],
    "R-DSW2": lambda t, s: ["coupure du trunk (DSW-2 se tait aussi pour les sondes passant par lui ?) [à prédire, T-17]",
                           "aucune panne pour les usages (DSW-2 ne porte rien)"],
    # pilot P3 (phase 4.3): the G2 counters separate them; the usages alone do not
    "R-SW": lambda t, s: ["trou noir ≡ extinction du même switch pour les usages ; séparés par les compteurs G2 (pilote P3 : "
                          "le trou noir garde des entrées sans sortie sur ses ports, l'extinction les rend muets)",
                          f"coupure de UP1-{t} (dans la VM, sans secours)",
                          "coupure de tous ses liens d'accès"],
}

PILOT_SIGNALS = {
    "R-ACC": ["le compteur du port côté switch tombe-t-il à 0 en moins d'une fenêtre ?",
              "à 5 % de perte, combien de reprises applicatives avant échec (paiement, image, commande) ?"],
    "R-ACC-VID": ["débit réel d'une caméra et de l'enregistrement (T-08) avant de fixer le plafond"],
    "R-HOTE": ["l'extinction d'un pont OVS (AP) se distingue-t-elle de la coupure de son lien par les compteurs seuls ?"],
    "R-SVC": [                       # the DHCP question is answered by pilot P5 (phase 4.3)
              "le NVR arrêté renvoie-t-il un refus TCP (visible) ou un silence ?",
              "après l'arrêt du contrôleur IOT-GW, le badge local fonctionne-t-il toujours (attendu : oui) ?"],
    "R-UP1": ["dans la VM, la coupure de UP1 isole tout le switch : les usages des autres zones restent-ils intacts ?",
              "avec X-REDOND, durée de reconvergence vue par les rapports de position du parking (période 2 s)"],
    "R-VLAN": ["un seul VLAN coupé sur UP1-SW-SEC : la vidéo (80) continue-t-elle pendant que la consultation et la commande (81) échouent ?"],
    "R-UP2": ["avec X-REDOND et X-CTRL, la disparition des BPDU sur un seul uplink de secours est-elle mesurable par fenêtre ?"],
    "R-TRUNK": ["avec X-REDOND, quel uplink de secours se met à porter le contrôle (prédiction T-17) ?"],
    "R-EDGE2": ["avec X-SONDE-BORD, la sonde vers 10.255.0.6 suffit-elle à voir la coupure ?"],
    "R-EDGE1": ["le NAT garde-t-il ses entrées de suivi après une coupure courte ?"],
    "R-WAN": ["à 5 % de perte, le paiement HTTP réussit-il avec reprises TCP (délai) ou échoue-t-il ?"],
    "R-REDGE": [],
    "R-NAT": ["le compteur de la règle NAT restante continue-t-il à monter pour les autres VLAN ?",
              "le paiement échoue-t-il par délai d'attente ou par refus ?"],
    "R-ROUTE": ["une route de retour absente se voit-elle à R-EDGE (paquets sortants sans réponse) dans les compteurs ?"],
    "R-SVI": ["une SVI arrêtée renvoie-t-elle un ICMP d'inaccessibilité aux clients, ou rien ?",
              "les échanges commutés dans le même VLAN (vidéo 80) continuent-ils quand la SVI 80 est arrêtée ?"],
    "R-ACL": ["le refus produit-il un ICMP code 13 visible côté client, comme le refus visiteur de l'essai Wi-Fi ?"],
    "R-RELAIS": [],                  # pilot P5 (phase 4.3): yes, only their renewal fails
    "R-DSW1": ["dans la VM, l'extinction de DSW-1 arrête tout : utile seulement comme contrôle d'extrémité ; la bascule demande X-REDOND"],
    "R-DSW2": ["avec X-SUP, la sonde vers 10.20.90.3 est-elle le seul signal ?"],
    "R-SW": [],                      # answered by pilot P3 (phase 4.3): yes, inputs without outputs
}


def build(inv: dict) -> dict:
    topo = Topo(inv)
    cands = {c["id"]: c for c in topo.candidates()}
    scen = []
    counter = collections.Counter()
    for r in rules(topo):
        t = r["target"]
        if t not in cands:
            continue
        el = cands[t]
        fam = r["family"]
        obj = r["object"]
        is_link = el["element"] == "lien"
        sw = topo.access_switch(t.removeprefix("ACC-")) if t.startswith("ACC-") else (
            t.removeprefix("UP1-") if t.startswith("UP1-") else t)
        # prerequisites (extensions) for emulation
        prereq = []
        built = t in (VM_LINKS if is_link else VM_NODES)
        if not built:
            if t in ("DSW-2", "TRUNK", "EDGE-2") or t.startswith("UP2-"):
                prereq.append("X-REDOND")
            else:
                prereq.append("X-HOTES" if t != "PC-IT" else "X-SUP")
        if fam == "SVI" and int(obj.split()[-1]) not in VM_SVI:
            prereq.append("X-SVI")
        if fam == "VLAN_TRUNK" and built and not any(
                h in VM_NODES for h in topo.hosts_behind(sw) if VLAN[h] == int(obj.split()[-1])):
            prereq.append("X-HOTES")          # no emulated host in that VLAN behind the switch
        if fam == "NAT" and obj.split()[-1] in ("32", "33", "34"):
            prereq.append("X-HOTES")          # POS-B to POS-D are not built; 33 and 34 are not even in ACL 10 yet
        impact = usage_impact(topo, t, fam, obj)
        design_usages = {k: v for k, v in impact["conception"].items() if not k.endswith("#note")}
        vm_usages = impact["vm"]
        if fam == "PERTE" and built and not vm_usages and any(
                f["vm"] for u in design_usages for f in USAGES[u]["flows"]):
            prereq.append("X-CHARGE")         # emulated flows cross the target, but none carries enough traffic
        # measures
        m = set()
        for u in design_usages:
            m.add(USAGES[u]["measure"])
        if fam in ("COUPURE", "EXTINCTION", "TROU_NOIR", "DELAI", "PERTE", "DEBIT", "VLAN_TRUNK"):
            m.add("CNT-IF")
        if t in ("WAN", "EDGE-1", "R-EDGE") or fam in ("NAT", "ROUTE"):
            m.add("CNT-NAT")
        if fam == "ACL":
            m.add("CNT-ACL")
        if fam in ("SERVICE",) or obj in ("relais DHCP",):
            m.add("LOG-SVC")
        if t in ("EDGE-2", "R-EDGE", "WAN", "EDGE-1"):
            m.add("SONDE-BORD")
        if not t.startswith("UP2-") and t not in ("EDGE-2",):
            m.add("SONDE-IT")
        if fam in ("COUPURE", "EXTINCTION", "TROU_NOIR") and (t.startswith(("UP1-", "UP2-")) or t in ("TRUNK", "DSW-2", "DSW-1")
                                                            or (el["kind"] == "switch")):
            m.add("CTRL")
        if t in ("PC-IT", "ACC-PC-IT", "SW-OPS", "UP1-SW-OPS"):
            m.add("SONDE-2")
        measures = sorted(m)
        vm_measures = [x for x in measures if MEASURES[x][1] != "extension"]
        # VM-testable: emulable today and at least one effect seen by a measure available in the VM
        # testable today: emulable without extension AND an emulated usage is touched (otherwise nothing moves)
        vm_ok = r["retained"] and not prereq and bool(vm_usages)
        # observability class in the design topology, from the channels that can see the fault
        if design_usages:
            obs = "usages"
        elif "SONDE-IT" in measures:
            obs = "sondes de supervision seulement"
        elif t.startswith("UP2-"):
            obs = "trafic de contrôle seulement"
        else:
            obs = "sonde de bordure seulement"
        code = {"COUPURE": "CUT", "DELAI": "DLY", "PERTE": "LOSS", "DEBIT": "RATE", "EXTINCTION": "OFF",
                "TROU_NOIR": "BH", "VLAN_TRUNK": "VLAN", "SVI": "SVI", "ROUTE": "RTE", "NAT": "NAT", "ACL": "ACL",
                "SERVICE": "SVC"}[fam]
        sid = f"F-{code}-{t}" + (f"-{obj.replace(' ', '_').replace(',', '')}" if obj else "")
        counter[sid] += 1
        s = {
            "id": sid,
            "regle": r["rule"],
            "retenu": r["retained"],
            "exclusion": r["exclusion"],
            "zone": el["zone"], "role": role(el), "type": "lien" if is_link else "nœud",
            "verite_terrain": {
                "cible": t, "objet": obj, "famille": fam, "mode": r["mode"], "parametre": r["param"],
                "mecanisme_vm": mechanism(t, fam, obj, r["param"], is_link, prereq),
                "phases": "fenêtres saines, en panne, de récupération (découpage à fixer au pilote, Q-13)",
            },
            "usages_touches": {"conception": impact["conception"], "vm": vm_usages},
            "diagnostic": {"mesures": measures, "mesures_vm": vm_measures, "exclues": "G3"},
            "confusions": CONFUSIONS[r["rule"]](t, {"switch": sw, "fam": fam}) if r["retained"] else [],
            "prerequis": prereq,
            "testable_vm": vm_ok,
            "observabilite": obs,
            "invisible_par_conception": r["retained"] and obs in ("trafic de contrôle seulement", "sonde de bordure seulement"),
            "signaux_pilote": PILOT_SIGNALS.get(r["rule"], []) if r["retained"] else [],
        }
        scen.append(s)
    dup = [k for k, v in counter.items() if v > 1]
    if dup:
        raise ValueError(f"duplicate scenario ids: {dup}")
    by_id = {x["id"]: x for x in scen}
    for p in PILOTS:
        for sid in p["scenarios"]:
            if sid not in by_id or not by_id[sid]["testable_vm"]:
                raise ValueError(f"pilot {p['id']}: {sid} is not a VM-testable scenario")
    return {"scenarios": scen, "pilotes": PILOTS, "summary": summarize(scen, cands, topo)}


def mechanism(t, fam, obj, param, is_link, prereq) -> str:
    """How the injection is done in the VM (ground truth side only)."""
    if prereq:
        return "à construire d'abord : " + ", ".join(prereq)
    if is_link:
        i = VM_LINKS[t]
        if fam == "COUPURE":
            return f"ip link set {i} down (extrémité côté {'DSW-1' if i.startswith('d1-') else 'switch'})"
        if fam == "VLAN_TRUNK":
            keep = [v for v in VM_TRUNKS[t] if v != int(obj.split()[-1])]
            return f"ovs-vsctl set port {i} trunks=" + ",".join(map(str, [999] + keep))
        q = {"DELAI": f"netem delay {param}", "PERTE": f"netem loss {param}", "DEBIT": f"tbf rate {param}"}[fam]
        return f"tc qdisc add dev {i} root {q} (dans l'espace ou sur l'hôte qui porte {i})"
    ns, br = VM_NODES[t]
    if fam == "EXTINCTION":
        return (f"toutes les interfaces de l'espace {ns} down" if ns and not br else
                f"tous les ports du pont {br} down" + (f", et les interfaces de l'espace {ns}" if ns else ""))
    if fam == "TROU_NOIR":
        return f"ovs-ofctl add-flow {br} 'priority=100,actions=drop' (porteuse et liens restent actifs)"
    if fam == "SVI":
        return f"ip -n {ns} link set d1-svi{obj.split()[-1]} down"
    if fam == "ROUTE":
        return f"ip -n {ns} route del " + ("default" if obj == "route par défaut" else "10.20.0.0/16")
    if fam == "NAT":
        src = "10.20.60.11/32" if obj == "NAT SRV-INFRA" else f"sous-réseau du VLAN {obj.split()[-1]}"
        return f"ip netns exec {ns} iptables -t nat -D POSTROUTING -o re-wan -s <{src}> -j SNAT ..."
    if fam == "ACL":
        return f"ip netns exec {ns} iptables -I <chaîne> : {ACL_RULE[obj]}"
    if fam == "SERVICE":
        return f"arrêt du {SERVICE_PROC.get((t, obj), 'processus ' + str(obj))} (espace {ns})"
    raise ValueError(fam)


MEASURE_EXTENSION = {"SONDE-IT": "X-SUP", "SONDE-BORD": "X-SONDE-BORD", "SONDE-2": "X-SONDE-2", "CTRL": "X-CTRL",
                     "APP-POSTES": "X-FLUX"}


def summarize(scen: list[dict], cands: dict, topo: Topo) -> dict:
    ret = [s for s in scen if s["retenu"]]
    vm = [s for s in ret if s["testable_vm"]]
    with_ret = {s["verite_terrain"]["cible"] for s in ret}
    with_vm = {s["verite_terrain"]["cible"] for s in vm}
    matrix = collections.defaultdict(lambda: collections.defaultdict(lambda: [0, 0]))
    for s in ret:
        cell = matrix[(s["zone"], s["role"])][s["verite_terrain"]["famille"]]
        cell[0] += 1
        cell[1] += s["testable_vm"]
    targets = collections.defaultdict(lambda: {"inventoriees": 0, "avec_scenario": 0, "testables_vm": 0})
    for c in cands.values():
        k = (c["zone"], role(c))
        targets[k]["inventoriees"] += 1
        targets[k]["avec_scenario"] += c["id"] in with_ret
        targets[k]["testables_vm"] += c["id"] in with_vm
    ext = collections.Counter(p for s in ret for p in s["prerequis"])
    seen = collections.Counter(MEASURE_EXTENSION[x] for s in ret for x in s["diagnostic"]["mesures"] if x in MEASURE_EXTENSION)
    only = collections.Counter()
    for s in ret:     # scenarios whose effect no usage shows: the extension measure is then their main channel
        if not s["usages_touches"]["conception"]:
            for x in s["diagnostic"]["mesures"]:
                if x in MEASURE_EXTENSION:
                    only[MEASURE_EXTENSION[x]] += 1
    return {
        "elements_topologie": len(topo.nodes) + len(topo.links),
        "cibles_inventoriees": len(cands),
        "cibles_avec_scenario_retenu": len(with_ret),
        "cibles_testables_vm": len(with_vm),
        "cibles_sans_scenario": sorted(set(cands) - with_ret),
        "hors_candidats": sorted([n for n, x in topo.nodes.items() if not x["candidate"]] +
                                 [l for l, x in topo.links.items() if not x["candidate"]]),
        "locaux_hors_reseau": topo.locals,
        "scenarios_regles": len(scen),
        "scenarios_retenus": len(ret),
        "scenarios_exclus": len(scen) - len(ret),
        "scenarios_testables_vm": len(vm),
        "scenarios_invisibles_par_conception": sum(s["invisible_par_conception"] for s in ret),
        "retenus_par_famille": dict(sorted(collections.Counter(s["verite_terrain"]["famille"] for s in ret).items())),
        "testables_vm_par_famille": dict(sorted(collections.Counter(s["verite_terrain"]["famille"] for s in vm).items())),
        "retenus_par_usage": dict(sorted(collections.Counter(u for s in ret for u in s["usages_touches"]["conception"]
                                                             if not u.endswith("#note")).items())),
        "extensions_requises": {k: {"description": EXTENSIONS[k], "scenarios_debloques": ext[k],
                                    "scenarios_mieux_observes": seen[k], "scenarios_sans_usage_touche_observes": only[k]}
                                for k in EXTENSIONS},
        "matrice": [{"zone": z, "role": r, "familles": {f: {"retenus": v[0], "testables_vm": v[1]} for f, v in sorted(fams.items())},
                     **targets[(z, r)]} for (z, r), fams in sorted(matrix.items(), key=lambda kv: (list(ZONES).index(kv[0][0]), kv[0][1]))],
        "cibles_par_zone_role": [{"zone": z, "role": r, **v} for (z, r), v in sorted(targets.items(), key=lambda kv: (list(ZONES).index(kv[0][0]), kv[0][1]))],
    }


# --------------------------------------------------------------------------------------------------------
FAM_ORDER = list(FAMILIES)
USAGE_SHORT = {"PAIEMENT": "paiement", "VIDEO": "vidéo", "CONSULTATION": "consultation", "PARKING": "parking",
               "WIFI_VISITEURS": "Wi-Fi visiteurs", "WIFI_PERSONNEL": "Wi-Fi personnel", "SUPERVISION": "supervision",
               "ADMINISTRATION": "administration", "COMMERCE": "boutiques"}


def _usages(d: dict) -> str:
    parts = []
    for u, v in d.items():
        if u.endswith("#note"):
            continue
        txt = f"{USAGE_SHORT[u]} ({', '.join(v)})" if v and v != [u] else USAGE_SHORT[u]
        parts.append(txt)
    note = next((v for k, v in d.items() if k.endswith("#note")), None)
    s = "; ".join(parts) or "aucun"
    return s + (f" — {note}" if note else "")


def markdown(cat: dict) -> str:
    s = cat["summary"]
    L = ["# Catalogue des pannes Enterprise : scénarios et matrice de couverture (généré)", "",
         "**Fichier généré** par `python scripts/build_fault_catalog.py` à partir de l'inventaire v1 et des règles du "
         "script. Ne pas éditer à la main : la méthode, les exclusions, les extensions et les pilotes sont expliqués dans "
         "[`FAULT_CATALOG.md`](FAULT_CATALOG.md). Données complètes, un scénario par entrée : "
         "[`fault_catalog/catalog.json`](fault_catalog/catalog.json).", "",
         "## Comptes", "",
         "| | Nombre |", "|---|---:|",
         f"| Éléments filaires de la topologie v1 | {s['elements_topologie']} |",
         f"| **Cibles inventoriées** (candidats, hors {', '.join(s['hors_candidats'])}) | **{s['cibles_inventoriees']}** |",
         f"| **Cibles avec au moins un scénario retenu** | **{s['cibles_avec_scenario_retenu']}** |",
         f"| **Cibles testables dans la VM actuelle** | **{s['cibles_testables_vm']}** |",
         f"| Scénarios produits par les règles | {s['scenarios_regles']} |",
         f"| Scénarios retenus | {s['scenarios_retenus']} |",
         f"| Scénarios exclus (raison dans la colonne « Exclusion ») | {s['scenarios_exclus']} |",
         f"| Scénarios retenus testables dans la VM actuelle | {s['scenarios_testables_vm']} |",
         f"| Scénarios retenus invisibles par conception (étiquetés) | {s['scenarios_invisibles_par_conception']} |", "",
         "| Famille | Retenus | Testables VM |", "|---|---:|---:|"]
    for f in FAM_ORDER:
        L.append(f"| {FAMILIES[f][0]} (`{f}`) | {s['retenus_par_famille'].get(f, 0)} | {s['testables_vm_par_famille'].get(f, 0)} |")
    L += ["", "| Extension | Ce qu'elle ajoute | Scénarios à émuler qu'elle débloque | Scénarios qu'elle observe | dont sans usage touché |",
          "|---|---|---:|---:|---:|"]
    for k, v in s["extensions_requises"].items():
        L.append(f"| `{k}` | {v['description']} | {v['scenarios_debloques']} | {v['scenarios_mieux_observes']} | "
                 f"{v['scenarios_sans_usage_touche_observes']} |")
    L += ["", "## Matrice zone × rôle × famille de panne", "",
          "Chaque case donne **retenus / testables dans la VM**. Les trois dernières colonnes comptent les **cibles** : "
          "inventoriées, avec au moins un scénario retenu, testables dans la VM.", ""]
    fams = [f for f in FAM_ORDER if s["retenus_par_famille"].get(f)]
    L.append("| Zone | Rôle | " + " | ".join(f"`{f}`" for f in fams) + " | Cibles | Avec scénario | Testables VM |")
    L.append("|---|---|" + "---:|" * (len(fams) + 3))
    tot = collections.Counter()
    for row in s["matrice"]:
        cells = []
        for f in fams:
            c = row["familles"].get(f)
            cells.append(f"{c['retenus']} / {c['testables_vm']}" if c else "")
        L.append(f"| {ZONES[row['zone']]} | {row['role']} | " + " | ".join(cells) +
                 f" | {row['inventoriees']} | {row['avec_scenario']} | {row['testables_vm']} |")
        for k in ("inventoriees", "avec_scenario", "testables_vm"):
            tot[k] += row[k]
    L.append("| **Total** | | " + " | ".join(
        f"**{s['retenus_par_famille'].get(f, 0)} / {s['testables_vm_par_famille'].get(f, 0)}**" for f in fams) +
             f" | **{tot['inventoriees']}** | **{tot['avec_scenario']}** | **{tot['testables_vm']}** |")
    L += ["", "## Scénarios par zone", "",
          "Colonnes :",
          "- **Vérité terrain** : cible exacte, objet, famille et mode injectés. Elle n'est jamais une entrée du diagnostic ;",
          "- **Usages touchés** : en conception (topologie v1 complète) ; puis dans la VM actuelle ;",
          "- **Mesures** : celles que le diagnostic peut utiliser ; en *italique* celles qui demandent une extension. "
          f"Toujours exclues : {EXCLUDED_MEASURES}",
          "- **Prérequis** : extensions nécessaires pour émuler le scénario (vide : faisable dans la VM actuelle).", ""]
    by_zone = collections.defaultdict(list)
    for sc in cat["scenarios"]:
        by_zone[sc["zone"]].append(sc)
    for z in ZONES:
        if z not in by_zone:
            continue
        rows = by_zone[z]
        L += [f"### {ZONES[z]}", "",
              "| ID | Vérité terrain : cible, objet, famille, mode | Usages touchés : conception | Usages touchés : VM | Mesures | Causes de même signature | Prérequis | VM |",
              "|---|---|---|---|---|---|---|---|"]
        for sc in rows:
            if not sc["retenu"]:
                continue
            v = sc["verite_terrain"]
            mm = ", ".join(x if MEASURES[x][1] != "extension" else f"*{x}*" for x in sc["diagnostic"]["mesures"])
            tgt = v["cible"] + (f" / {v['objet']}" if v["objet"] else "")
            mode = v["mode"] + (f", {v['parametre']}" if v["parametre"] else "")
            inv = " ; invisible par conception" if sc["invisible_par_conception"] else ""
            L.append(f"| `{sc['id']}` | **{tgt}** — `{v['famille']}`, {mode}{inv} | {_usages(sc['usages_touches']['conception'])} | "
                     f"{_usages(sc['usages_touches']['vm']) if sc['usages_touches']['vm'] else '—'} | {mm} | "
                     f"{'<br>'.join(sc['confusions'])} | {', '.join(sc['prerequis']) or '—'} | {'oui' if sc['testable_vm'] else 'non'} |")
        ex = [sc for sc in rows if not sc["retenu"]]
        if ex:
            L += ["", "Exclus :", ""]
            grouped = collections.defaultdict(list)
            for sc in ex:
                grouped[(sc["verite_terrain"]["famille"], sc["exclusion"])].append(sc["verite_terrain"]["cible"])
            for (f, why), ts in grouped.items():
                L.append(f"- `{f}` sur {', '.join(ts)} : {why}.")
        L.append("")
    L += ["## Pilotes de la phase 4.3", "", "Constats : [FAULT_PILOTS_4_3.md](FAULT_PILOTS_4_3.md).", "",
          "| Pilote | Scénarios | But | À vérifier | Constat |", "|---|---|---|---|---|"]
    for p in cat["pilotes"]:
        L.append(f"| {p['id']} | " + ", ".join(f"`{x}`" for x in p["scenarios"])
                 + f" | {p['but']} | {p['a_verifier']} | {p['constat_4_3']} |")
    L += ["", "## Signaux à vérifier en pilote, par règle", ""]
    for rule, sig in PILOT_SIGNALS.items():
        if sig:
            L.append(f"- `{rule}` : " + " ; ".join(sig))
    L += ["", "## Mesures", "", "| ID | Mesure | Disponibilité | Usage par le diagnostic |", "|---|---|---|---|"]
    lab = {"vm": "VM, déjà collectée", "vm_a_collecter": "VM, collecte à ajouter", "extension": "extension"}
    for k, (d, a, u) in MEASURES.items():
        L.append(f"| `{k}` | {d} | {lab[a]} | {u} |")
    L.append("")
    return "\n".join(L)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    cat = build(read_inventory())
    cat = {"version": "phase 4.3", "familles": {k: {"libelle": v[0], "couche": v[1], "moteur": v[2], "mecanisme_vm": v[3]}
                                                 for k, v in FAMILIES.items()},
           "mesures": {k: {"libelle": d, "disponibilite": av, "diagnostic": u} for k, (d, av, u) in MEASURES.items()},
           "mesures_exclues": EXCLUDED_MEASURES, "extensions": EXTENSIONS,
           "usages": {k: {"libelle": v["label"], "mesure": v["measure"],
                          "flux": [{"id": f["id"], "chemin": f["path"], "dependances": [list(d) for d in f["deps"]],
                                    "dans_la_vm": f["vm"]} for f in v["flows"]]} for k, v in USAGES.items()},
           **cat}
    text = {OUT_JSON: json.dumps(cat, ensure_ascii=False, indent=1) + "\n", OUT_MD: markdown(cat)}
    if a.check:
        stale = [p.name for p, t in text.items() if not p.exists() or p.read_text(encoding="utf-8") != t]
        print("stale: " + ", ".join(stale) if stale else "up to date")
        return 1 if stale else 0
    for p, t in text.items():
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(t, encoding="utf-8", newline="\n")
        print(f"wrote {p.relative_to(REPO).as_posix()}")
    s = cat["summary"]
    print({k: s[k] for k in ("cibles_inventoriees", "cibles_avec_scenario_retenu", "cibles_testables_vm",
                             "scenarios_retenus", "scenarios_testables_vm", "scenarios_invisibles_par_conception")})
    return 0


if __name__ == "__main__":
    sys.exit(main())
