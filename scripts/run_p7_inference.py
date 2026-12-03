#!/usr/bin/env python3
"""P7 offline inference for one recorded experiment (contract p7-offline-inference-v1).

    python scripts/p7_prepare_model.py          # once: recreate and verify the model
    python scripts/run_p7_inference.py          # infer -> verify -> bundle

Three stages, run in this order and kept apart:

1. infer   (label-free) raw icmp_probes.csv + port_window_deltas.csv + topology -> staged one-experiment
           dataset -> G1+G2 features (warm-up reference = first R windows) -> B3 candidate rows -> the saved
           model (hash-checked before loading) -> scores of all 78 candidates for every post-warm-up window.
           Reads no label, no incident.json and no saved prediction. Writes computed_scores.csv, inference.json.
2. verify  (frozen results read here only) computed features vs the recorded LARGE export, computed scores
           vs the saved v5 B3_GB scores of the same windows. Writes parity.json.
3. bundle  replay bundle "Computed from recorded telemetry" for the P6 viewer. The injected fault is read
           only now, after the scores file is written and hashed, and is kept in its own ground_truth section.

Options: --raw DIR and --out DIR run stage 1 on another folder into another output folder (used by the
label-removal test); --infer-only stops after stage 1.
"""
import argparse
import csv
import hashlib
import importlib.util
import json
import pickle
import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from smartmall import benchmark as BM  # noqa: E402
from smartmall import inference as I  # noqa: E402

CONTRACT_PATH = ROOT / "configs" / "p7_inference_v1.json"
EXPORT = ROOT / "data" / "interim" / "graph_tensors" / "dataset-large-phase4c-final" / "G1_G2__recorded"
DATASET = ROOT / "data" / "processed" / "dataset-large-phase4c-final"
EVAL = ROOT / "data" / "eval_meta" / "dataset-large-phase4c-final"
SCORE_KIND = "per-candidate GB probability (single fit; scores do not sum to 1)"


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


def r9(x):
    return round(float(x), 9)


def ranking(score, cand):
    """Full ranking of one window: order, pessimistic rank and tie size per candidate (scores rounded to 9 d.p.)."""
    rounded = [BM._r(v) for v in score]
    order = [int(j) for j in np.argsort(-np.asarray(score), kind="stable")]
    return {"order": [cand[j] for j in order],
            "score": {c: r9(score[j]) for j, c in enumerate(cand)},
            "rank": {c: BM.pessimistic_rank(score, j) for j, c in enumerate(cand)},
            "tie_size": {c: sum(1 for v in rounded if v == rounded[j]) for j, c in enumerate(cand)}}


def top_with_ties(rk, n=3):
    rows = [{"position": k + 1, "id": c, "score": rk["score"][c], "rank": rk["rank"][c], "tie_size": rk["tie_size"][c]}
            for k, c in enumerate(rk["order"][:n])]
    last = rk["score"][rk["order"][n - 1]]
    more = sum(1 for c in rk["order"][n:] if rk["score"][c] == last)
    return {"rows": rows, "more_at_cutoff": more}


# ------------------------------------------------------------------------------------------ 1. infer
def load_model(c, manifest_path):
    man = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
    art = ROOT / man["artifact"]["path"]
    if not art.exists():
        raise SystemExit(f"{art} missing: run scripts/p7_prepare_model.py first")
    if sha256(art) != man["artifact"]["sha256"]:
        raise SystemExit("model artifact does not match model_manifest.json; refusing to unpickle it")
    if man["contract_sha256"] != sha256(CONTRACT_PATH):
        raise SystemExit("model was prepared under another contract version; rerun p7_prepare_model.py")
    return pickle.loads(art.read_bytes()), man


