#!/usr/bin/env python3
"""P7 step 1: recreate the frozen SMALL -> LARGE B3_GB model once and save it (contract p7-offline-inference-v1).

    python scripts/p7_prepare_model.py

Fits B3_GB exactly as p4-transfer-v5 did: HistGradientBoosting with the v5-selected parameters
(selection.csv), the v1 seed, on the per-candidate B3 rows of every SMALL training window. B3_GB has no
fitted preprocessing: its candidate rows are fixed functions of the G1+G2 deltas (no scaler, no
statistics fitted on data).

Verification (the only place the frozen v5 predictions are read): the recreated model scores the whole
recorded LARGE export and must reproduce the saved v5 B3_GB scores and target ranks on all 540 active
windows, and the selected L40 window in particular.

Writes the model to the git-ignored artifact path of the config and a committed model manifest
(configuration, dependency versions, input and code hashes, model hash, verification) to the results folder.
"""
import hashlib
import importlib.util
import json
import pickle
import platform
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from smartmall import benchmark as BM  # noqa: E402
from smartmall import transfer as T  # noqa: E402

CONTRACT_PATH = ROOT / "configs" / "p7_inference_v1.json"
CODE = ("scripts/p7_prepare_model.py", "scripts/run_p4_baselines.py", "scripts/run_p4_transfer.py",
        "src/smartmall/transfer.py", "src/smartmall/benchmark.py")


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def sha_array(a):
    a = np.ascontiguousarray(a)
    return hashlib.sha256(str(a.dtype).encode() + str(a.shape).encode() + a.tobytes()).hexdigest()


