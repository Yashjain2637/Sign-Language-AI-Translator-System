"""Stable, explicit label mapping for dataset and model artifacts."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable


def build_label_map(labels: Iterable[str]) -> dict[str, int]:
    cleaned = sorted({str(label).strip() for label in labels if str(label).strip()})
    if not cleaned:
        raise ValueError("cannot build a label map from an empty vocabulary")
    return {label: index for index, label in enumerate(cleaned)}


def save_label_map(path: str | Path, label_to_id: dict[str, int]) -> None:
    if not label_to_id:
        raise ValueError("label map must not be empty")
    normalized = {str(k): int(v) for k, v in label_to_id.items()}
    if sorted(normalized.values()) != list(range(len(normalized))):
        raise ValueError("label IDs must be contiguous starting at zero")
    payload = {"version": 1, "label_to_id": normalized, "id_to_label": {str(v): k for k, v in normalized.items()}}
    Path(path).write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def load_label_map(path: str | Path) -> dict[str, int]:
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    mapping = payload.get("label_to_id", payload)
    if not isinstance(mapping, dict) or not mapping:
        raise ValueError(f"label map {path} is empty or malformed")
    result = {str(k): int(v) for k, v in mapping.items()}
    if sorted(result.values()) != list(range(len(result))):
        raise ValueError("label IDs must be contiguous starting at zero")
    return result


def inverse_label_map(label_to_id: dict[str, int]) -> dict[int, str]:
    return {int(value): str(key) for key, value in label_to_id.items()}