def infer(c, raw_dir, stage_dir, out_dir):
    """Label-free: raw files -> features -> scores. Returns the computed result (also written to out_dir)."""
    R = import_file("p4_baselines", "scripts/run_p4_baselines.py")
    model, man = load_model(c, ROOT / c["outputs"]["results"] / "model_manifest.json")
    inf = c["inference"]
    exp = I.stage(raw_dir, ROOT / inf["topology"], inf["protocol_version"], stage_dir)
    data = I.Computed(stage_dir)
    data.structure = lambda: R.Data.structure(data)
    F = R.b3_candidate(data)
    if F.shape[2] != man["training"]["features"]:
        raise SystemExit("B3 candidate rows have another width than the training rows")
    scores = model.predict_proba(F.reshape(-1, F.shape[2]))[:, 1].reshape(F.shape[:2])
    cand = data.candidates
    windows = []
    for s, sc in zip(data.samples, scores):
        rk = ranking(sc, cand)
        windows.append({"window_id": s["window_id"], "window_position": s["window_position"], "ranking": rk,
                        "top3": top_with_ties(rk)})
    sel = inf["selected_window"]
    result = {"contract": c["contract"], "experiment_id": exp, "method": man["method"], "score_kind": SCORE_KIND,
              "model_sha256": man["artifact"]["sha256"], "candidates": cand,
              "reference_windows": [w["window_id"] for w in data.window_log if w["reference"]],
              "scored_windows": [w["window_id"] for w in windows], "selected_window": sel,
              "selected": next(w for w in windows if w["window_id"] == sel),
              "inputs_read": sorted(I.RAW_INPUTS) + [inf["topology"]]}
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    with (out / "computed_scores.csv").open("w", newline="", encoding="utf-8") as h:
        w = csv.writer(h, lineterminator="\n")
        w.writerow(["experiment_id", "window_id", "window_position", "candidate", "score", "rank", "tie_size"])
        for win in windows:
            rk = win["ranking"]
            for cid in rk["order"]:
                w.writerow([exp, win["window_id"], win["window_position"], cid, f"{rk['score'][cid]:.9f}", rk["rank"][cid], rk["tie_size"][cid]])
    summary = {k: v for k, v in result.items() if k != "selected"} | {"selected_top3": result["selected"]["top3"]}
    (out / "inference.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8", newline="\n")
    result["_data"], result["_scores"] = data, scores
    return result


# ------------------------------------------------------------------------------------------ 2. verify
def verify(c, res):
    """Parity with the frozen results. Never feeds back into the computed scores."""
    data, scores, exp, cand = res["_data"], res["_scores"], res["experiment_id"], res["candidates"]
    man = json.loads((EXPORT / "manifest.json").read_text(encoding="utf-8"))
    tr_man_path = ROOT / c["model"]["transfer_run_manifest"]
    tr_man = json.loads(tr_man_path.read_text(encoding="utf-8"))
    if sha256(EXPORT / "manifest.json") != tr_man["inputs"]["dataset-large-phase4c-final export manifest"]:
        raise SystemExit("LARGE export differs from the one the v5 run used")
    samples = read_csv(EXPORT / "samples.csv")
    idx = [i for i, s in enumerate(samples) if s["experiment_id"] == exp]
    feat = {"graph_equal": man["graph"]["candidates"] == cand and
            [(i["device"], i["link_id"], i["end"]) for i in man["graph"]["interfaces"]] ==
            [(i["device"], i["link_id"], i["end"]) for i in data.interfaces],
            "feature_names_equal": [man["features"][k] for k in ("device", "interface_end", "link")] ==
            [data.names[k] for k in I.BLOCKS],
            "windows_equal": [samples[i]["window_id"] for i in idx] == [s["window_id"] for s in data.samples], "arrays": {}}
    for p in ("X", "M", "D", "MD"):
        for k in I.BLOCKS:
            a = np.load(EXPORT / "features" / f"{p}_{k}.npy")[idx]
            b = getattr(data, p)[k]
            feat["arrays"][f"{p}_{k}"] = bool(a.shape == b.shape and np.array_equal(a.astype(b.dtype), b))
    feat["all_equal"] = feat["graph_equal"] and feat["feature_names_equal"] and feat["windows_equal"] and all(feat["arrays"].values())
    cols = [f"s_{x}" for x in cand]
    by_win = {r["window_id"]: r for r in read_csv(tr_man_path.parent / "per_sample_scores.csv")
              if r["method"] == c["model"]["method"] and r["experiment_id"] == exp}
    wins = []
    for s, sc in zip(data.samples, scores):
        r = by_win.get(s["window_id"])
        if r is None:
            wins.append({"window_id": s["window_id"], "v5_saved": False})
            continue
        saved = np.array([float(r[k]) for k in cols])
        t = cand.index(r["target"])
        top_c = [cand[j] for j in np.argsort(-np.round(sc, 6), kind="stable")[:3]]
        top_s = [cand[j] for j in np.argsort(-saved, kind="stable")[:3]]
        wins.append({"window_id": s["window_id"], "v5_saved": True, "max_abs_score_diff": float(np.abs(sc - saved).max()),
                     "v5_rank_of_its_target": int(r["rank"]), "computed_rank_of_that_target": BM.pessimistic_rank(sc, t),
                     "top3_equal_at_v5_precision": top_c == top_s,
                     "full_order_equal_at_v5_precision": [cand[j] for j in np.argsort(-np.round(sc, 6), kind="stable")]
                     == [cand[j] for j in np.argsort(-saved, kind="stable")]})
    tol = c["model"]["verification"]["max_abs_score_diff"]
    saved_w = [w for w in wins if w["v5_saved"]]
    ok = feat["all_equal"] and saved_w and all(w["max_abs_score_diff"] <= tol and w["computed_rank_of_that_target"] == w["v5_rank_of_its_target"]
                                              and w["full_order_equal_at_v5_precision"] for w in saved_w)
    parity = {"contract": c["contract"], "experiment_id": exp, "features_vs_recorded_export": feat,
              "scores_vs_v5": {"tolerance": tol, "note": "v5 saved scores to 6 decimals; v5 saved active windows only", "windows": wins},
              "passed": bool(ok)}
    out = ROOT / c["outputs"]["results"]
    (out / "parity.json").write_text(json.dumps(parity, indent=2) + "\n", encoding="utf-8", newline="\n")
    if not ok:
        raise SystemExit(f"parity check failed: see {out / 'parity.json'}")
    return parity


