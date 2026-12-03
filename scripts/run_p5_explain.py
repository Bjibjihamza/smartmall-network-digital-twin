#!/usr/bin/env python3
"""P5 explainability on the frozen SMALL -> LARGE transfer results (contract p5-explain-cases-v1).

    python scripts/run_p5_explain.py

Cases and perturbations: configs/p5_explain_cases.json. Protocol and reading: docs/graph_ai/P5_EXPLAIN_CASES.md.

1. Check the pinned transfer contract, code and run manifest (and every result file it lists).
2. Refit the transferred models exactly as the frozen run did (no weights were saved): selected configuration,
   all SMALL training windows, seeds 0-4 (GCN, MLP_local) and the v1 seed (B3_GB). Verify the scores on all
   540 LARGE active windows against the saved per_sample_scores.csv before explaining anything.
3. For each case window: measured inputs (value, delta vs warm-up, observed) of the watched elements, then
   the scores of every method on the unchanged window and on each perturbed copy of it, with realism checks.
4. Only then read the labels of the case windows (the injected fault), kept in their own table.

Output in data/results/p5_explain_v1/small_dataset_v2__to__dataset-large-phase4c-final/:
    verification.csv, measured.csv, scores.csv, realism.csv, injected_fault.csv, CASES.md, run_manifest.json
"""
import csv
import hashlib
import importlib.util
import json
import platform
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from smartmall import benchmark as BM  # noqa: E402
from smartmall import explain as E  # noqa: E402
from smartmall import gnn as G  # noqa: E402
from smartmall import transfer as T  # noqa: E402

CONTRACT_PATH = ROOT / "configs" / "p5_explain_cases.json"
DOC_PATH = ROOT / "docs" / "graph_ai" / "P5_EXPLAIN_CASES.md"
SRC, TGT = "small_dataset_v2", "dataset-large-phase4c-final"
OUT = ROOT / "data" / "results" / "p5_explain_v1" / f"{SRC}__to__{TGT}"
METHODS = ("GCN", "MLP_local", "B3_GB")
CODE = ("scripts/run_p5_explain.py", "src/smartmall/explain.py", "src/smartmall/transfer.py", "src/smartmall/gnn.py",
        "scripts/run_p4_transfer.py", "scripts/run_p4_baselines.py")


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_csv(path):
    with Path(path).open(newline="", encoding="utf-8") as h:
        return list(csv.DictReader(h))