def import_file(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def check_frozen(m):
    for rel, h in ((m["transfer_contract"], m["transfer_contract_sha256"]), (m["transfer_run_manifest"], m["transfer_run_manifest_sha256"])):
        if sha256(ROOT / rel) != h:
            raise SystemExit(f"{rel} differs from the frozen file pinned in {CONTRACT_PATH.name}")
    man_path = ROOT / m["transfer_run_manifest"]
    man = json.loads(man_path.read_text(encoding="utf-8"))
    for name, h in man["files"].items():
        if sha256(man_path.parent / name) != h:
            raise SystemExit(f"frozen v5 result {name} changed")
    return man_path


def main():
    c = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    m = c["model"]
    man_path = check_frozen(m)
    tr = import_file("run_p4_transfer", "scripts/run_p4_transfer.py")
    raw_t = json.loads((ROOT / m["transfer_contract"]).read_text(encoding="utf-8"))
    tr.check_pins(raw_t)
    data, _ = tr.load_data(raw_t)
    (RS, S), (RL, Lfull) = data["source"], data["target"]

    # ---- fit (SMALL only)
    sel = tr.read_csv(man_path.parent / "selection.csv")
    params = json.loads(next(r["params"] for r in sel if r["method"] == m["method"] and r["selected"] == "1"))
    v1 = json.loads((ROOT / m["baseline_config"]).read_text(encoding="utf-8"))
    seed = v1["seed"]
    b3 = RS.B3(S, "GB", v1["methods"]["B3_local"]["models"]["GB"], seed)
    F = b3.F.shape[2]
    Xtr, ytr = b3.F.reshape(-1, F), b3.y.reshape(-1)
    model = RS.make_model("GB", params, seed).fit(Xtr, ytr)
    print(f"fitted B3_GB {params} seed {seed} on {Xtr.shape[0]} SMALL candidate rows x {F} features", flush=True)

    # ---- verification against the frozen v5 predictions (separate from any inference input)
    cand = list(Lfull.candidates)
    FL = RL.b3_candidate(T.LabelFree(Lfull))
    full = model.predict_proba(FL.reshape(-1, F))[:, 1].reshape(FL.shape[:2])
    cols = [f"s_{x}" for x in cand]
    n, worst, mism, sel_row = 0, 0.0, 0, None
    want = (c["inference"]["raw_dir"].rstrip("/").split("/")[-1], c["inference"]["selected_window"])
    for r in tr.read_csv(man_path.parent / "per_sample_scores.csv"):
        if r["method"] != m["method"]:
            continue
        i = int(r["sample_index"])
        saved = np.array([float(r[k]) for k in cols])
        t = cand.index(r["target"])
        n += 1
        worst = max(worst, float(np.abs(full[i] - saved).max()))
        mism += int(BM.pessimistic_rank(full[i], t) != int(r["rank"]))
        if (r["experiment_id"], r["window_id"]) == want:
            sel_row = (i, r, saved)
    if sel_row is None:
        raise SystemExit("the selected window has no saved v5 B3_GB row")
    i, r, saved = sel_row
    ver = {"windows": n, "max_abs_score_diff": worst, "target_rank_mismatches": mism,
           "selected_window": {"experiment_id": want[0], "window_id": want[1], "sample_index": i,
                               "max_abs_score_diff": float(np.abs(full[i] - saved).max()),
                               "same_order": [cand[j] for j in np.argsort(-np.round(full[i], 9), kind="stable")]
                               == [cand[j] for j in np.argsort(-np.round(saved, 9), kind="stable")],
                               "saved_rank_of_saved_target": int(r["rank"]),
                               "recreated_rank_of_saved_target": BM.pessimistic_rank(full[i], cand.index(r["target"]))}}
    tol = m["verification"]
    if n != 540 or worst > tol["max_abs_score_diff"] or mism != tol["rank_mismatches"] or not ver["selected_window"]["same_order"]:
        raise SystemExit(f"recreated B3_GB does not reproduce the saved v5 scores: {ver}")
    print(f"verified on {n} v5 windows: max |diff| {worst:.2e}, rank mismatches {mism}", flush=True)

    # ---- save
    art = ROOT / m["artifact"]
    art.parent.mkdir(parents=True, exist_ok=True)
    art.write_bytes(pickle.dumps(model, protocol=5))
    import sklearn
    out = ROOT / c["outputs"]["results"]
    out.mkdir(parents=True, exist_ok=True)
    manifest = {
        "contract": c["contract"], "contract_sha256": sha256(CONTRACT_PATH),
        "method": m["method"], "estimator": "sklearn HistGradientBoostingClassifier",
        "params": params, "fixed_params": {"early_stopping": False, "class_weight": "balanced", "random_state": seed},
        "fitted_preprocessing": "none (B3 candidate rows are fixed functions of the G1+G2 deltas and masks)",
        "training": {"dataset": "small_dataset_v2 (every SMALL window)", "rows": int(Xtr.shape[0]), "features": int(F),
                     "positives": int(ytr.sum()), "X_sha256": sha_array(Xtr), "y_sha256": sha_array(ytr)},
        "inputs": {"transfer contract": sha256(ROOT / m["transfer_contract"]),
                   "transfer run manifest": sha256(man_path),
                   "baseline config": sha256(ROOT / m["baseline_config"]),
                   "SMALL export manifest": sha256(Path(S.dir) / "manifest.json"),
                   "LARGE export manifest (verification only)": sha256(Path(Lfull.dir) / "manifest.json")},
        "code": {rel: sha256(ROOT / rel) for rel in CODE},
        "versions": {"python": platform.python_version(), "numpy": np.__version__, "scikit-learn": sklearn.__version__,
                     "platform": platform.platform()},
        "artifact": {"path": m["artifact"], "format": "pickle protocol 5 (load only after its sha256 matches)",
                     "sha256": sha256(art), "bytes": art.stat().st_size},
        "verification_against_v5": ver,
    }
    (out / "model_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"model -> {art} ({art.stat().st_size} bytes, sha256 {manifest['artifact']['sha256'][:16]})")
    print(f"manifest -> {out / 'model_manifest.json'}")


if __name__ == "__main__":
    main()
