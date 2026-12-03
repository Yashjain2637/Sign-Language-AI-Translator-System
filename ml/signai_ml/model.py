"""Model artifact and inference helpers shared with the backend contract."""
from __future__ import annotations

import time
from typing import Any
import numpy as np
from .features import N_FEATURES, normalize_flattened, normalize_landmarks
from .labels import inverse_label_map

UNKNOWN_LABEL = "unknown"

DEFAULT_UNKNOWN_THRESHOLD = 0.60


def resolve_unknown_threshold(
    artifact: dict,
    override: float | None = None,
) -> float:
    """Resolve the threshold used consistently by prediction and evaluation."""
    threshold = override
    if threshold is None:
        metadata = artifact.get("model_metadata", {})
        if not isinstance(metadata, dict):
            raise ValueError("model metadata must be a mapping")
        threshold = metadata.get("unknown_threshold", DEFAULT_UNKNOWN_THRESHOLD)
    try:
        threshold = float(threshold)
    except (TypeError, ValueError) as exc:
        raise ValueError("unknown threshold must be between 0 and 1") from exc
    if not 0.0 <= threshold <= 1.0:
        raise ValueError("unknown threshold must be between 0 and 1")
    return threshold


def make_artifact(
    estimator: Any,
    label_to_id: dict[str, int],
    metadata: dict,
    unknown_threshold: float = DEFAULT_UNKNOWN_THRESHOLD,
) -> dict:
    unknown_threshold = resolve_unknown_threshold(
        {"model_metadata": {"unknown_threshold": unknown_threshold}}
    )
    model_metadata = {
        "feature_count": N_FEATURES,
        "normalization": "wrist-origin / wrist-to-middle-MCP Euclidean scale",
        **metadata,
        "unknown_threshold": unknown_threshold,
    }
    return {
        "artifact_version": 1,
        "estimator": estimator,
        "classes": [int(x) for x in getattr(estimator, "classes_", range(len(label_to_id)))],
        "label_mapping": {"label_to_id": {str(k): int(v) for k, v in label_to_id.items()}, "id_to_label": {str(k): v for k, v in inverse_label_map(label_to_id).items()}},
        "model_metadata": model_metadata,
    }


def _predict_vector(
    artifact: dict,
    vector: np.ndarray,
    threshold_override: float | None = None,
) -> tuple[str, float, bool]:
    estimator = artifact["estimator"]
    mapping = artifact["label_mapping"]["id_to_label"]
    probabilities = estimator.predict_proba(vector.reshape(1, -1))[0]
    index = int(np.argmax(probabilities))
    confidence = float(probabilities[index])
    predicted_id = int(estimator.classes_[index])
    threshold = resolve_unknown_threshold(artifact, threshold_override)
    rejected = confidence < threshold
    label = UNKNOWN_LABEL if rejected else str(mapping[str(predicted_id)])
    return label, confidence, rejected


def predict_landmarks(
    artifact: dict,
    landmarks,
    confidence_threshold: float | None = None,
) -> dict:
    vector = normalize_landmarks(landmarks)
    label, confidence, rejected = _predict_vector(
        artifact, vector, confidence_threshold
    )
    return {"label": label, "confidence": confidence, "unknown": rejected}


def predict_vector(
    artifact: dict,
    raw_or_normalized_vector,
    confidence_threshold: float | None = None,
) -> dict:
    """Predict from raw flattened landmarks; already normalized vectors are accepted only by explicit flag elsewhere."""
    vector = normalize_flattened(raw_or_normalized_vector)
    label, confidence, rejected = _predict_vector(
        artifact, vector, confidence_threshold
    )
    return {"label": label, "confidence": confidence, "unknown": rejected}


def predict_normalized(
    artifact: dict,
    normalized_vector,
    confidence_threshold: float | None = None,
) -> dict:
    vector = np.asarray(normalized_vector, dtype=np.float32)
    if vector.shape != (N_FEATURES,) or not np.isfinite(vector).all():
        raise ValueError(f"normalized input must be a finite {N_FEATURES}-float vector")
    label, confidence, rejected = _predict_vector(
        artifact, vector, confidence_threshold
    )
    return {"label": label, "confidence": confidence, "unknown": rejected}


def timed_predict_normalized(
    artifact: dict,
    normalized_vector,
    confidence_threshold: float | None = None,
) -> tuple[dict, float]:
    start = time.perf_counter_ns()
    result = predict_normalized(
        artifact, normalized_vector, confidence_threshold
    )
    elapsed_ms = (time.perf_counter_ns() - start) / 1_000_000.0
    return result, elapsed_ms