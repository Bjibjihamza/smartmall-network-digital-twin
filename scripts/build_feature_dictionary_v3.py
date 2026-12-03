#!/usr/bin/env python3
"""Write feature_dictionary_v3.csv beside a dataset's v2 feature_dictionary.csv (P3 step 1).

    python scripts/build_feature_dictionary_v3.py data/processed/small_dataset_v2 \
        data/processed/dataset-large-phase4c-final

The v2 dictionary is only read. The v3 rows come from smartmall.feature_profiles.v3_dictionary_rows:
the v2 rows plus an explicit feature_group column (G1, G2, G3, excluded, none), the P3 step 1
reclassifications and the derived node features used by the profiles.
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from smartmall.feature_profiles import write_v3_dictionary  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("datasets", nargs="+", type=Path, help="dataset folders containing feature_dictionary.csv")
    args = ap.parse_args()
    for d in args.datasets:
        if not (d / "feature_dictionary.csv").is_file():
            sys.exit(f"{d}: no feature_dictionary.csv")
        print(f"wrote {write_v3_dictionary(d)}")


if __name__ == "__main__":
    main()
