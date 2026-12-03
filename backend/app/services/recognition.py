import json
import math
import os
from collections import Counter, deque
from pathlib import Path
from typing import Any, Sequence

from app.core.config import get_settings


DEFAULT_CONFIDENCE_THRESHOLD = 0.60


class FeatureValidationError(ValueError):
    pass


N_HAND_FEATURES = 63
N_FEATURES = N_HAND_FEATURES * 2 + 3  # hand A | hand B (zeros if one hand) | wrist offset


def _normalize_hand(landmarks: Sequence[Sequence[float]]):
    if not isinstance(landmarks, (list, tuple)) or len(landmarks) != 21:
        raise FeatureValidationError("exactly 21 landmarks are required per hand")
    points: list[tuple[float, float, float]] = []
    for point in landmarks:
        if not isinstance(point, (list, tuple)) or len(point) != 3:
            raise FeatureValidationError("each landmark must be an x,y,z triple")
        try:
            xyz = (float(point[0]), float(point[1]), float(point[2]))
        except (TypeError, ValueError) as exc:
            raise FeatureValidationError("landmarks must be numeric") from exc
        if not all(math.isfinite(value) for value in xyz):
            raise FeatureValidationError("landmarks must be finite")
        points.append(xyz)

    wrist = points[0]
    scale = math.sqrt(sum((points[9][axis] - wrist[axis]) ** 2 for axis in range(3)))
    if not math.isfinite(scale) or scale <= 1e-6:
        raise FeatureValidationError("wrist to middle MCP scale is invalid")
    features = [
        float((point[axis] - wrist[axis]) / scale)
        for point in points
        for axis in range(3)
    ]
    return features, wrist, scale


def normalize_landmarks(landmarks: Sequence) -> list[float]:
    """Normalize one hand (21 points) or one/two hands ([hand, hand]) into 129 features.

    Same contract as ml/signai_ml/features.py: hands are ordered by wrist x.
    """
    if not isinstance(landmarks, (list, tuple)) or not landmarks:
        raise FeatureValidationError("landmarks are required")
    if len(landmarks) == 21:
        hands = [landmarks]
    elif len(landmarks) in (1, 2):
        hands = list(landmarks)
    else:
        raise FeatureValidationError("expected one hand of 21 landmarks or two hands")
    parsed = [_normalize_hand(hand) for hand in hands]
    parsed.sort(key=lambda item: (item[1][0], item[1][1]))
    first, wrist_a, scale_a = parsed[0]
    if len(parsed) == 2:
        second, wrist_b, _ = parsed[1]
        offset = [float((wrist_b[axis] - wrist_a[axis]) / scale_a) for axis in range(3)]
    else:
        second, offset = [0.0] * N_HAND_FEATURES, [0.0, 0.0, 0.0]
    features = first + second + offset
    if len(features) != N_FEATURES or not all(math.isfinite(value) for value in features):
        raise FeatureValidationError("normalized feature vector is invalid")
    return features


def validate_features(features: Sequence[float]) -> list[float]:
    if not isinstance(features, (list, tuple)) or len(features) != N_FEATURES:
        raise FeatureValidationError(f"exactly {N_FEATURES} features are required")
    result: list[float] = []
    for value in features:
        try:
            numeric = float(value)
        except (TypeError, ValueError) as exc:
            raise FeatureValidationError("features must be numeric") from exc
        if not math.isfinite(numeric):
            raise FeatureValidationError("features must be finite")
        result.append(numeric)
    return result


def _ordered_labels(mapping: object) -> list[str]:
    if not isinstance(mapping, dict):
        return []
    id_to_label = mapping.get("id_to_label")
    if isinstance(id_to_label, dict) and id_to_label:
        try:
            return [str(id_to_label[str(index)]) for index in range(len(id_to_label))]
        except KeyError:
            return []
    label_to_id = mapping.get("label_to_id")
    if isinstance(label_to_id, dict) and label_to_id:
        try:
            return [
                label
                for label, _ in sorted(
                    ((str(label), int(index)) for label, index in label_to_id.items()),
                    key=lambda item: item[1],
                )
            ]
        except (TypeError, ValueError):
            return []
    return []


