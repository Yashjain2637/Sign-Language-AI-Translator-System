#!/usr/bin/env python3
"""Prepare local landmark-only JSONL into a normalized dataset."""
from __future__ import annotations
import argparse
import json
from signai_ml.dataset import prepare_and_save


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw", nargs="+", help="one or more raw JSONL files; no video is read or stored")
    parser.add_argument("--output", default="data/processed/dataset.npz")
    parser.add_argument("--label-map", default="label_map.json")
    parser.add_argument("--dataset-id", help="optional dataset identifier")
    args = parser.parse_args()
    try:
        result = prepare_and_save(args.raw, args.output, args.label_map, args.dataset_id)
    except (OSError, ValueError, KeyError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