def import_file(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def check_pins(c):
    f = c["frozen_inputs"]
    pins = [(f["transfer_contract"], f["transfer_contract_sha256"]),
            ("docs/graph_ai/P4_TRANSFER_PROTOCOL.md", f["transfer_protocol_sha256"]),
            (f["transfer_run_manifest"], f["transfer_run_manifest_sha256"]), *f["code"].items()]
    for rel, h in pins:
        if sha256(ROOT / rel) != h:
            raise SystemExit(f"{rel} differs from the frozen file pinned in {CONTRACT_PATH.name}")
    man = ROOT / f["transfer_run_manifest"]
    for name, h in json.loads(man.read_text(encoding="utf-8"))["files"].items():
        if sha256(man.parent / name) != h:
            raise SystemExit(f"frozen transfer result {name} changed")


# ------------------------------------------------------------------------------------------ models
class Models:
    """The transferred models, refitted as in p4-transfer-v5, able to score any LARGE window."""

    def __init__(self, tr, S, RS, RL, L, raw_transfer):
        v3 = json.loads((ROOT / raw_transfer["frozen_inputs"]["small_v3"]["config"]).read_text(encoding="utf-8"))
        self.budget, self.seeds = v3["models"]["budget"], v3["seeds"]["outer"]
        out = ROOT / json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))["frozen_inputs"]["transfer_run_manifest"]
        sel = read_csv(out.parent / "selection.csv")
        self.params = {r["method"]: {"layers": int(r["layers"]), "weight_decay": float(r["weight_decay"])}
                       for r in sel if r["selected"] == "1" and r["method"] in ("GCN", "MLP_local")}
        self.params["B3_GB"] = json.loads(next(r["params"] for r in sel if r["method"] == "B3_GB"))
        self.S, self.L, self.RL = S, L, RL
        allS = np.arange(S.S)
        self.stats = T.fit_stats(S.D, S.MD, allS)
        self.XS = T.node_tensor_from_stats(S.D, S.MD, S.node_kind, S.iface_dev, S.iface_link, self.stats)
        self.actS = allS[S.active == 1]
        nS, nL = len(S.candidates), len(L.candidates)
        A_S = G.incidence_adjacency(np.load(Path(S.dir) / "graph" / "edge_index.npy"), nS)
        A_L = G.incidence_adjacency(np.load(Path(L.dir) / "graph" / "edge_index.npy"), nL)
        self.P = {"GCN": (A_S, A_L), "MLP_local": (np.eye(nS), np.eye(nL))}
        v1 = json.loads((ROOT / "configs" / "p4_baselines_small_S1.json").read_text(encoding="utf-8"))
        b3 = RS.B3(S, "GB", v1["methods"]["B3_local"]["models"]["GB"], v1["seed"])
        F = b3.F.shape[2]
        self.gb = RS.make_model("GB", self.params["B3_GB"], v1["seed"]).fit(b3.F.reshape(-1, F), b3.y.reshape(-1))
        self.F = F

    def node_input(self, d):
        return T.node_tensor_from_stats(d.D, d.MD, d.node_kind, d.iface_dev, d.iface_link, self.stats)

    def score(self, windows):
        """Scores [n_windows, 78] per method and seed on the full LARGE export plus the given one-sample windows."""
        XL = self.node_input(self.L)
        Xw = np.concatenate([self.node_input(w) for w in windows]) if windows else XL[:0]
        full, case, loss = {}, {}, {}
        for name in ("GCN", "MLP_local"):
            P_S, P_L = self.P[name]
            full[name], case[name] = {}, {}
            for seed in self.seeds:
                (sL, sw), loss[(name, seed)] = T.fit_predict_transfer(self.XS[self.actS], self.S.target[self.actS], P_S,
                                                                      [(XL, P_L), (Xw, P_L)], self.params[name], self.budget, seed)
                full[name][seed], case[name][seed] = sL, sw
        FL = self.RL.b3_candidate(self.L)
        full["B3_GB"] = {"": self.gb.predict_proba(FL.reshape(-1, self.F))[:, 1].reshape(FL.shape[:2])}
        Fw = np.concatenate([self.RL.b3_candidate(w) for w in windows]) if windows else FL[:0]
        case["B3_GB"] = {"": self.gb.predict_proba(Fw.reshape(-1, self.F))[:, 1].reshape(Fw.shape[:2])}
        return full, case, loss, XL, Xw, FL, Fw


def verify(full, saved_path, cand):
    """Recreated scores vs the saved per_sample_scores.csv, every LARGE active window and seed."""
    cols = [f"s_{c}" for c in cand]
    rows, worst = [], {}
    for r in read_csv(saved_path):
        if r["method"] not in METHODS:
            continue
        seed = int(r["seed"]) if r["seed"] != "" else ""
        i = int(r["sample_index"])
        s = full[r["method"]][seed][i]
        saved = np.array([float(r[k]) for k in cols])
        t = cand.index(r["target"])
        key = (r["method"], seed)
        w = worst.setdefault(key, {"n": 0, "max_abs_diff": 0.0, "rank_mismatch": 0})
        w["n"] += 1
        w["max_abs_diff"] = max(w["max_abs_diff"], float(np.abs(s - saved).max()))
        w["rank_mismatch"] += int(BM.pessimistic_rank(s, t) != int(r["rank"]))
    for (m, seed), w in sorted(worst.items(), key=lambda x: (METHODS.index(x[0][0]), str(x[0][1]))):
        rows.append({"method": m, "seed": seed, "windows": w["n"], "max_abs_score_diff": w["max_abs_diff"],
                     "rank_mismatches": w["rank_mismatch"]})
    return rows


# ------------------------------------------------------------------------------------------ cases
def measured_rows(case, w, watch, end_order, end_device):
    rows = []
    for name in watch:
        c = w.candidates.index(name)
        if c < w.n_dev:
            blocks = [("dev", c, "device", "")]
        else:
            blocks = [("link", c - w.n_dev, "link", "")] + [("end", e, "interface_end", end_device[e])
                                                             for e in E.link_ends(w, name, end_order)]
        for blk, row, kind, dev in blocks:
            for f, fname in enumerate(w.names[blk]):
                obs = bool(w.MD[blk][0, row, f])
                rows.append({"case": case, "element": name, "part": kind, "end_device": dev, "feature": fname,
                             "observed": int(obs), "value": float(w.X[blk][0, row, f]) if obs else "",
                             "delta_vs_warmup": float(w.D[blk][0, row, f]) if obs else ""})
    return rows


