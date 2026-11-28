#!/usr/bin/env python3
"""Copy campaign evidence to the external archive with SHA-256 verification (never deletes).

    python scripts/archive_evidence.py data/campaigns/<campaign_id> [...]              # dry run (default)
    python scripts/archive_evidence.py data/campaigns/<campaign_id> [...] --execute    # copy + verify

For each campaign it collects the campaign folder, every raw folder listed in its manifest
(`raw_relative_path`) and the collection-time audits `data/audits/<experiment_id>.json`, and
copies each file to the archive at the SAME repository-relative path (src/smartmall/paths.py).

Safety rules:
  * a file already in the archive with the same SHA-256 is skipped; with a different SHA-256
    the whole operation stops before copying anything (no overwrite, ever);
  * every copied file is re-read from the archive and its SHA-256 compared with the source;
  * nothing is deleted or moved. Removing the repository copies is a separate, manual step
    that needs explicit approval, after `catalog_small_data.py --verify`-style verification;
  * a receipt (file list with sizes and hashes, verification result) is written to
    data/validation/archive_receipts/ (with --execute) or printed (dry run).
"""

import argparse
import hashlib
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from smartmall.paths import archive_root  # noqa: E402


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def collect(campaign_dir):
    campaign_dir = (ROOT / campaign_dir).resolve() if not Path(campaign_dir).is_absolute() else Path(campaign_dir)
    manifest = json.loads((campaign_dir / "manifest.json").read_text(encoding="utf-8"))
    files = sorted(p for p in campaign_dir.rglob("*") if p.is_file())
    for run in manifest.get("runs", []):
        if run.get("raw_relative_path"):
            raw = ROOT / run["raw_relative_path"]
            if not raw.is_dir():
                raise SystemExit(f"raw folder missing in repository: {run['raw_relative_path']}")
            files += sorted(p for p in raw.rglob("*") if p.is_file())
        if run.get("experiment_id"):
            audit = ROOT / "data" / "audits" / f"{run['experiment_id']}.json"
            if audit.is_file():
                files.append(audit)
    return manifest["campaign_id"], files


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("campaigns", nargs="+")
    ap.add_argument("--execute", action="store_true", help="copy and verify (default: dry run)")
    args = ap.parse_args()
    arch = archive_root()
    if not arch.is_dir():
        raise SystemExit(f"archive not found: {arch}")
    plan, conflicts, total = [], [], 0
    for c in args.campaigns:
        cid, files = collect(c)
        for src in files:
            rel = src.relative_to(ROOT).as_posix()
            dst = arch / rel
            h = sha256(src)
            size = src.stat().st_size
            total += size
            state = "copy"
            if dst.exists():
                state = "present_identical" if sha256(dst) == h else "CONFLICT"
                if state == "CONFLICT":
                    conflicts.append(rel)
            plan.append({"campaign": cid, "path": rel, "bytes": size, "sha256": h, "state": state})
    n_copy = sum(1 for p in plan if p["state"] == "copy")
    print(f"archive: {arch}")
    print(f"{len(plan)} files ({total / 1e6:.1f} MB): {n_copy} to copy, "
          f"{sum(1 for p in plan if p['state'] == 'present_identical')} already archived, {len(conflicts)} conflicts")
    if conflicts:
        print("CONFLICTS (archive differs; nothing copied):", conflicts[:10])
        return 2
    free = shutil.disk_usage(arch).free
    if total > free:
        print(f"not enough space in the archive ({free / 1e9:.1f} GB free)")
        return 2
    if not args.execute:
        print("DRY RUN: nothing copied (use --execute)")
        return 0
    for p in plan:
        if p["state"] != "copy":
            continue
        dst = arch / p["path"]
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / p["path"], dst)
        p["verified"] = sha256(dst) == p["sha256"]
        p["state"] = "copied" if p["verified"] else "COPY_MISMATCH"
    bad = [p["path"] for p in plan if p["state"] == "COPY_MISMATCH"]
    receipt = {"created_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
               "archive_root": str(arch), "campaigns": sorted({p["campaign"] for p in plan}),
               "files": plan, "all_verified": not bad,
               "note": "Repository copies were NOT removed; removal requires explicit approval."}
    out = ROOT / "data" / "validation" / "archive_receipts"
    out.mkdir(parents=True, exist_ok=True)
    name = "receipt_" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + ".json"
    (out / name).write_text(json.dumps(receipt, indent=1) + "\n", encoding="utf-8")
    print(f"copied {sum(1 for p in plan if p['state'] == 'copied')}, mismatches {len(bad)}; receipt {out / name}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
