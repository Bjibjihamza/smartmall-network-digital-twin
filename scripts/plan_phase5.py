#!/usr/bin/env python3
"""SmartMall Enterprise, phase 4.4: the costed plan of the phase 5 campaign, and its train/test split.

Reads the corrected catalogue and the localiser of scripts/enterprise_diagnostic_inputs.py. Writes
docs/enterprise_study/phase5_plan/plan.json (or checks it with --check). Nothing runs in the VM here.

    python scripts/plan_phase5.py           # write
    python scripts/plan_phase5.py --check   # 0 when the committed plan is up to date
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
OUT = REPO / "docs" / "enterprise_study" / "phase5_plan" / "plan.json"

import importlib.util  # noqa: E402

_spec = importlib.util.spec_from_file_location("inputs_for_plan", HERE / "enterprise_diagnostic_inputs.py")
DI = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(DI)

# ---- campaign parameters (decided in FAULT_PROTOCOL_4_4.md)
REPS_PER_SCENARIO = 6          # essais per scenario: 4 for training, 2 for test
TEST_REPS = 2
HEALTHY_ESSAIS = 60            # essais with three healthy windows only (false alarms, baseline)
WINDOWS_PER_ESSAI = 3          # healthy, fault, restored
ESSAI_S = 72                   # measured in 5.1: 71.6 s per essai on average (37 essais), setup, three windows, teardown and check
# families whose VM mechanism and detection were checked by a pilot (4.3, 4.4) or are a plain link/route action
FIRST_WAVE = {"COUPURE", "EXTINCTION", "TROU_NOIR", "VLAN_TRUNK", "SVI", "ROUTE", "NAT", "ACL", "SERVICE", "PERTE"}
LATER = {"DELAI": "aucun pilote : intensité à fixer par un balayage comme pour la perte (P7)",
         "DEBIT": "aucun pilote ; le débit réel des flux n'est pas encore mesuré (T-08)"}
PROFILES = {
    "T1": "niveau bas (scripts/enterprise_campaign.py --profil bas) : dans chaque fenêtre, une transaction de POS-A, le "
          "flux vidéo continu (2 images/s), une consultation, une commande de barrière, les rapports de position (toutes "
          "les 2 s), un badge local, un nouveau visiteur (adresse MAC neuve) qui demande un bail, le membre du personnel "
          "qui renouvelle son bail puis interroge le DNS, l'intranet et le web une fois",
    "T2": "niveau haut (--profil haut) : T1 avec quatre transactions de POS-A, trois consultations et trois répétitions "
          "DNS/HTTP du personnel par fenêtre",
}
# the six repetitions of a scenario: half at each level, inside every part (train 2+2, test_A 1+1, test_B 3+3)
LEVELS = ["T1", "T2"]


def h(x: str) -> int:
    return int(hashlib.sha1(x.encode()).hexdigest()[:8], 16)


def synth(p: dict, base_median: float = 0.002) -> dict:
    """The observation a scenario predicts (minimal form: required effects only)."""
    unavailable = set(p["indisponibles"])
    src = {"PAIEMENT:POS-A": "U-PAY", "VIDEO:CAM-ENTREE": "U-VID", "CONSULTATION:PC-SEC": "U-CONS",
           "PARKING:commande": "U-PARK-CMD", "PARKING:rapports": "U-PARK-RAP",
           "WIFI_VISITEURS:AP-GUEST-A:dhcp": "U-WIFI-V", "WIFI_VISITEURS:AP-GUEST-A:web": "U-WIFI-V",
           "WIFI_PERSONNEL:dhcp-dns": "U-WIFI-P", "WIFI_PERSONNEL:intranet": "U-WIFI-P", "WIFI_PERSONNEL:web": "U-WIFI-P"}
    deg = p["famille"] in ("DELAI", "PERTE", "DEBIT")
    st = {}
    for f, s in src.items():
        if s in unavailable:
            st[f] = None
        elif f in p["touches"]:
            st[f] = "degrade" if deg else "ko"
        else:
            st[f] = "ok"
    if st["WIFI_PERSONNEL:dhcp-dns"] == "ko" and p["famille"] == "SERVICE" and p.get("_objet") in ("DHCP", "relais DHCP"):
        st["WIFI_PERSONNEL:dhcp-dns"] = "ko"       # the renewal of T1 fails
    parts = [st["PARKING:commande"], st["PARKING:rapports"]]
    st["PARKING:PC-SEC"] = None if parts == [None, None] else ("ko" if "ko" in parts else "ok")
    first = next((f for f in ("PARKING:commande", "CONSULTATION:PC-SEC", "PAIEMENT:POS-A") if st.get(f) == "ko"), None)
    forms = {f: None for f in ("PAIEMENT:POS-A", "CONSULTATION:PC-SEC", "PARKING:commande")}
    nat = p["nat_nul_svi_active"]
    return {"flux": st, "indisponibles": sorted(unavailable - {k for k in unavailable if k.startswith("EQ:")}),
            "equipements_muets": p["equipements_muets"], "liens_muets": sorted(p["liens_doivent_etre_muets"]),
            "entrees_sans_sortie": p["entrees_sans_sortie"], "nat_nul": [nat] if nat else [],
            "svi_recoit": {v: True for v in (31, 50, 55, 60, 70, 80, 81)},
            "formes": {**forms, **({first: "refus_immediat"} if p["refus_immediat"] and first else {})},
            "dhcp_sans_reponse": None if {"S-DHCP", "S-RELAIS"} & unavailable else p["dhcp_sans_reponse"],
            "relais_actif": None if "S-RELAIS" in unavailable else not p["relais_muet"],
            "dns_srv_infra_repond": None,
            "accuse_median_s": base_median + (0.02 if p["median_monte"] else 0.0)}


def expected_groups(cat: dict) -> dict:
    """For every VM-testable scenario: the scenarios the localiser could not tell apart from it, a priori."""
    vm = DI.VM()
    F = DI.flows(vm, cat)
    base = set(vm.cables)
    out = {}
    for s in cat["scenarios"]:
        if not s["testable_vm"]:
            continue
        p = DI.predict(s, vm, F, base)
        p["_objet"] = s["verite_terrain"]["objet"]
        o = synth(p)
        out[s["id"]] = DI.localize(o, cat, vm, F, base, 0.002)["causes"]
    return out


def split(scenarios: list[dict], vm_targets: dict) -> dict:
    """Essai-level split. Every window of an essai goes with its essai. Two test sets:
    test_A  the last TEST_REPS essais of every scenario (ranked by a hash of the essai id)
    test_B  every essai of the targets held out (one per role that has at least two VM targets)."""
    by_role = collections.defaultdict(list)
    for t, role in vm_targets.items():
        by_role[role].append(t)
    held = sorted(min(ts, key=lambda t: h("cible:" + t)) for r, ts in by_role.items() if len(ts) >= 2)
    essais = []
    for s in scenarios:
        ids = sorted((f"{s['id']}#{k}" for k in range(1, REPS_PER_SCENARIO + 1)), key=h)
        seen = collections.Counter()
        for rank, e in enumerate(ids):
            if s["verite_terrain"]["cible"] in held:
                part = "test_B"
            else:
                part = "test_A" if rank >= REPS_PER_SCENARIO - TEST_REPS else "entrainement"
            essais.append({"essai": e, "scenario": s["id"], "partie": part, "profil": LEVELS[seen[part] % 2]})
            seen[part] += 1
    seen = collections.Counter()
    for k in range(1, HEALTHY_ESSAIS + 1):
        e = f"SAIN#{k}"
        part = "test_A" if h(e) % 5 == 0 else "entrainement"
        essais.append({"essai": e, "scenario": None, "partie": part, "profil": LEVELS[seen[part] % 2]})
        seen[part] += 1
    return {"cibles_reservees_au_test": held, "essais": essais}


def build(cat: dict) -> dict:
    vm_s = [s for s in cat["scenarios"] if s["testable_vm"]]
    wave1 = [s for s in vm_s if s["verite_terrain"]["famille"] in FIRST_WAVE]
    later = [s for s in vm_s if s["verite_terrain"]["famille"] not in FIRST_WAVE]
    targets = {s["verite_terrain"]["cible"]: s["role"] for s in wave1}
    groups = expected_groups(cat)
    sp = split(wave1, targets)
    parts = collections.Counter(e["partie"] for e in sp["essais"])
    grid = collections.defaultdict(collections.Counter)
    for e in sp["essais"]:
        grid[e["profil"]][e["partie"] + ("_sains" if e["scenario"] is None else "_pannes")] += 1
    n_essais = len(sp["essais"])
    fam = collections.Counter(s["verite_terrain"]["famille"] for s in wave1)
    exact = [s["id"] for s in wave1 if groups[s["id"]] == [s["id"]]]
    amb = {s["id"]: groups[s["id"]] for s in wave1 if groups[s["id"]] != [s["id"]]}
    # extensions: what each one adds, alone, on top of the current VM
    ext = {}
    retained = [s for s in cat["scenarios"] if s["retenu"]]
    for k, d in cat["summary"]["extensions_requises"].items():
        unlocked = [s for s in retained if s["prerequis"] and set(s["prerequis"]) <= {k}]
        tg = {s["verite_terrain"]["cible"] for s in unlocked} - {s["verite_terrain"]["cible"] for s in vm_s}
        ext[k] = {"description": d["description"], "scenarios_debloques_seule": len(unlocked),
                  "cibles_nouvelles_seule": len(tg), "scenarios_mieux_observes": d["scenarios_mieux_observes"],
                  "scenarios_sans_usage_touche_observes": d["scenarios_sans_usage_touche_observes"],
                  "essais_en_plus": len(unlocked) * REPS_PER_SCENARIO,
                  "heures_en_plus": round(len(unlocked) * REPS_PER_SCENARIO * ESSAI_S / 3600, 1)}
    redond_changes = [s["id"] for s in vm_s if s["verite_terrain"]["famille"] in ("COUPURE", "EXTINCTION")
                      and (s["verite_terrain"]["cible"].startswith("UP1-") or s["verite_terrain"]["cible"] == "DSW-1")]
    return {
        "version": "phase 5.1",
        "parametres": {"essais_par_scenario": REPS_PER_SCENARIO, "essais_de_test_par_scenario": TEST_REPS,
                       "essais_sains": HEALTHY_ESSAIS, "fenetres_par_essai": WINDOWS_PER_ESSAI, "duree_essai_s": ESSAI_S},
        "profils_de_trafic": PROFILES,
        "vm_actuelle": {"cibles_testables": len({s["verite_terrain"]["cible"] for s in vm_s}), "scenarios_testables": len(vm_s)},
        "premiere_campagne": {
            "profils": LEVELS,
            "par_profil_et_partie": {p: dict(sorted(c.items())) for p, c in sorted(grid.items())},
            "cibles": len(targets), "scenarios": len(wave1), "par_famille": dict(sorted(fam.items())),
            "reportes": {f: {"scenarios": sum(1 for s in later if s["verite_terrain"]["famille"] == f), "raison": r}
                         for f, r in LATER.items()},
            "essais_en_panne": len(wave1) * REPS_PER_SCENARIO, "essais_sains": HEALTHY_ESSAIS, "essais": n_essais,
            "fenetres": n_essais * WINDOWS_PER_ESSAI, "heures": round(n_essais * ESSAI_S / 3600, 1),
            "partage": dict(sorted(parts.items())), "cibles_reservees_au_test": sp["cibles_reservees_au_test"],
            "localisation_attendue": {"exacte": len(exact), "groupes": len(amb)},
        },
        "groupes_ambigus_attendus": amb,
        "extensions": ext,
        "x_redond_change_la_semantique_de": redond_changes,
        "essais": sp["essais"],
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    plan = build(DI.FP.catalog())
    text = json.dumps(plan, ensure_ascii=False, indent=1) + "\n"
    if a.check:
        ok = OUT.exists() and OUT.read_text(encoding="utf-8") == text
        print("up to date" if ok else "stale")
        return 0 if ok else 1
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text, encoding="utf-8", newline="\n")
    print(json.dumps({k: v for k, v in plan.items() if k not in ("essais", "groupes_ambigus_attendus")}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
