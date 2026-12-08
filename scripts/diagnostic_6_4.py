#!/usr/bin/env python3
"""SmartMall Enterprise, phase 6.4: diagnostic of one collector window with the model frozen in phase 6.3.

    python scripts/diagnostic_6_4.py diagnose fenetre.json        # one JSON window -> one JSON diagnostic
    python scripts/diagnostic_6_4.py diagnose fenetres.jsonl      # one window per line -> one diagnostic per line
    python scripts/diagnostic_6_4.py diagnose -                   # same, from standard input
    python scripts/diagnostic_6_4.py demo                         # the three examples of data/examples/diagnostic_6_4/
    python scripts/diagnostic_6_4.py schema                       # prints the JSON contract (docs/enterprise_study/diagnostic_6_4.schema.json)

From Python:

    from diagnostic_6_4 import Diagnostician
    d = Diagnostician()                 # loads and checks the frozen artefacts once
    out = d.diagnose(window)            # dict, never raises on a bad window: see out["statut"]

Inputs: the window as the collector gives it (the `entrees` record of the 5.2 dataset): `duree_s`, `disponible`,
`mesures`, and optionally the opaque identifiers `fenetre` and `essai`. Nothing else is accepted: no ground truth,
no scenario, no partition. Inference reads only the frozen artefacts of data/results/enterprise_6_3/fige/ (whose
SHA-256 are checked against their manifest), the fault catalogue and the VM topology; it never opens the dataset.

The model, its threshold and the 14 indistinguishable pairs are those frozen in commit 8fa3958. Nothing here is
fitted or tuned.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
import time
from pathlib import Path

import joblib
import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
FROZEN = REPO / "data" / "results" / "enterprise_6_3" / "fige"
EXAMPLES = REPO / "data" / "examples" / "diagnostic_6_4"
SCHEMA = REPO / "docs" / "enterprise_study" / "diagnostic_6_4.schema.json"

_spec = importlib.util.spec_from_file_location("model_6_3_for_6_4", HERE / "model_6_3.py")
M3 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(M3)
T2, T1, DI = M3.T2, M3.T1, M3.DI

CONTRACT = "smartmall-diagnostic/1"
MODEL_VERSION = "enterprise-6.3"
FREEZE_COMMIT = "8fa3958"
TOP_K = 3

# ------------------------------------------------------------------------------------------------ input contract
# kinds: "int" integer >= 0; "num?" number or null; "bool?" boolean or null; "str?" string or null
FIELDS = {
    "U-PAY": {"tentatives": "int", "reussies": "int", "echec_forme": "str?", "echec_delai_s": "num?"},
    "U-VID": {"images_produites": "int", "images_accusees": "int", "echecs_envoi": "int", "accuse_median_s": "num?",
              "accuse_max_s": "num?", "accuses_au_dela_0_15_s": "int", "accuses_au_dela_0_5_s": "int"},
    "S-NVR": {"images_enregistrees": "int"},
    "U-CONS": {"tentatives": "int", "reussies": "int", "echec_forme": "str?", "echec_delai_s": "num?", "age_s": "num?"},
    "U-PARK-CMD": {"tentatives": "int", "reussies": "int", "echec_forme": "str?", "echec_delai_s": "num?"},
    "U-PARK-RAP": {"rapports_recus": "int", "plus_long_silence_s": "num?"},
    "S-IOTGW": {"commandes_recues": "int", "badge_local_accepte": "bool?"},
    "U-WIFI-V": {"bail": "bool?", "bail_s": "num?", "dns": "bool?", "web": "bool?", "intranet_refuse": "bool?"},
    "U-WIFI-P": {"adresse": "bool?", "renouvellement": "bool?", "dns_interne": "bool?", "dns_externe": "bool?",
                 "intranet": "bool?", "web": "bool?"},
    "S-DHCP": {"dhcp_requetes": "int", "dhcp_reponses": "int", "dns_requetes": "int", "dns_reponses": "int"},
    "S-RELAIS": {"relayees_vlan_50": "int", "relayees_vlan_55": "int"},
    "S-INTRANET": {"requetes": "int"},
}
COUNTER_SOURCES = ("CNT-IF", "CNT-NAT", "CNT-ACL")
SOURCES = list(FIELDS) + list(COUNTER_SOURCES)
IF_FIELDS = ("rx_packets", "tx_packets")
IF_OPTIONAL = ("rx_bytes", "rx_errors", "tx_bytes", "tx_errors")
TOP_KEYS_REQUIRED = ("duree_s", "disponible", "mesures")
TOP_KEYS_OPTIONAL = ("fenetre", "essai")
# limits of the training part (957 windows of 5.2): beyond them the model would extrapolate
WINDOW_S = (15.0, 17.0)                 # windows of the campaign last 16.0 to 16.1 s; the counters depend on it
MAX_SOURCES_UNAVAILABLE = 11            # at most 11 of the 15 sources unavailable in one training window
MAX_INTERFACES_UNMEASURED = 21          # at most 21 of the 42 interfaces without counters in one training window
TRUTH_FIELDS = {"scenario", "scenario_de_l_essai", "etiquette", "partie", "profil", "essai_plan", "verite", "cause",
                "cible", "famille", "retablissement_effectif", "dossier"}

SCORE_NOTES = {
    "detection": "sortie de la régression logistique figée (classes équilibrées à l'entraînement) ; à comparer au "
                 "seuil, ce n'est pas une probabilité calibrée de panne",
    "causes": "moyenne, sur les 200 arbres de la forêt figée, de l'estimation que la cause est la bonne ; chaque cause "
              "est notée à part, les scores ne somment pas à 1 et ne sont pas des probabilités calibrées",
}


def _is_int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool) and v >= 0


def _is_num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and np.isfinite(v)


def _check_kind(v, kind: str) -> bool:
    if kind == "int":
        return _is_int(v)
    if v is None:
        return True
    return {"num?": _is_num, "bool?": lambda x: isinstance(x, bool), "str?": lambda x: isinstance(x, str)}[kind](v)


class Diagnostician:
    """Frozen 6.3 pipeline, loaded once: logistic regression -> forest 6.2 -> grouped output."""

    def __init__(self):
        t0 = time.perf_counter()
        self.manifest = self._check()
        self.manifest_sha = hashlib.sha256((FROZEN / "manifeste.json").read_bytes()).hexdigest()
        self.det = joblib.load(FROZEN / "detection.joblib")
        self.rf = joblib.load(FROZEN / "localisation.joblib")
        self.threshold = float(self.manifest["detection"]["seuil"])
        self.families_on = bool(self.manifest["localisation"]["indicateurs_famille_role"])
        self.groups = [tuple(g) for g in self.manifest["sortie"]["paires_indiscernables"]]
        self.k = _Knowledge(self.manifest["entrees"]["causes_candidates"])
        self.interfaces = sorted(self.k.vm.measured)
        self.equipments = sorted(self.k.vm.network)
        ref = json.loads((FROZEN / "reference_saine.json").read_text(encoding="utf-8"))
        self.ctx = M3.reference_from_json(self.k, ref)
        self.topo = T2.Topo(self.k)
        self.n_fr = len(self.k.families) + len(self.k.roles)
        self.load_s = time.perf_counter() - t0

    @staticmethod
    def _check() -> dict:
        """Artefacts only: their SHA-256 against the manifest (the dataset is not opened)."""
        man = json.loads((FROZEN / "manifeste.json").read_text(encoding="utf-8"))
        bad = [f for f, h in man["artefacts"].items() if hashlib.sha256((FROZEN / f).read_bytes()).hexdigest() != h]
        bad += [p for p, h in man["code"].items() if hashlib.sha256((REPO / p).read_bytes()).hexdigest() != h]
        if bad:
            raise RuntimeError(f"artefacts ou code modifiés depuis le gel {FREEZE_COMMIT} : {bad}")
        return man

    # -------------------------------------------------------------------------------------------- contract checks
    def check(self, rec) -> tuple[list, list, dict]:
        """(invalid problems, insufficiency problems, unavailable measures)."""
        bad, short = [], []
        unav = {"sources": [], "equipements": [], "interfaces": [], "nat": [], "acl": []}
        if not isinstance(rec, dict):
            return [{"champ": "", "message": "la fenêtre doit être un objet JSON"}], [], unav
        for k in rec:
            if k in TRUTH_FIELDS:
                bad.append({"champ": k, "message": "vérité terrain ou identifiant de scénario refusé en entrée"})
            elif k not in TOP_KEYS_REQUIRED + TOP_KEYS_OPTIONAL:
                bad.append({"champ": k, "message": "champ inconnu du contrat"})
        for k in TOP_KEYS_REQUIRED:
            if k not in rec:
                bad.append({"champ": k, "message": "champ obligatoire absent"})
        for k in TOP_KEYS_OPTIONAL:
            if k in rec and not (rec[k] is None or isinstance(rec[k], str)):
                bad.append({"champ": k, "message": "identifiant opaque attendu (chaîne ou null)"})
        if bad and any(b["message"] == "champ obligatoire absent" for b in bad):
            return bad, short, unav
        d = rec["duree_s"]
        if not _is_num(d) or d <= 0:
            bad.append({"champ": "duree_s", "message": "nombre positif attendu"})
        elif not WINDOW_S[0] <= d <= WINDOW_S[1]:
            short.append({"champ": "duree_s", "message": f"fenêtre de {d} s ; le modèle attend {WINDOW_S[0]:g} à {WINDOW_S[1]:g} s"})
        A, Ms = rec["disponible"], rec["mesures"]
        if not isinstance(A, dict) or not isinstance(Ms, dict):
            bad.append({"champ": "disponible/mesures", "message": "objets attendus"})
            return bad, short, unav
        for k, v in A.items():
            if k.startswith("EQ:"):
                if k[3:] not in self.equipments:
                    bad.append({"champ": f"disponible.{k}", "message": "équipement inconnu"})
                elif not isinstance(v, bool):
                    bad.append({"champ": f"disponible.{k}", "message": "booléen attendu"})
                elif not v:
                    unav["equipements"].append(k[3:])
            elif k not in SOURCES:
                bad.append({"champ": f"disponible.{k}", "message": "source inconnue"})
        for s in SOURCES:
            if s not in A:
                bad.append({"champ": f"disponible.{s}", "message": "disponibilité de la source absente"})
            elif not isinstance(A[s], bool):
                bad.append({"champ": f"disponible.{s}", "message": "booléen attendu"})
            elif not A[s]:
                unav["sources"].append(s)
        for k in Ms:
            if k not in SOURCES:
                bad.append({"champ": f"mesures.{k}", "message": "source inconnue"})
        for s, fields in FIELDS.items():
            if s not in Ms:
                bad.append({"champ": f"mesures.{s}", "message": "source absente (null si indisponible)"})
                continue
            x = Ms[s]
            if x is None:
                if A.get(s) is True:
                    bad.append({"champ": f"mesures.{s}", "message": "source déclarée disponible sans mesure"})
                continue
            if not isinstance(x, dict):
                bad.append({"champ": f"mesures.{s}", "message": "objet ou null attendu"})
                continue
            for f, kind in fields.items():
                if f not in x:
                    bad.append({"champ": f"mesures.{s}.{f}", "message": "mesure absente"})
                elif not _check_kind(x[f], kind):
                    bad.append({"champ": f"mesures.{s}.{f}", "message": f"type attendu : {kind}"})
            for f in x:
                if f not in fields:
                    bad.append({"champ": f"mesures.{s}.{f}", "message": "mesure inconnue"})
        # interface counters: always present, one entry per measured interface, null when not measured
        C = Ms.get("CNT-IF")
        if not isinstance(C, dict):
            bad.append({"champ": "mesures.CNT-IF", "message": "objet attendu (une entrée par interface mesurée)"})
        else:
            for i in sorted(set(self.interfaces) - set(C)):
                bad.append({"champ": f"mesures.CNT-IF.{i}", "message": "interface absente (null si non mesurée)"})
            for i in sorted(set(C) - set(self.interfaces)):
                bad.append({"champ": f"mesures.CNT-IF.{i}", "message": "interface inconnue"})
            for i in self.interfaces:
                x = C.get(i, 0)
                if x is None:
                    unav["interfaces"].append(i)
                elif i in C and not (isinstance(x, dict) and all(_is_int(x.get(f)) for f in IF_FIELDS)
                                     and set(x) <= set(IF_FIELDS + IF_OPTIONAL)):
                    bad.append({"champ": f"mesures.CNT-IF.{i}", "message": "rx_packets et tx_packets entiers >= 0 attendus"})
            if A.get("CNT-IF") is False:
                short.append({"champ": "disponible.CNT-IF", "message": "compteurs d'interfaces indisponibles : le modèle n'a jamais vu ce cas"})
            if len(unav["interfaces"]) > MAX_INTERFACES_UNMEASURED:
                short.append({"champ": "mesures.CNT-IF", "message": f"{len(unav['interfaces'])} interfaces sans compteur, au-delà des "
                                                                    f"{MAX_INTERFACES_UNMEASURED} vues à l'entraînement"})
        for s, keys, tag in (("CNT-NAT", DI.NAT_CLASSES, "nat"), ("CNT-ACL", DI.ACL_RULES, "acl")):
            x = Ms.get(s)
            if not isinstance(x, dict):
                bad.append({"champ": f"mesures.{s}", "message": "objet attendu (une entrée par compteur)"})
                continue
            for k in keys:
                e = x.get(k)
                if not (isinstance(e, dict) and set(e) == {"paquets", "disponible"} and isinstance(e["disponible"], bool)
                        and (_is_int(e["paquets"]) or (not e["disponible"] and e["paquets"] is None))):
                    bad.append({"champ": f"mesures.{s}.{k}", "message": "{paquets: entier >= 0, disponible: booléen} attendu"})
                elif not e["disponible"]:
                    unav[tag].append(k)
            for k in set(x) - set(keys):
                bad.append({"champ": f"mesures.{s}.{k}", "message": "compteur inconnu"})
        if len(unav["sources"]) > MAX_SOURCES_UNAVAILABLE:
            short.append({"champ": "disponible", "message": f"{len(unav['sources'])} sources indisponibles, au-delà des "
                                                            f"{MAX_SOURCES_UNAVAILABLE} vues à l'entraînement"})
        return bad, short, unav

    # -------------------------------------------------------------------------------------------- inference
    def _model(self) -> dict:
        return {"version": MODEL_VERSION, "gel": FREEZE_COMMIT, "manifeste_sha256": self.manifest_sha,
                "seuil_detection": self.threshold, "paires_indiscernables": len(self.groups)}

    def scores(self, rec) -> tuple[float, list[tuple[str, float]]]:
        """Raw frozen-model scores of a valid window: detector score and the ranking of all candidate causes."""
        o = DI.observe(rec, self.ctx.base, self.k.vm)
        x = np.array([T1.window_features(rec, o, self.ctx)])
        s = float(self.det.predict_proba(x)[0, 1])
        rows = []
        for c in self.k.causes:
            base = T1.cause_features(self.k, rec, o, c, self.ctx)
            rows.append(base[:-self.n_fr] + T2.extra_features(self.k, self.topo, rec, o, c, self.ctx) + base[-self.n_fr:])
        X = np.array(rows, dtype=float)
        if not self.families_on:
            X = X[:, :-self.n_fr]
        p = self.rf.predict_proba(X)[:, 1]
        return s, sorted(zip(self.k.causes, (float(v) for v in p)), key=lambda t: (-t[1], t[0]))

    def diagnose(self, rec) -> dict:
        out = {"contrat": CONTRACT, "statut": None, "modele": self._model(),
               "fenetre": rec.get("fenetre") if isinstance(rec, dict) and isinstance(rec.get("fenetre"), str) else None}
        bad, short, unav = self.check(rec)
        out["mesures_indisponibles"] = unav
        out["detection"], out["causes"], out["groupe_accepte"] = None, [], None
        if bad:
            out["statut"], out["problemes"] = "entree_invalide", bad
            return out
        if short:
            out["statut"], out["problemes"] = "entree_insuffisante", short
            return out
        s, ranked = self.scores(rec)
        alert = s >= self.threshold
        out["statut"], out["problemes"] = "diagnostic", []
        out["detection"] = {"alerte": alert, "score": round(s, 6), "seuil": self.threshold, "nature_du_score": SCORE_NOTES["detection"]}
        if alert:
            out["causes"] = [self.k.describe(c, rank + 1, v) for rank, (c, v) in enumerate(ranked[:TOP_K])]
            pair = {ranked[0][0], ranked[1][0]}
            if any(pair == set(g) for g in self.groups):
                out["groupe_accepte"] = {"causes": [ranked[0][0], ranked[1][0]],
                                         "cibles": [self.k.target[ranked[0][0]], self.k.target[ranked[1][0]]],
                                         "motif": "les deux premières causes forment une paire que les mesures du contrat ne "
                                                  "permettent pas de séparer ; les vérifier toutes les deux"}
            out["nature_des_scores_de_causes"] = SCORE_NOTES["causes"]
        return out


class _Knowledge:
    """What train_6_1.Data gives the features, without the dataset: catalogue, VM, flows, candidate causes."""

    def __init__(self, causes: list[str]):
        self.cat = DI.FP.catalog()
        self.vm = DI.VM()
        self.F = DI.flows(self.vm, self.cat)
        by = {s["id"]: s for s in self.cat["scenarios"]}
        missing = [c for c in causes if c not in by]
        if missing:
            raise RuntimeError(f"causes figées absentes du catalogue : {missing}")
        self.causes = list(causes)
        self.scen = {c: by[c] for c in self.causes}
        self.target = {c: by[c]["verite_terrain"]["cible"] for c in self.causes}
        self.family = {c: by[c]["verite_terrain"]["famille"] for c in self.causes}
        self.role = {c: by[c]["role"] for c in self.causes}
        self.families = sorted(set(self.family.values()))
        self.roles = sorted(set(self.role.values()))

    def describe(self, c: str, rank: int, score: float) -> dict:
        s = self.scen[c]
        return {"rang": rank, "cause": c, "cible": self.target[c], "famille": self.family[c],
                "objet": s["verite_terrain"]["objet"], "type_de_cible": s["type"], "score_modele": round(score, 4)}


# ------------------------------------------------------------------------------------------------ contract schema
def schema(diag: Diagnostician | None = None) -> dict:
    d = diag or Diagnostician()
    kind = {"int": {"type": "integer", "minimum": 0}, "num?": {"type": ["number", "null"]},
            "bool?": {"type": ["boolean", "null"]}, "str?": {"type": ["string", "null"]}}
    src = {s: {"type": ["object", "null"], "additionalProperties": False, "required": list(f),
               "properties": {k: kind[v] for k, v in f.items()}} for s, f in FIELDS.items()}
    iface = {"type": ["object", "null"], "required": list(IF_FIELDS), "additionalProperties": False,
             "properties": {k: {"type": "integer", "minimum": 0} for k in IF_FIELDS + IF_OPTIONAL}}
    counter = {"type": "object", "required": ["paquets", "disponible"], "additionalProperties": False,
               "properties": {"paquets": {"type": ["integer", "null"], "minimum": 0}, "disponible": {"type": "boolean"}}}
    cause = {"type": "object", "required": ["rang", "cause", "cible", "famille", "objet", "type_de_cible", "score_modele"],
             "properties": {"rang": {"type": "integer", "minimum": 1, "maximum": TOP_K}, "cause": {"enum": d.k.causes},
                            "cible": {"type": "string"}, "famille": {"type": "string"}, "objet": {"type": ["string", "null"]},
                            "type_de_cible": {"type": "string"}, "score_modele": {"type": "number", "minimum": 0, "maximum": 1}}}
    problem = {"type": "object", "required": ["champ", "message"], "properties": {"champ": {"type": "string"}, "message": {"type": "string"}}}
    names = {"type": "array", "items": {"type": "string"}}
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "smartmall-diagnostic/1",
        "title": "SmartMall Enterprise — diagnostic d'une fenêtre du collecteur (modèle figé 6.3)",
        "description": "Contrat généré par scripts/diagnostic_6_4.py schema. Le contrôle du script est plus strict que ce schéma "
                       "sur trois points : une source déclarée disponible doit avoir ses mesures, une interface de CNT-IF doit être "
                       "présente même si elle vaut null, et les limites d'insuffisance ci-dessous.",
        "$defs": {
            "entree": {
                "type": "object", "additionalProperties": False, "required": list(TOP_KEYS_REQUIRED),
                "properties": {
                    "fenetre": {"type": ["string", "null"], "description": "identifiant opaque, recopié dans la sortie"},
                    "essai": {"type": ["string", "null"], "description": "identifiant opaque, ignoré"},
                    "duree_s": {"type": "number", "exclusiveMinimum": 0,
                                "description": f"durée de la fenêtre ; hors de [{WINDOW_S[0]:g}, {WINDOW_S[1]:g}] s : entree_insuffisante"},
                    "disponible": {"type": "object", "required": SOURCES, "additionalProperties": False,
                                   "properties": {**{s: {"type": "boolean"} for s in SOURCES},
                                                  **{f"EQ:{e}": {"type": "boolean"} for e in d.equipments}}},
                    "mesures": {"type": "object", "required": SOURCES, "additionalProperties": False,
                                "properties": {**src,
                                               "CNT-IF": {"type": "object", "required": d.interfaces, "additionalProperties": False,
                                                          "properties": {i: iface for i in d.interfaces}},
                                               "CNT-NAT": {"type": "object", "required": DI.NAT_CLASSES, "additionalProperties": False,
                                                           "properties": {k: counter for k in DI.NAT_CLASSES}},
                                               "CNT-ACL": {"type": "object", "required": DI.ACL_RULES, "additionalProperties": False,
                                                           "properties": {k: counter for k in DI.ACL_RULES}}}}},
                "x-insuffisante": {"CNT-IF indisponible": True, "sources_indisponibles_max": MAX_SOURCES_UNAVAILABLE,
                                   "interfaces_sans_compteur_max": MAX_INTERFACES_UNMEASURED, "duree_s": list(WINDOW_S)},
                "x-refuses": sorted(TRUTH_FIELDS)},
            "sortie": {
                "type": "object",
                "required": ["contrat", "statut", "modele", "fenetre", "mesures_indisponibles", "detection", "causes", "groupe_accepte", "problemes"],
                "properties": {
                    "contrat": {"const": CONTRACT},
                    "statut": {"enum": ["diagnostic", "entree_invalide", "entree_insuffisante"]},
                    "modele": {"type": "object", "required": ["version", "gel", "manifeste_sha256", "seuil_detection", "paires_indiscernables"],
                               "properties": {"version": {"const": MODEL_VERSION}, "gel": {"const": FREEZE_COMMIT},
                                              "manifeste_sha256": {"const": d.manifest_sha}, "seuil_detection": {"const": d.threshold},
                                              "paires_indiscernables": {"const": len(d.groups)}}},
                    "fenetre": {"type": ["string", "null"]},
                    "mesures_indisponibles": {"type": "object", "required": ["sources", "equipements", "interfaces", "nat", "acl"],
                                              "properties": {k: names for k in ("sources", "equipements", "interfaces", "nat", "acl")}},
                    "detection": {"type": ["object", "null"], "description": "null si statut n'est pas diagnostic",
                                  "required": ["alerte", "score", "seuil", "nature_du_score"],
                                  "properties": {"alerte": {"type": "boolean"}, "score": {"type": "number", "minimum": 0, "maximum": 1},
                                                 "seuil": {"type": "number"}, "nature_du_score": {"type": "string"}}},
                    "causes": {"type": "array", "maxItems": TOP_K, "items": cause,
                               "description": f"les {TOP_K} premières causes si alerte, sinon vide"},
                    "groupe_accepte": {"type": ["object", "null"], "required": ["causes", "cibles", "motif"],
                                       "description": "non null si les deux premières causes forment une paire indiscernable figée",
                                       "properties": {"causes": {**names, "minItems": 2, "maxItems": 2}, "cibles": names, "motif": {"type": "string"}}},
                    "nature_des_scores_de_causes": {"type": "string"},
                    "problemes": {"type": "array", "items": problem}}}},
        "x-paires_indiscernables": [list(g) for g in d.groups],
    }


# ------------------------------------------------------------------------------------------------ CLI
def _read_windows(arg: str) -> list:
    text = sys.stdin.read() if arg == "-" else Path(arg).read_text(encoding="utf-8")
    text = text.strip()
    try:
        return [json.loads(text)]
    except json.JSONDecodeError:
        out = []
        for n, line in enumerate(text.splitlines(), 1):
            if line.strip():
                try:
                    out.append(json.loads(line))
                except json.JSONDecodeError as e:
                    out.append(_Unreadable(f"ligne {n} : JSON illisible ({e.msg})"))
        return out


class _Unreadable(str):
    pass


def _unreadable(d: Diagnostician, why: str) -> dict:
    return {"contrat": CONTRACT, "statut": "entree_invalide", "modele": d._model(), "fenetre": None,
            "mesures_indisponibles": {"sources": [], "equipements": [], "interfaces": [], "nat": [], "acl": []},
            "detection": None, "causes": [], "groupe_accepte": None, "problemes": [{"champ": "", "message": why}]}


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if argv[:1] == ["diagnose"] and len(argv) >= 2:
        d = Diagnostician()
        try:
            wins = _read_windows(argv[1])
        except json.JSONDecodeError as e:
            wins = [_Unreadable(f"JSON illisible ({e.msg})")]
        pretty = "--compact" not in argv and len(wins) == 1
        worst = 0
        for w in wins:
            out = _unreadable(d, w) if isinstance(w, _Unreadable) else d.diagnose(w)
            worst = max(worst, 0 if out["statut"] == "diagnostic" else 3)
            print(json.dumps(out, ensure_ascii=False, indent=1 if pretty else None))
        return worst
    if argv[:1] == ["demo"]:
        d = Diagnostician()
        ok = True
        for f in sorted(EXAMPLES.glob("*.entree.json")):
            rec = json.loads(f.read_text(encoding="utf-8"))
            t0 = time.perf_counter()
            out = d.diagnose(rec)
            ms = (time.perf_counter() - t0) * 1000
            exp = json.loads(f.with_name(f.name.replace(".entree.", ".sortie.")).read_text(encoding="utf-8"))
            same = out == exp
            ok &= same
            det = out["detection"]
            print(f"\n== {f.name} ({ms:.0f} ms, identique à la sortie enregistrée : {'oui' if same else 'NON'})")
            print(f"statut {out['statut']} ; alerte {det['alerte'] if det else '-'} ; score {det['score'] if det else '-'} (seuil {d.threshold})")
            for c in out["causes"]:
                print(f"  {c['rang']}. {c['cause']}  (cible {c['cible']}, score du modèle {c['score_modele']})")
            if out["groupe_accepte"]:
                print(f"  groupe accepté : {' ou '.join(out['groupe_accepte']['causes'])}")
            u = {k: v for k, v in out["mesures_indisponibles"].items() if v}
            print(f"  mesures indisponibles : {json.dumps(u, ensure_ascii=False) if u else 'aucune'}")
        return 0 if ok else 1
    if argv[:1] == ["schema"]:
        print(json.dumps(schema(), indent=1, ensure_ascii=False))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
