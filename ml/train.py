#!/usr/bin/env python3
"""Train a calibrated RandomForest baseline from consented landmark data only."""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from signai_ml.dataset import load_processed
from signai_ml.labels import load_label_map
from signai_ml.model import DEFAULT_UNKNOWN_THRESHOLD, make_artifact


def _split(X, y, groups, seed, test_size):
    from sklearn.model_selection import GroupShuffleSplit, train_test_split

    unique_groups = np.unique(groups)
    if len(unique_groups) >= 2:
        splitter = GroupShuffleSplit(n_splits=40, test_size=test_size, random_state=seed)
        for train_idx, test_idx in splitter.split(X, y, groups):
            if (
                len(np.unique(y[train_idx])) == len(np.unique(y))
                and len(np.unique(y[test_idx])) >= 1
            ):
                return train_idx, test_idx, "group_signer_session"
    try:
        train_idx, test_idx = train_test_split(
            np.arange(len(y)),
            test_size=test_size,
            random_state=seed,
            stratify=y,
        )
    except ValueError as exc:
        raise ValueError(
            "insufficient data for a stratified holdout; collect at least two samples "
            "per label and more than one signer/session where feasible"
        ) from exc
    return train_idx, test_idx, "stratified_random_fallback"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", default="data/processed/dataset.npz")
    parser.add_argument("--label-map", default="label_map.json")
    parser.add_argument("--output", default="model.joblib")
    parser.add_argument("--seed", type=int, default=20241001)
    parser.add_argument("--test-size", type=float, default=0.2)
    parser.add_argument("--trees", type=int, default=300)
    parser.add_argument(
        "--unknown-threshold", type=float, default=DEFAULT_UNKNOWN_THRESHOLD
    )
    args = parser.parse_args()
    if not 0 < args.test_size < 1 or args.trees < 1:
        parser.error("--test-size must be in (0,1) and --trees must be positive")
    if not 0 <= args.unknown_threshold <= 1:
        parser.error("--unknown-threshold must be between 0 and 1")

    try:
        from sklearn.calibration import CalibratedClassifierCV
        from sklearn.ensemble import RandomForestClassifier
        import joblib
    except ImportError as exc:
        parser.error(
            "training requires optional dependencies; install with "
            "pip install -r requirements-optional.txt"
        )

    try:
        data = load_processed(args.data)
        label_map = load_label_map(args.label_map)
        X, y = data["X"], data["y"].astype(int)
        if len(X) < 6 or len(np.unique(y)) < 2:
            raise ValueError(
                "insufficient actual data: need at least 6 samples and 2 labels; "
                "no model was written"
            )
        if any(np.sum(y == class_id) < 3 for class_id in np.unique(y)):
            raise ValueError(
                "calibration needs at least 3 samples per label; no model was written"
            )

        groups = np.char.add(
            np.char.add(data["signer_id"].astype(str), "::"),
            data["session_id"].astype(str),
        )
        train_idx, test_idx, split_method = _split(
            X, y, groups, args.seed, args.test_size
        )
        for class_id in np.unique(y):
            if int(np.sum(y[train_idx] == class_id)) < 3:
                raise ValueError(
                    "the training split has fewer than 3 samples for a label; "
                    "collect more signer/session variation; no model was written"
                )

        base_estimator = RandomForestClassifier(
            n_estimators=args.trees,
            random_state=args.seed,
            n_jobs=-1,
            class_weight="balanced_subsample",
        )
        estimator = CalibratedClassifierCV(
            estimator=base_estimator,
            method="sigmoid",
            cv=3,
        )
        estimator.fit(X[train_idx], y[train_idx])

        metadata = {
            "trained_at_utc": datetime.now(timezone.utc).isoformat(),
            "seed": args.seed,
            "split_method": split_method,
            "train_count": int(len(train_idx)),
            "test_count": int(len(test_idx)),
            "test_indices": [int(index) for index in test_idx],
            "model_type": "CalibratedClassifierCV(sigmoid, RandomForestClassifier)",
            "model_params": base_estimator.get_params(deep=False),
            "trees": args.trees,
            "confidence_calibrated": True,
            "calibration_method": "sigmoid",
            "calibration_cv": 3,
            "unknown_threshold": args.unknown_threshold,
            "dataset_metadata": data.get("metadata_json", np.asarray("{}")).item(),
        }
        artifact = make_artifact(
            estimator,
            label_map,
            metadata,
            args.unknown_threshold,
        )
        Path(args.output).parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(artifact, args.output)
    except (OSError, ValueError, KeyError) as exc:
        parser.error(str(exc))

    print(
        json.dumps(
            {
                "artifact": args.output,
                "split_method": split_method,
                "train_count": len(train_idx),
                "test_count": len(test_idx),
                "confidence_calibrated": True,
                "labels": label_map,
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
