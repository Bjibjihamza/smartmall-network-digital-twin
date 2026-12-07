"""Phase 5.2: the campaign runner (scripts/run_campaign.py) and the dataset (scripts/dataset_5_2.py, data/datasets/enterprise_5_2)."""
import collections
import gzip
import json
import tempfile
import unittest
from pathlib import Path
import importlib.util

REPO = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, REPO / "scripts" / file)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


rc = load("run_campaign", "run_campaign.py")
DS = REPO / "data" / "datasets" / "enterprise_5_2"
PLAN = json.loads((REPO / "docs" / "enterprise_study" / "phase5_plan" / "plan.json").read_text(encoding="utf-8"))


def _jl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")


def fake_essai(d: Path, lengths=(16.0, 16.0, 16.0), propre=True, erreurs=()):
    ev = []
    t = 100.0
    for i, L in enumerate(lengths, 1):
        ev += [{"fenetre": f"w0{i}", "evenement": "debut", "t": t, "t_mono": t},
               {"fenetre": f"w0{i}", "evenement": "fin", "t": t + L, "t_mono": t + L}]
        t += L + 2
    _jl(d / "mesures" / "fenetres.jsonl", ev)
    for f in ("battements.jsonl", "sondages.jsonl", "flux.jsonl"):
        _jl(d / "collecte" / f, [{"x": 1}])
    (d / "verite_terrain.json").write_text(json.dumps({"erreurs": list(erreurs),
                                                       "propre_apres": {"liens": [], "espaces": []} if propre else {"liens": ["x"], "espaces": []}}), encoding="utf-8")


class Runner(unittest.TestCase):
    def test_folder_names_are_unique_and_plain(self):
        names = [rc.folder(i, e["essai"]) for i, e in enumerate(PLAN["essais"], 1)]
        self.assertEqual(len(set(names)), len(PLAN["essais"]))
        for n in names:
            self.assertRegex(n, r"^\d{3}-[A-Za-z0-9_-]+$")

    def test_a_valid_attempt_and_the_reasons_of_an_invalid_one(self):
        with tempfile.TemporaryDirectory() as t:
            ok, long_, dirty = Path(t) / "ok", Path(t) / "long", Path(t) / "dirty"
            fake_essai(ok)
            fake_essai(long_, lengths=(16.0, 134.0, 16.0))
            fake_essai(dirty, propre=False, erreurs=[{"usage": "parking", "erreur": "au-delà de la fin de fenêtre"}])
            self.assertEqual(rc.check(ok), [])
            self.assertTrue(any("w02 dure 134" in r for r in rc.check(long_)))
            self.assertEqual(len(rc.check(dirty)), 2)
            self.assertEqual(rc.check(Path(t) / "absent"), ["pas de vérité terrain"])

    def test_resume_never_runs_a_validated_essai_again(self):
        with tempfile.TemporaryDirectory() as t:
            out = Path(t)
            for r in ({"essai": "A#1", "tentative": 1, "valide": False},
                      {"essai": "A#1", "tentative": 2, "valide": True, "dossier": "001-A_r1"},
                      {"essai": "B#1", "tentative": 1, "valide": False}):
                rc.log(out, r)
            st = rc.state(out)
            self.assertEqual(set(st["valides"]), {"A#1"})
            self.assertEqual(st["tentatives"], {"A#1": 2, "B#1": 1})


@unittest.skipUnless((DS / "qualite.json").exists(), "dataset not built yet")
class Dataset(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.q = json.loads((DS / "qualite.json").read_text(encoding="utf-8"))
        cls.E = [json.loads(l) for l in gzip.decompress((DS / "entrees.jsonl.gz").read_bytes()).decode("utf-8").splitlines()]
        cls.T = [json.loads(l) for l in gzip.decompress((DS / "verite.jsonl.gz").read_bytes()).decode("utf-8").splitlines()]

    def test_all_windows_of_the_plan(self):
        self.assertEqual(len(self.E), 3 * len(PLAN["essais"]))
        self.assertEqual(len(self.T), len(self.E))
        self.assertEqual(collections.Counter(t["essai_plan"] for t in self.T),
                         collections.Counter({e["essai"]: 3 for e in PLAN["essais"]}))

    def test_partitions_are_those_of_the_frozen_plan(self):
        by = {e["essai"]: e for e in PLAN["essais"]}
        for t in self.T:
            self.assertEqual((t["partie"], t["profil"]), (by[t["essai_plan"]]["partie"], by[t["essai_plan"]]["profil"]))
        self.assertTrue(self.q["partitions"]["conforme_au_plan"])

    def test_inputs_carry_no_label_or_marker(self):
        di = load("di_ds", "enterprise_diagnostic_inputs.py")
        for x in self.E:
            self.assertEqual(di.sanitized(x), [])
        self.assertEqual(len({x["fenetre"] for x in self.E}), len(self.E))

    def test_quality_verdict(self):
        v = dict(self.q["verdict"])
        self.assertFalse(v.pop("retablissements_effectifs"))      # the six windows below, kept and flagged
        self.assertTrue(all(v.values()), v)
        self.assertEqual(self.q["rattachement_temporel"]["mal_classes"], 0)
        self.assertEqual(self.q["rattachement_temporel"]["en_retard_et_reclasses"], 0)

    def test_flagged_restorations_are_the_nat_srv_infra_ones(self):
        bad = [(t["essai_plan"], t["fenetre_du_pilote"]) for t in self.T if t.get("retablissement_effectif") is False]
        self.assertEqual(sorted(bad), sorted((f"F-NAT-R-EDGE-NAT_SRV-INFRA#{k}", "w03") for k in range(1, 7)))
        self.assertTrue(all("retablissement_effectif" in t for t in self.T if t["etiquette"] == "retabli"))

    def test_one_archive_per_valid_essai(self):
        rows = [json.loads(l) for l in (DS / "essais.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertEqual(sorted(p.name for p in (DS / "brut").glob("*.tar.xz")), sorted(f"{r['dossier']}.tar.xz" for r in rows))


if __name__ == "__main__":
    unittest.main()