def summarize(case, pert, method, scores, cand, watch, base=None):
    """One row: per-seed ranks of the watched candidates, seed-mean probability, top 3 (seed-mean)."""
    seeds = sorted(scores, key=str)
    S = np.array([scores[s] for s in seeds])                         # [seeds, 78]
    prob = S if method == "B3_GB" else E.softmax(S)
    mean = prob.mean(0)
    order = np.argsort(-mean, kind="stable")
    row = {"case": case, "perturbation": pert, "method": method, "seeds": len(seeds),
           "top3": "|".join(f"{cand[j]}:{mean[j]:.3f}" for j in order[:3])}
    for name in watch:
        j = cand.index(name)
        ranks = [BM.pessimistic_rank(s, j) for s in S]
        row[f"{name}_rank_per_seed"] = "|".join(map(str, ranks))
        row[f"{name}_rank_mean_prob"] = BM.pessimistic_rank(mean, j)
        row[f"{name}_prob"] = float(mean[j])
        if base is not None:
            row[f"{name}_d_prob"] = float(mean[j] - base[f"{name}_prob"])
            row[f"{name}_d_rank_mean_prob"] = row[f"{name}_rank_mean_prob"] - base[f"{name}_rank_mean_prob"]
    return row


def main():
    t0 = time.time()
    c = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    check_pins(c)
    tr = import_file("run_p4_transfer", "scripts/run_p4_transfer.py")
    raw_t = json.loads((ROOT / c["frozen_inputs"]["transfer_contract"]).read_text(encoding="utf-8"))
    tr.check_pins(raw_t)
    data, _ = tr.load_data(raw_t)
    (RS, S), (RL, Lfull) = data["source"], data["target"]
    L = T.LabelFree(Lfull)                                  # inputs only until every score exists
    man = json.loads((ROOT / L.dir / "manifest.json").read_text(encoding="utf-8"))
    end_order = [i["end"] for i in man["graph"]["interfaces"]]
    end_device = [i["device"] for i in man["graph"]["interfaces"]]
    cand = L.candidates
    structure = type(Lfull).structure

    ops = c["evidence_operations"]
    windows, index, measured, realism = [], [], [], []
    support = E.Support([Lfull, S])
    for case in c["cases"]:
        i = case["sample_index"]
        w = E.Window(L, i, structure)
        measured += measured_rows(case["id"], w, case["watch"], end_order, end_device)
        windows.append(w)
        index.append((case["id"], "none", case))
        for p in case["perturbations"]:
            if p["op"] == "swap_links":
                pw = E.apply(w, "swap_links", swap=p["links"], end_order=end_order)
            else:
                pw = E.apply(w, p["op"], E.elements(w, p, ops[p["features"]], end_order))
            touched = E.changed(w, pw)
            if not touched:
                raise SystemExit(f"{case['id']}/{p['id']} changes nothing")
            checks = [support.check(pw, b, r) for b, r in touched]
            realism.append({"case": case["id"], "perturbation": p["id"], "op": p["op"], "elements_changed": len(touched),
                            "mask_patterns_seen": int(all(a for a, _ in checks)),
                            "values_inside_observed_range": int(all(b for _, b in checks)),
                            "flagged_unrealistic": int(p["unrealistic"] or not all(a and b for a, b in checks)),
                            "physical_note": p["physical_note"]})
            windows.append(pw)
            index.append((case["id"], p["id"], case))

    print(f"[{time.time() - t0:4.0f}s] refitting the transferred models", flush=True)
    M = Models(tr, S, RS, RL, L, raw_t)
    full, case_scores, loss, XL, Xw, FL, Fw = M.score(windows)

    # the unchanged case windows must reproduce the full-export inputs and scores exactly
    for k, (cid, pid, case) in enumerate(index):
        if pid == "none":
            i = case["sample_index"]
            if not (np.array_equal(Xw[k], XL[i]) and np.array_equal(Fw[k], FL[i])):
                raise SystemExit(f"{cid}: one-window inputs differ from the full-export inputs")
            for m in METHODS:
                for seed in full[m]:
                    if not np.array_equal(case_scores[m][seed][k], full[m][seed][i]):
                        raise SystemExit(f"{cid}: one-window scores differ for {m} seed {seed}")
    ver = verify(full, ROOT / Path(c["frozen_inputs"]["transfer_run_manifest"]).parent / "per_sample_scores.csv", list(cand))
    tol = c["models"]["verification"]["max_abs_score_diff"]
    bad = [r for r in ver if r["max_abs_score_diff"] > tol or r["rank_mismatches"]]
    if bad or len(ver) != 11 or any(r["windows"] != 540 for r in ver):
        raise SystemExit(f"recreated models do not reproduce the saved transfer scores: {bad or ver}")
    print(f"[{time.time() - t0:4.0f}s] verified against the saved scores", flush=True)

    rows, base = [], {}
    for k, (cid, pid, case) in enumerate(index):
        for m in METHODS:
            sc = {seed: case_scores[m][seed][k] for seed in case_scores[m]}
            r = summarize(cid, pid, m, sc, list(cand), case["watch"], None if pid == "none" else base[(cid, m)])
            if pid == "none":
                base[(cid, m)] = r
            rows.append(r)

    # ---- labels of the case windows: read only now, reported apart
    lw = {(r["experiment_id"], r["window_id"]): r for r in read_csv(ROOT / "data" / "processed" / TGT / "labels_window.csv")}
    amb = Lfull.ambiguity_sets(raw_t["profile"]["ambiguity_set"])
    fault = []
    for case in c["cases"]:
        i = case["sample_index"]
        s = Lfull.samples[i]
        lab = lw[(s["experiment_id"], s["window_id"])]
        if not Lfull.active[i] or cand[Lfull.target[i]] != lab["fault_target"]:
            raise SystemExit(f"{case['id']}: export label and labels_window disagree")
        fault.append({"case": case["id"], "sample_index": i, "experiment_id": s["experiment_id"], "window_id": s["window_id"],
                      "phase": lab["phase"], "fault_family": lab["fault_family"], "fault_target": lab["fault_target"],
                      "target_kind": lab["target_kind"],
                      **{k: lab[k] for k in lab if k.startswith("param_") and lab[k] != ""},
                      "structural_set_G1G2": "|".join(cand[x] for x in sorted(amb[i]))})
    write_outputs(c, ver, measured, rows, realism, fault, M, loss, time.time() - t0)


