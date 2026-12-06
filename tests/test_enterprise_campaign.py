"""Phase 5.1: the campaign launcher (scripts/enterprise_campaign.py), the level split of the plan, and the
preproduction batch collected in the VM (data/validation/enterprise_preproduction/)."""
import collections
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, REPO / "scripts" / file)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


camp = load("campaign", "enterprise_campaign.py")
di = load("diag_inputs_51", "enterprise_diagnostic_inputs.py")
PLAN = json.loads((REPO / "docs" / "enterprise_study" / "phase5_plan" / "plan.json").read_text(encoding="utf-8"))
PRE = REPO / "data" / "validation" / "enterprise_preproduction"
BATCHES = sorted(p for p in PRE.iterdir() if p.is_dir()) if PRE.exists() else []


class Launcher(unittest.TestCase):
    def test_programs_compile(self):
        for name in ("FORWARDER", "AGENT", "COLLECTOR"):
            compile(getattr(camp, name), name, "exec")

    def test_every_plan_scenario_has_an_injection_and_a_way_back(self):
        ids = sorted({e["scenario"] for e in PLAN["essais"] if e["scenario"]})
        self.assertEqual(len(ids), 77)
        for sid in ids:
            j = camp.injection(sid)
            self.assertTrue(j["inject"], sid)
            self.assertTrue(j["restore"] or j["off"], sid)
            self.assertEqual(j["scenario"], sid)

    def test_visitor_dhcp_acl_also_filters_what_reaches_the_relay(self):
        steps = [x["cmd"] for x in camp.injection("F-ACL-DSW-1-ACL_visiteurs_DHCP")["inject"]]
        self.assertTrue(any("INPUT" in c and "d1-svi50" in c and "67" in c for c in steps))

    def test_daemon_lifecycle_lines_never_leave_the_device(self):
        ns = {}
        exec(next(l for l in camp.FORWARDER.splitlines() if l.startswith("KEEP")), {"re": __import__("re")}, ns)
        keep = ns["KEEP"]
        for line in ("dnsmasq[1]: started, version 2.92", "dnsmasq[1]: exiting on receipt of SIGTERM",
                     "dnsmasq-dhcp[1]: DHCP, IP range 10.20.50.100 -- 10.20.50.200", "dnsmasq[1]: cleared cache"):
            self.assertIsNone(keep.search("Dec  6 13:21:31 " + line), line)
        for line in ("dnsmasq-dhcp[1]: DHCP relay at 10.20.50.2 -> 10.20.60.11", "dnsmasq[1]: query[A] a.test from 10.20.55.3",
                     "dnsmasq-dhcp[1]: 12 DHCPOFFER(infra-eth0) 10.20.50.10 02:50:00:00:00:01"):
            self.assertIsNotNone(keep.search("Dec  6 13:21:31 " + line), line)
        self.assertIn("KEEP.search", camp.AGENT)

    def test_nvr_serves_the_most_recent_image(self):
        self.assertNotIn("max(INDEX[m.group(1)])]", camp.NVR_CODE)
        self.assertIn('key=lambda r: r.get("produit_a")', camp.NVR_CODE)

    def test_collector_and_management_addresses_are_fixed(self):
        text = json.dumps(camp.extra_up_commands())
        self.assertIn("02:5c:", text)
        self.assertIn("02:5d:", text)


class LevelSplit(unittest.TestCase):
    def test_each_scenario_has_its_levels_balanced_inside_every_part(self):
        per = collections.defaultdict(collections.Counter)
        for e in PLAN["essais"]:
            if e["scenario"]:
                per[(e["scenario"], e["partie"])][e["profil"]] += 1
        for k, c in per.items():
            self.assertEqual(c["T1"], c["T2"], k)

    def test_counts_by_profile_and_part(self):
        grid = PLAN["premiere_campagne"]["par_profil_et_partie"]
        self.assertEqual(sum(sum(c.values()) for c in grid.values()), PLAN["premiere_campagne"]["essais"])
        self.assertEqual(sum(c.get("test_B_sains", 0) for c in grid.values()), 0)


def _jl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")