# ------------------------------------------------------------------------------------------ 3. bundle
def bundle(c, res, parity):
    P6 = import_file("build_p6_replay_bundle", "scripts/build_p6_replay_bundle.py")
    p6c = json.loads(P6.CONTRACT_PATH.read_text(encoding="utf-8"))
    out_dir = ROOT / c["outputs"]["bundle"]
    p6 = json.loads((out_dir / "bundle.json").read_text(encoding="utf-8"))
    data, cand, v = res["_data"], res["candidates"], c["viewer"]
    if p6["candidates"] != cand:
        raise SystemExit("computed candidates differ from the P6 bundle candidates")
    i = data.window(res["selected_window"])

    class W:                                            # one-window view for the P6 telemetry functions
        X = {k: data.X[k][i:i + 1] for k in I.BLOCKS}
        D = {k: data.D[k][i:i + 1] for k in I.BLOCKS}
        MD = {k: data.MD[k][i:i + 1] for k in I.BLOCKS}
    tel = P6.element_telemetry(W, data, p6c)
    st = {e: P6.states(parts, p6c["change_thresholds"]) for e, parts in tel.items()}
    st = {e: x for e, x in st.items() if x}
    forbidden = re.compile(p6c["neutral_forbidden_regex"], re.I)
    if forbidden.search(v["title"] + " " + v["description"]):
        raise SystemExit("neutral computed-case text reveals the ground truth")
    rk = res["selected"]["ranking"]
    case = {"key": v["case_key"], "title": v["title"], "description": v["description"], "computed": True,
            "provenance": {"label": v["label"], "method": res["method"], "model_sha256": res["model_sha256"],
                           "inputs_read": res["inputs_read"], "reference_windows": res["reference_windows"],
                           "scored_windows": res["scored_windows"],
                           "parity": {"features_equal_recorded_export": parity["features_vs_recorded_export"]["all_equal"],
                                      "max_abs_score_diff_vs_v5": max(w["max_abs_score_diff"] for w in parity["scores_vs_v5"]["windows"] if w["v5_saved"]),
                                      "v5_windows_compared": sum(w["v5_saved"] for w in parity["scores_vs_v5"]["windows"])}},
            "methods": [res["method"]],
            "experiment_id": res["experiment_id"], "window_id": res["selected_window"], "watched": [],
            "telemetry": tel, "states": st,
            "rankings": {res["method"]: {"seeds": 1, "score_kind": SCORE_KIND, **rk, "per_seed_rank": None}},
            "perturbations": []}
    scores_sha = sha256(ROOT / c["outputs"]["results"] / "computed_scores.csv")

    # ---- ground truth: read only now, after every score is written and hashed
    lab = next(r for r in read_csv(DATASET / "labels_window.csv")
               if (r["experiment_id"], r["window_id"]) == (res["experiment_id"], res["selected_window"]))
    ee = next(r for r in read_csv(EVAL / "experiment_eval.csv") if r["experiment_id"] == res["experiment_id"])
    truth = {"fault_family": lab["fault_family"], "fault_target": lab["fault_target"], "target_kind": lab["target_kind"],
             "phase": lab["phase"], "structural_set_G1G2": sorted((t for t in ee["set_device_G1G2"].split("|") if t), key=cand.index),
             "why_selected": "Recorded L40 window of P5/P6 case 1, scored end to end from the raw telemetry in P7.",
             "computed_rank_of_target": rk["rank"][lab["fault_target"]] if lab["fault_target"] else None,
             "perturbation_notes": {}}
    if re.search(rf"\b{re.escape(truth['fault_target'])}\b", v["title"] + " " + v["description"]):
        raise SystemExit("neutral computed-case text names the target")
    b = {"contract": c["contract"], "label": v["label"], "scored_before_labels": {"computed_scores.csv": scores_sha},
         "cases": [case], "ground_truth": {v["case_key"]: truth}}
    text = json.dumps(b, ensure_ascii=False, separators=(",", ":"))
    (out_dir / "computed_bundle.json").write_text(text + "\n", encoding="utf-8", newline="\n")
    (out_dir / "computed_bundle.js").write_text("window.P6_COMPUTED = " + text + ";\n", encoding="utf-8", newline="\n")
    manifest = {"contract": c["contract"], "contract_sha256": sha256(CONTRACT_PATH),
                "inputs": {"model_manifest.json": sha256(ROOT / c["outputs"]["results"] / "model_manifest.json"),
                           "computed_scores.csv": scores_sha, "P6 bundle.json (topology, candidates)": sha256(out_dir / "bundle.json"),
                           **{f"raw {n}": sha256(Path(ROOT / c["inference"]["raw_dir"]) / n) for n in I.RAW_INPUTS},
                           "topology": sha256(ROOT / c["inference"]["topology"])},
                "code": {rel: sha256(ROOT / rel) for rel in ("scripts/run_p7_inference.py", "src/smartmall/inference.py",
                                                             "src/smartmall/graph_export.py", "src/smartmall/feature_profiles.py",
                                                             "src/smartmall/dataset.py", "scripts/run_p4_baselines.py",
                                                             "scripts/build_p6_replay_bundle.py")},
                "files": {n: sha256(out_dir / n) for n in ("computed_bundle.json", "computed_bundle.js")}}
    (out_dir / "computed_bundle_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
    return b



def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--raw", help="raw experiment folder (default: the config's)")
    ap.add_argument("--out", help="output folder for stage 1 (default: the config's results folder)")
    ap.add_argument("--stage", help="staging folder for the one-experiment dataset")
    ap.add_argument("--infer-only", action="store_true")
    a = ap.parse_args()
    c = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    raw = Path(a.raw) if a.raw else ROOT / c["inference"]["raw_dir"]
    out = Path(a.out) if a.out else ROOT / c["outputs"]["results"]
    stage = Path(a.stage) if a.stage else ROOT / c["inference"]["stage_dir"]
    res = infer(c, raw, stage, out)
    t = res["selected"]["top3"]
    print(f"{res['experiment_id']} {res['selected_window']} ({res['method']}, warm-up {','.join(res['reference_windows'])}):")
    for r in t["rows"]:
        print(f"  {r['position']}. {r['id']:<12} score {r['score']:.6f}  rank {r['rank']}" + (f"  (tie x{r['tie_size']})" if r["tie_size"] > 1 else ""))
    if t["more_at_cutoff"]:
        print(f"  + {t['more_at_cutoff']} more candidates share the place-3 score")
    if a.infer_only:
        return
    if a.raw or a.out:
        raise SystemExit("--raw/--out are for stage 1 only; add --infer-only")
    parity = verify(c, res)
    print(f"parity: features equal recorded export = {parity['features_vs_recorded_export']['all_equal']}; "
          + "; ".join(f"{w['window_id']} max|diff| {w['max_abs_score_diff']:.1e} rank {w['computed_rank_of_that_target']}={w['v5_rank_of_its_target']}"
                      for w in parity["scores_vs_v5"]["windows"] if w["v5_saved"]))
    bundle(c, res, parity)
    print(f"bundle -> {ROOT / c['outputs']['bundle'] / 'computed_bundle.js'}")


if __name__ == "__main__":
    main()