# ------------------------------------------------------------------------------------------ outputs
def write_csv(path, rows):
    fields = []
    for r in rows:
        fields += [k for k in r if k not in fields]
    fmt = lambda v: f"{v:.6g}" if isinstance(v, float) else v  # noqa: E731
    with path.open("w", newline="", encoding="utf-8") as h:
        w = csv.DictWriter(h, fieldnames=fields, lineterminator="\n", restval="")
        w.writeheader()
        w.writerows({k: fmt(v) for k, v in r.items()} for r in rows)


def write_outputs(c, ver, measured, rows, realism, fault, M, loss, seconds):
    OUT.mkdir(parents=True, exist_ok=True)
    for name, rs in (("verification.csv", ver), ("measured.csv", measured), ("scores.csv", rows), ("realism.csv", realism),
                     ("injected_fault.csv", fault)):
        write_csv(OUT / name, rs)
    (OUT / "CASES.md").write_text(report(c, ver, measured, rows, realism, fault), encoding="utf-8", newline="\n")
    import sklearn
    import torch
    manifest = {
        "contract": c["contract"], "contract_sha256": sha256(CONTRACT_PATH),
        "frozen_inputs": c["frozen_inputs"],
        "models": {"params": M.params, "seeds": M.seeds, "budget": M.budget,
                   "final_train_loss": {f"{m}_seed{s}": round(v, 6) for (m, s), v in loss.items()},
                   "checkpoints": "recreated (no weights were saved by the transfer run); verified against saved scores"},
        "verification": ver,
        "cases": [{"id": x["id"], "sample_index": x["sample_index"]} for x in c["cases"]],
        "labels_read_after_scoring": True,
        "code": {rel: sha256(ROOT / rel) for rel in CODE},
        "environment": {"python": platform.python_version(), "numpy": np.__version__, "torch": torch.__version__,
                        "scikit-learn": sklearn.__version__},
        "wall_seconds": round(seconds),
        "files": {p.name: sha256(p) for p in sorted(OUT.iterdir()) if p.name != "run_manifest.json"},
    }
    (OUT / "run_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"results -> {OUT}")


def _num(v, nd=3):
    return "-" if v == "" else f"{v:+.{nd}f}" if isinstance(v, float) and v < 0 else f"{v:.{nd}f}"


def report(c, ver, measured, rows, realism, fault):
    L = ["# P5 explainability cases on the SMALL → LARGE transfer (contract `p5-explain-cases-v1`)", "",
         "Generated by `scripts/run_p5_explain.py`. Reading and limits: `docs/graph_ai/P5_EXPLAIN_CASES.md`.", "",
         "## Model check", "",
         "No weights were saved by the transfer run, so the models were refitted (frozen configuration, all SMALL "
         "training windows, same seeds) and compared with the saved scores on all 540 LARGE active windows.", "",
         "| method | seed | windows | max abs score diff | rank mismatches |", "|---|---|---|---|---|"]
    L += [f"| {r['method']} | {r['seed']} | {r['windows']} | {r['max_abs_score_diff']:.1e} | {r['rank_mismatches']} |" for r in ver]
    fi = {f["case"]: f for f in fault}
    ri = {(r["case"], r["perturbation"]): r for r in realism}
    for case in c["cases"]:
        cid = case["id"]
        L += ["", f"## {cid}", "", f"Window: sample {case['sample_index']}. Why this case: {case['why']}.", "",
              "### 1. Measured (inputs only: value and change vs the experiment's own warm-up)", "",
              "| element | part | end device | feature | value | Δ vs warm-up |", "|---|---|---|---|---|---|"]
        for m in measured:
            if m["case"] != cid:
                continue
            if m["observed"] and abs(m["delta_vs_warmup"]) < 0.005 and m["part"] != "device":
                continue
            L.append(f"| {m['element']} | {m['part']} | {m['end_device']} | {m['feature']} | "
                     f"{_num(m['value'], 2) if m['observed'] else 'not observed'} | {_num(m['delta_vs_warmup'], 2) if m['observed'] else '-'} |")
        L += ["", "Rows with |Δ| < 0.005 on links and interface ends are left out.", "",
              "### 2. Model behaviour (top 3 by seed-mean probability; ranks per seed)", "",
              "| perturbation | method | top 3 | " + " | ".join(f"{w} rank (per seed) · p" for w in case["watch"][:3]) + " |",
              "|---|---|---|" + "---|" * len(case["watch"][:3])]
        for r in rows:
            if r["case"] != cid:
                continue
            cells = []
            for w in case["watch"][:3]:
                s = f"{r[f'{w}_rank_mean_prob']} ({r[f'{w}_rank_per_seed']}) · {r[f'{w}_prob']:.3f}"
                if r["perturbation"] != "none":
                    s += f" (Δp {r[f'{w}_d_prob']:+.3f})"
                cells.append(s)
            L.append(f"| {r['perturbation']} | {r['method']} | {r['top3']} | " + " | ".join(cells) + " |")
        L += ["", "| perturbation | op | elements changed | mask patterns seen | values in range | flagged unrealistic | physical note |",
              "|---|---|---|---|---|---|---|"]
        for p in case["perturbations"]:
            x = ri[(cid, p["id"])]
            L.append(f"| {p['id']} | {x['op']} | {x['elements_changed']} | {'yes' if x['mask_patterns_seen'] else 'no'} | "
                     f"{'yes' if x['values_inside_observed_range'] else 'no'} | {'**yes**' if x['flagged_unrealistic'] else 'no'} | {x['physical_note']} |")
        f = fi[cid]
        params = ", ".join(f"{k[6:]} {v}" for k, v in f.items() if k.startswith("param_")) or "none"
        L += ["", "### 3. Injected fault (ground truth, read after scoring)", "",
              f"{f['fault_family']} on **{f['fault_target']}** ({f['target_kind']}), window {f['window_id']} "
              f"of {f['experiment_id']}, phase `{f['phase']}`; parameters: {params}. "
              f"G1+G2 structural set: {f['structural_set_G1G2'].replace('|', ', ')}."]
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()