class Attribution(unittest.TestCase):
    """Two windows, w01 = [1000, 1016] and w02 = [1018, 1034.5] (epoch seconds, 1970), and events around them."""

    def run_dir(self, flux):
        d = Path(tempfile.mkdtemp())
        _jl(d / "mesures" / "fenetres.jsonl", [{"fenetre": "w01", "evenement": "debut", "t": 1000.0},
                                               {"fenetre": "w01", "evenement": "fin", "t": 1016.0},
                                               {"fenetre": "w02", "evenement": "debut", "t": 1018.0},
                                               {"fenetre": "w02", "evenement": "fin", "t": 1034.5}])
        _jl(d / "collecte" / "flux.jsonl", [{"src": "X", "path": p, "l": l, "t_recu": t} for p, l, t in flux])
        _jl(d / "collecte" / "sondages.jsonl", [])
        return d

    def test_late_and_edge_events_are_never_counted_elsewhere(self):
        j = lambda sec: json.dumps({"horodatage": f"1970-01-01T00:{sec // 60:02d}:{sec % 60:02d}+00:00"})
        flux = [("a.jsonl", j(1010), 1011.0),                         # on time, w01
                ("a.jsonl", j(1015), 1020.0),                         # w01, delivered during w02: late, counted nowhere
                ("s.log", "Jan  1 00:16:55 d[1]: x", 1016.2),         # second [1015, 1016] inside w01
                ("s.log", "Jan  1 00:16:57 d[1]: x", 1017.2),         # between the windows
                ("s.log", "Jan  1 00:17:13 d[1]: x", 1033.5),         # second [1033, 1034] inside w02
                ("s.log", "Jan  1 00:17:14 d[1]: x", 1034.5),         # second [1034, 1035] split by the end of w02
                ("s.log", "no timestamp", 1001.0)]
        r = di.attribution(self.run_dir(flux))
        self.assertEqual(r["mal_classes"], 0)
        self.assertEqual(r["livres_en_retard"], 1)
        self.assertEqual(r["en_retard_et_reclasses"], 0)
        self.assertEqual(r["a_cheval_sur_un_bord"], 1)
        self.assertEqual(r["hors_fenetre"], 1)
        self.assertEqual(r["dans_une_fenetre"], 4)
        self.assertEqual(r["sans_horodatage"], 1)

    def test_a_poll_requested_before_the_window_opened_is_not_used(self):
        self.assertFalse(di._poll_in({"ok": True, "t_demande": 999.5, "t_recu": 1000.2}, 1000.0, 1016.0))
        self.assertFalse(di._poll_in({"ok": True, "t_demande": 1015.5, "t_recu": 1016.3}, 1000.0, 1016.0))
        self.assertTrue(di._poll_in({"ok": True, "t_demande": 1000.1, "t_recu": 1000.3}, 1000.0, 1016.0))


@unittest.skipUnless(BATCHES, "no preproduction evidence")
class Preproduction(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.batch = BATCHES[-1]
        cls.runs = sorted(p for p in cls.batch.iterdir() if p.is_dir() and (p / "verite_terrain.json").exists())
        cls.ev = json.loads((cls.batch / "derive" / "evaluation.json").read_text(encoding="utf-8"))

    def test_committed_inputs_are_rebuilt_from_the_collected_files(self):
        cat, vm = di.FP.catalog(), di.VM()
        E = []
        for r in self.runs:
            E += di.build_collected(r, cat, vm)[0]
        lines = (self.batch / "derive" / "entrees.jsonl").read_text(encoding="utf-8").splitlines()
        self.assertEqual([json.loads(x) for x in lines], E)

    def test_no_marker_in_inputs_or_in_what_reached_the_collector(self):
        for x in (self.batch / "derive" / "entrees.jsonl").read_text(encoding="utf-8").splitlines():
            self.assertEqual(di.sanitized(json.loads(x)), [])
        for r in self.runs:
            self.assertEqual(di.raw_markers(r), {}, r.name)

    def test_every_essai_left_the_vm_clean(self):
        for r in self.runs:
            gt = json.loads((r / "verite_terrain.json").read_text(encoding="utf-8"))
            self.assertFalse(any(gt["propre_apres"].values()), r.name)

    def test_no_event_counted_outside_its_window_and_order_holds(self):
        syn = self.ev["synthese"]
        self.assertEqual(syn["attribution_totale"]["mal_classes"], 0)
        self.assertEqual(syn["attribution_totale"]["en_retard_et_reclasses"], 0)
        self.assertEqual(syn["ordre_ecarts"], {})
        self.assertEqual(syn["ordre_non_verifiable"], [])
        for r in self.runs:
            self.assertEqual(di.attribution(r)["mal_classes"], 0, r.name)
            self.assertEqual(di.ordre(r)["ecarts"], [], r.name)

    def test_window_length_never_depends_on_the_fault(self):
        for r in self.runs:
            gt = json.loads((r / "verite_terrain.json").read_text(encoding="utf-8"))
            for w in gt["fenetres"]:
                self.assertLess(abs((w["t_fin_mono"] - w["t_debut_mono"]) - camp.WINDOW_MIN_S), 0.5, (r.name, w["fenetre"]))

    def test_same_measures_in_every_window(self):
        keys = {json.dumps(sorted(json.loads(x)["mesures"])) for x in
                (self.batch / "derive" / "entrees.jsonl").read_text(encoding="utf-8").splitlines()}
        self.assertEqual(len(keys), 1)


if __name__ == "__main__":
    unittest.main()