class RecognitionClassifier:
    """CPU-only static classifier. Confidence is exposed only for calibrated artifacts."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self.model: Any | None = None
        self.labels: list[str] = []
        self.id_to_label: dict[str, str] = {}
        self.model_version: str | None = None
        self.confidence_calibrated = False
        self.artifact_threshold: float | None = None
        self.effective_threshold = (
            float(self.settings.confidence_threshold)
            if self.settings.confidence_threshold_is_explicit
            else DEFAULT_CONFIDENCE_THRESHOLD
        )
        self.load_error: str | None = None
        self._load()

    def _load(self) -> None:
        path_value = self.settings.recognition_model_path
        if not path_value:
            return
        path = Path(path_value)
        if not path.is_file():
            self.load_error = "Configured recognition artifact is missing"
            return

        try:
            import joblib

            artifact = joblib.load(path)
            if isinstance(artifact, dict):
                model = artifact.get("estimator")
                model_mapping = artifact.get("label_mapping", {})
                metadata = artifact.get("model_metadata", {})
                self.confidence_calibrated = metadata.get("confidence_calibrated") is True
                threshold = metadata.get("unknown_threshold")
                if threshold is None:
                    self.artifact_threshold = DEFAULT_CONFIDENCE_THRESHOLD
                else:
                    try:
                        parsed_threshold = float(threshold)
                    except (TypeError, ValueError) as exc:
                        raise ValueError("artifact unknown threshold is invalid") from exc
                    if not 0 <= parsed_threshold <= 1:
                        raise ValueError("artifact unknown threshold is invalid")
                    self.artifact_threshold = parsed_threshold
                if not self.settings.confidence_threshold_is_explicit:
                    self.effective_threshold = self.artifact_threshold
                self.id_to_label = {
                    str(key): str(value)
                    for key, value in (model_mapping.get("id_to_label", {}) or {}).items()
                }
                self.labels = _ordered_labels(model_mapping)
            else:
                model = artifact
                self.confidence_calibrated = False

            if model is None:
                raise ValueError("model artifact has no estimator")

            labels_path_value = self.settings.recognition_labels_path
            labels_path = (
                Path(labels_path_value)
                if labels_path_value
                else path.with_name("label_map.json")
            )
            if labels_path.is_file():
                with labels_path.open(encoding="utf-8") as handle:
                    external_mapping = json.load(handle)
                if isinstance(external_mapping, list):
                    self.labels = [str(label) for label in external_mapping]
                    self.id_to_label = {
                        str(index): label for index, label in enumerate(self.labels)
                    }
                elif isinstance(external_mapping, dict):
                    external_labels = _ordered_labels(external_mapping)
                    if external_labels:
                        self.labels = external_labels
                        self.id_to_label = {
                            str(index): label for index, label in enumerate(self.labels)
                        }

            if not self.labels and getattr(model, "classes_", None) is not None:
                classes = [str(label) for label in model.classes_]
                if all(not label.isdigit() for label in classes):
                    self.labels = classes

            if not self.labels:
                raise ValueError("artifact does not include a usable label map")
            if not self.id_to_label:
                self.id_to_label = {
                    str(index): label for index, label in enumerate(self.labels)
                }

            self.model = model
            self.model_version = str(
                artifact.get("model_metadata", {}).get("trained_at_utc")
                or path.name
            )
            if not self.confidence_calibrated:
                self.load_error = "Model probabilities are not calibrated; retrain before recognition"
        except Exception:
            self.model = None
            self.labels = []
            self.id_to_label = {}
            self.model_version = None
            self.confidence_calibrated = False
            self.load_error = "Configured recognition artifact or label map is invalid"

    @property
    def available(self) -> bool:
        return bool(
            self.model is not None
            and self.labels
            and self.confidence_calibrated
            and hasattr(self.model, "predict_proba")
        )

    def status(self) -> dict:
        if self.available:
            reason = None
        elif self.load_error:
            reason = self.load_error
        elif not self.settings.recognition_model_path:
            reason = "Recognition model is not configured"
        else:
            reason = "A calibrated model artifact and label map are required"
        return {
            "available": self.available,
            "model_loaded": self.model is not None,
            "model_version": self.model_version,
            "reason": reason,
            "vocabulary": self.labels if self.available else self.settings.vocabulary,
        }

    def predict(self, features: Sequence[float]) -> dict:
        model = self.model
        if not self.available or model is None:
            raise RuntimeError("Recognition model is unavailable")
        vector = validate_features(features)
        try:
            probabilities = model.predict_proba([vector])[0]
            class_index = int(max(range(len(probabilities)), key=lambda i: probabilities[i]))
            predicted_class = model.classes_[class_index]
            confidence = float(probabilities[class_index])
            if isinstance(predicted_class, (int, float)) or str(predicted_class).isdigit():
                label = self.id_to_label.get(str(int(predicted_class)))
            else:
                label = str(predicted_class)
            threshold = self.effective_threshold
            if label not in self.labels or confidence < threshold:
                return {"label": None, "confidence": confidence, "status": "unknown"}
            return {"label": label, "confidence": confidence, "status": "recognized"}
        except Exception as exc:
            raise RuntimeError("Recognition inference failed") from exc


class VoteSmoother:
    """Consecutive-window vote with transition-only stable emissions."""

    def __init__(self, window_size: int = 5, stable_count: int = 3) -> None:
        self.window = deque(maxlen=window_size)
        self.stable_count = stable_count
        self.last: str | None = None

    def reset(self) -> None:
        self.window.clear()
        self.last = None

    def update(
        self,
        label: str | None,
        confidence: float | None,
    ) -> dict | None:
        self.window.append((label, confidence))
        labels = [value for value, _ in self.window if value is not None]
        if len(labels) < self.stable_count:
            return None

        value, count = Counter(labels).most_common(1)[0]
        if count < self.stable_count or value == self.last:
            return None

        confidence_values = [
            score
            for current_label, score in self.window
            if current_label == value and score is not None
        ]
        self.last = value
        return {
            "label": value,
            "confidence": (
                sum(confidence_values) / len(confidence_values)
                if confidence_values
                else None
            ),
        }