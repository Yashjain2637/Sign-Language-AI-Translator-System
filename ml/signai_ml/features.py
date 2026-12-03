"""Feature contract shared by collection, training, and backend inference.

The input is 21 landmarks (x/y/z) for one or two hands. For each hand the wrist
(index 0) is the origin and the wrist-to-middle-MCP distance (index 9) is the scale. Invalid or degenerate landmarks are rejected rather than repaired.
"""
from __future__ import annotations

from typing import Sequence
import numpy as np

N_LANDMARKS = 21
N_HAND_FEATURES = N_LANDMARKS * 3          # 63 per hand
MAX_HANDS = 2
N_OFFSET_FEATURES = 3                      # hand B wrist relative to hand A wrist
N_FEATURES = N_HAND_FEATURES * MAX_HANDS + N_OFFSET_FEATURES   # 129
WRIST_INDEX = 0
SCALE_INDEX = 9
MIN_SCALE = 1e-6


class LandmarkValidationError(ValueError):
    """Raised when a landmark vector violates the model feature contract."""


def _coerce(value):
    """Turn {"x","y","z"} dicts (collect.py format) into [x, y, z] recursively."""
    if isinstance(value, dict):
        return [value["x"], value["y"], value["z"]]
    if isinstance(value, (list, tuple)):
        return [_coerce(v) for v in value]
    return value


def _as_hands(landmarks) -> list[np.ndarray]:
    """Accept one hand (21x3) or one/two hands (kx21x3); return a list of 21x3 arrays."""
    try:
        arr = np.asarray(_coerce(landmarks), dtype=np.float64)
    except (TypeError, ValueError, KeyError) as exc:
        raise LandmarkValidationError("landmarks must be numeric 21x3 data per hand") from exc
    if arr.shape == (N_LANDMARKS, 3):
        arr = arr[None, ...]
    if arr.ndim != 3 or arr.shape[1:] != (N_LANDMARKS, 3) or not 1 <= arr.shape[0] <= MAX_HANDS:
        raise LandmarkValidationError(
            f"expected 1-{MAX_HANDS} hands of {N_LANDMARKS} landmarks with x,y,z; got shape {arr.shape}"
        )
    if not np.isfinite(arr).all():
        raise LandmarkValidationError("landmarks contain missing or non-finite values")
    return [h for h in arr]


def _normalize_hand(hand: np.ndarray) -> tuple[np.ndarray, float]:
    origin = hand[WRIST_INDEX]
    scale = float(np.linalg.norm(hand[SCALE_INDEX] - origin))
    if not np.isfinite(scale) or scale <= MIN_SCALE:
        raise LandmarkValidationError(
            "wrist-to-middle-MCP scale is missing, non-finite, or <= 1e-6"
        )
    return ((hand - origin) / scale).reshape(N_HAND_FEATURES), scale


def normalize_landmarks(landmarks) -> np.ndarray:
    """Return a finite normalized 129-float vector.

    Layout: [hand A (63) | hand B (63, zeros if one hand) | wristB-wristA / scaleA (3)].
    Hands are ordered left-to-right by wrist x in the image, so the order does not depend
    on MediaPipe's handedness label. Invalid or degenerate input is rejected, not repaired.
    """
    hands = _as_hands(landmarks)
    hands.sort(key=lambda h: (float(h[WRIST_INDEX][0]), float(h[WRIST_INDEX][1])))
    first, scale_first = _normalize_hand(hands[0])
    second = np.zeros(N_HAND_FEATURES)
    offset = np.zeros(N_OFFSET_FEATURES)
    if len(hands) == 2:
        second, _ = _normalize_hand(hands[1])
        offset = (hands[1][WRIST_INDEX] - hands[0][WRIST_INDEX]) / scale_first
    out = np.concatenate([first, second, offset])
    if not np.isfinite(out).all():
        raise LandmarkValidationError("normalized features are non-finite")
    return out.astype(np.float32, copy=False)


def normalize_flattened(raw_features: Sequence[float] | np.ndarray) -> np.ndarray:
    """Normalize flattened raw landmarks: 63 values (one hand) or 126 (two hands)."""
    try:
        arr = np.asarray(raw_features, dtype=np.float64)
    except (TypeError, ValueError) as exc:
        raise LandmarkValidationError("raw features must be numeric") from exc
    if arr.shape == (N_HAND_FEATURES,):
        return normalize_landmarks(arr.reshape(N_LANDMARKS, 3))
    if arr.shape == (N_HAND_FEATURES * 2,):
        return normalize_landmarks(arr.reshape(2, N_LANDMARKS, 3))
    raise LandmarkValidationError(
        f"expected {N_HAND_FEATURES} or {N_HAND_FEATURES * 2} raw values; got shape {arr.shape}"
    )


def validate_feature_matrix(features: np.ndarray) -> np.ndarray:
    """Validate an already processed ``n x 129`` matrix and return float32 data."""
    arr = np.asarray(features)
    if arr.ndim != 2 or arr.shape[1] != N_FEATURES:
        raise LandmarkValidationError(f"expected an n x {N_FEATURES} feature matrix; got {arr.shape}")
    if len(arr) == 0:
        raise LandmarkValidationError("feature matrix is empty")
    if not np.isfinite(arr).all():
        raise LandmarkValidationError("feature matrix contains non-finite values")
    return arr.astype(np.float32, copy=False)