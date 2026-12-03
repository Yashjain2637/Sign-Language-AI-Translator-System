"""Dataset IO for consented landmark-only records."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable
import numpy as np

from .features import N_FEATURES, LandmarkValidationError, normalize_landmarks, validate_feature_matrix
from .labels import build_label_map, save_label_map

REQUIRED_METADATA = ("label", "signer_id", "session_id", "dataset_id", "variation")


def iter_raw_records(paths: Iterable[str | Path]):
    for path_value in paths:
        path = Path(path_value)
        if not path.exists():
            raise FileNotFoundError(f"raw dataset file does not exist: {path}")
        with path.open(encoding="utf-8") as handle:
            for line_no, line in enumerate(handle, start=1):
                if not line.strip():
                    continue
                try:
                    record = json.loads(line)
                except json.JSONDecodeError as exc:
                    raise ValueError(f"invalid JSON at {path}:{line_no}") from exc
                if not isinstance(record, dict):
                    raise ValueError(f"record at {path}:{line_no} is not an object")
                yield record


def prepare_records(records: Iterable[dict]):
    xs, labels, signers, sessions, datasets, variations, ids = [], [], [], [], [], [], []
    skipped = 0
    for position, record in enumerate(records):
        missing = [key for key in REQUIRED_METADATA if not str(record.get(key, "")).strip()]
        if missing:
            raise ValueError(f"record {position} is missing required metadata: {', '.join(missing)}")
        landmarks = record.get("landmarks")
        try:
            vector = normalize_landmarks(landmarks)
        except LandmarkValidationError as exc:
            skipped += 1
            raise ValueError(f"record {position} has invalid landmarks: {exc}") from exc
        xs.append(vector)
        labels.append(str(record["label"]).strip())
        signers.append(str(record["signer_id"]).strip())
        sessions.append(str(record["session_id"]).strip())
        datasets.append(str(record["dataset_id"]).strip())
        variations.append(str(record["variation"]).strip())
        ids.append(str(record.get("record_id", position)))
    if not xs:
        raise ValueError("no usable records found; collect consented labeled landmark samples first")
    return {
        "X": validate_feature_matrix(np.stack(xs)),
        "labels": np.asarray(labels, dtype=str),
        "signer_id": np.asarray(signers, dtype=str),
        "session_id": np.asarray(sessions, dtype=str),
        "dataset_id": np.asarray(datasets, dtype=str),
        "variation": np.asarray(variations, dtype=str),
        "record_id": np.asarray(ids, dtype=str),
        "skipped": np.asarray([skipped], dtype=np.int64),
    }


def save_processed(path: str | Path, prepared: dict[str, np.ndarray], label_to_id: dict[str, int], metadata: dict) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    y = np.asarray([label_to_id[label] for label in prepared["labels"].tolist()], dtype=np.int64)
    payload = {key: value for key, value in prepared.items() if key != "labels"}
    payload.update({"y": y, "labels": prepared["labels"], "metadata_json": np.asarray(json.dumps(metadata, sort_keys=True))})
    np.savez_compressed(path, **payload)


def load_processed(path: str | Path) -> dict[str, np.ndarray]:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"processed dataset does not exist: {path}; run prepare_dataset.py first")
    with np.load(path, allow_pickle=False) as data:
        result = {key: data[key] for key in data.files}
    result["X"] = validate_feature_matrix(result["X"])
    if len(result["X"]) == 0:
        raise ValueError("processed dataset is empty; no metrics or model can be produced")
    return result


def prepare_and_save(raw_paths: Iterable[str | Path], output: str | Path, label_map_path: str | Path, dataset_id: str | None = None) -> dict:
    prepared = prepare_records(iter_raw_records(raw_paths))
    label_to_id = build_label_map(prepared["labels"].tolist())
    save_label_map(label_map_path, label_to_id)
    metadata = {"dataset_id": dataset_id or str(prepared["dataset_id"][0]), "source_files": [str(p) for p in raw_paths], "record_count": int(len(prepared["X"])), "feature_count": N_FEATURES, "normalization": "per-hand wrist-origin / wrist-to-middle-MCP scale; up to 2 hands ordered by wrist x; + wrist offset"}
    save_processed(output, prepared, label_to_id, metadata)
    return {"records": len(prepared["X"]), "labels": label_to_id, "output": str(output), "label_map": str(label_map_path)}