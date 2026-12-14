#!/usr/bin/env python3
"""DT-06: retrospective analysis of an archived live session, with the frozen 6.3 pipeline, read only.

    python scripts/analyse_live_session.py ARCHIVE.tgz --depuis EPOCH --sortie DIR [--ops session.json]

For every diagnosed window of the archived collector stream (sml_72/direct/flux.jsonl) it recomputes, with the
same Diagnostician as the live server (scripts/diagnostic_6_4.py, artefact hashes checked at load):
  * the raw detection score and its margin to the frozen threshold,
  * the Top-3 causes and their localisation scores,
  * unavailable measures and the observed state of each usage flow,
  * the contribution of every input feature to the detection score (standardised value x coefficient),
  * a few raw measures of the video, NVR and inter-VLAN paths.
Nothing is written back to the archive, the model or the data. The output is one row per window (fenetres.jsonl)
and a summary (resume.json).
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import sys
import tarfile
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import diagnostic_6_4 as D  # noqa: E402
import enterprise_diagnostic_inputs as DI  # noqa: E402
import train_6_1 as T1  # noqa: E402

NUM = (("U-PAY", ["tentatives", "reussies", "echec_delai_s"]), ("U-CONS", ["tentatives", "reussies", "echec_delai_s", "age_s"]),
       ("U-PARK-CMD", ["tentatives", "reussies", "echec_delai_s"]), ("U-PARK-RAP", ["rapports_recus", "plus_long_silence_s"]),
       ("U-VID", ["images_produites", "images_accusees", "echecs_envoi", "accuse_median_s", "accuse_max_s",
                  "accuses_au_dela_0_15_s", "accuses_au_dela_0_5_s"]),
       ("S-NVR", ["images_enregistrees"]), ("S-IOTGW", ["commandes_recues", "badge_local_accepte"]),
       ("U-WIFI-V", ["bail", "bail_s", "dns", "web", "intranet_refuse"]),
       ("U-WIFI-P", ["adresse", "renouvellement", "dns_interne", "dns_externe", "intranet", "web"]),
       ("S-DHCP", ["dhcp_requetes", "dhcp_reponses", "dns_requetes", "dns_reponses"]),
       ("S-RELAIS", ["relayees_vlan_50", "relayees_vlan_55"]), ("S-INTRANET", ["requetes"]))


def feature_names(rec: dict) -> list[str]:
    """Names of train_6_1.window_features, in the same order (checked against its length)."""
    M, A = rec["mesures"], rec["disponible"]
    n = [f"dispo:{k}" for k in sorted(k for k in A if not k.startswith("EQ:"))]
    for fl in T1.FLOWS:
        n += [f"flux_ko:{fl}", f"flux_degrade:{fl}", f"flux_absent:{fl}"]
    for src, keys in NUM:
        n += [f"{src}.{k}" for k in keys]
    for src in ("U-PAY", "U-CONS", "U-PARK-CMD"):
        n += [f"{src}.refus_immediat", f"{src}.echec_autre"]
    n.append("activite_totale")
    for i in sorted(M["CNT-IF"]):
        n += [f"if:{i}.log_rx", f"if:{i}.log_tx", f"if:{i}.relatif", f"if:{i}.absent"]
    for k in DI.NAT_CLASSES:
        n += [f"nat:{k}.log", f"nat:{k}.absent"]
    for k in DI.ACL_RULES:
        n += [f"acl:{k}.log", f"acl:{k}.absent"]
    n += ["obs:equipements_muets", "obs:liens_muets", "obs:entrees_sans_sortie", "obs:nat_nul", "obs:dhcp_sans_reponse",
          "obs:relais_inactif", "obs:indisponibles"]
    return n


def windows(archive: Path, since: float):
    with tarfile.open(archive) as tf:
        f = tf.extractfile("sml_72/direct/flux.jsonl")
        for line in io.TextIOWrapper(f, encoding="utf-8"):
            if not line.strip():
                continue
            m = json.loads(line)
            if m.get("type") == "fenetre" and m["t_debut"] >= since:
                yield m


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("archive", type=Path)
    ap.add_argument("--depuis", type=float, required=True, help="début de la session (epoch, horloge de la VM)")
    ap.add_argument("--sortie", type=Path, required=True)
    a = ap.parse_args(argv)
    a.sortie.mkdir(parents=True, exist_ok=True)
    R = D.Diagnostician()
    pipe = R.det
    sc, lr = pipe.named_steps["standardscaler"], pipe.named_steps["logisticregression"]
    coef, b0 = lr.coef_[0], float(lr.intercept_[0])
    rows = []
    for m in windows(a.archive, a.depuis):
        rec = m["entree"]
        bad, short, unav = R.check(rec)
        row = {"n": m["n"], "t_debut": m["t_debut"], "t_fin": m["t_fin"], "indisponibles": unav,
               "statut": "entree_invalide" if bad else "entree_insuffisante" if short else "diagnostic"}
        if not bad and not short:
            s, ranked = R.scores(rec)
            o = DI.observe(rec, R.ctx.base, R.k.vm)
            x = np.array(T1.window_features(rec, o, R.ctx), dtype=float)
            names = feature_names(rec)
            assert len(names) == len(x), (len(names), len(x))
            z = sc.transform(x[None, :])[0]
            contrib = z * coef
            logit = float(contrib.sum() + b0)
            order = np.argsort(-contrib)
            M = rec["mesures"]
            row.update({
                "score": s, "alerte": s >= R.threshold, "marge_log10": float(np.log10(max(s, 1e-300) / R.threshold)), "logit": logit,
                "top3": [[c, round(v, 4)] for c, v in ranked[:3]],
                "rang_SW-SEC": next(i + 1 for i, (c, _) in enumerate(ranked) if c == "F-OFF-SW-SEC"),
                "flux": o["flux"], "equipements_muets": o["equipements_muets"], "liens_muets": o["liens_muets"],
                "entrees_sans_sortie": o["entrees_sans_sortie"], "nat_nul": o["nat_nul"],
                "contributions_max": [[names[i], round(float(contrib[i]), 3), round(float(x[i]), 4)] for i in order[:8]],
                "x": [round(float(v), 6) for v in x], "contrib": [round(float(v), 4) for v in contrib],
                "video": {k: (M.get("U-VID") or {}).get(k) for k in ("images_produites", "images_accusees", "echecs_envoi",
                                                                       "accuse_median_s", "accuse_max_s", "accuses_au_dela_0_15_s", "accuses_au_dela_0_5_s")},
                "nvr": (M.get("S-NVR") or {}).get("images_enregistrees"),
                "acl": {k: v for k, v in M["CNT-ACL"].items()},
                "cons": M.get("U-CONS"),
            })
        rows.append(row)
    names = feature_names(next(windows(a.archive, a.depuis))["entree"])
    with open(a.sortie / "fenetres.jsonl", "w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    summary = {"archive": a.archive.name, "archive_sha256": hashlib.sha256(a.archive.read_bytes()).hexdigest(),
               "depuis": a.depuis, "fenetres": len(rows), "seuil": R.threshold, "modele": R._model(),
               "noms_variables": names, "versions": {"python": sys.version.split()[0], "numpy": np.__version__,
                                                     "scikit-learn": __import__("sklearn").__version__,
                                                     "joblib": __import__("joblib").__version__},
               "produit_le": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    (a.sortie / "resume.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(rows)} fenêtres -> {a.sortie}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
