import numpy as np
import pytest

from signai_ml.features import LandmarkValidationError, normalize_landmarks, validate_feature_matrix
from signai_ml.labels import build_label_map, inverse_label_map
from signai_ml.model import (
    DEFAULT_UNKNOWN_THRESHOLD,
    make_artifact,
    predict_normalized,
    resolve_unknown_threshold,
)


def sample_landmarks():
    points = np.zeros((21, 3), dtype=float)
    points[9] = [0.0, 2.0, 0.0]
    points[1] = [1.0, 0.0, 0.0]
    return points


def test_normalization_has_129_dimensions_and_expected_scale():
    vector = normalize_landmarks(sample_landmarks())
    assert vector.shape == (129,)
    assert vector.dtype == np.float32
    assert np.isfinite(vector).all()
    assert vector[27 + 1] == pytest.approx(1.0)  # index 9, y / scale


def test_nonfinite_and_zero_scale_are_rejected():
    bad = sample_landmarks()
    bad[3, 0] = np.nan
    with pytest.raises(LandmarkValidationError):
        normalize_landmarks(bad)
    zero = sample_landmarks()
    zero[9] = 0
    with pytest.raises(LandmarkValidationError):
        normalize_landmarks(zero)


def test_matrix_dimension_and_finite_checks():
    with pytest.raises(LandmarkValidationError):
        validate_feature_matrix(np.zeros((2, 62)))
    with pytest.raises(LandmarkValidationError):
        validate_feature_matrix(np.full((2, 129), np.inf))


def test_label_map_is_stable_and_reversible():
    mapping = build_label_map(["z", "a", "z"])
    assert mapping == {"a": 0, "z": 1}
    assert inverse_label_map(mapping) == {0: "a", 1: "z"}


class FakeEstimator:
    classes_ = np.array([0, 1])

    def predict_proba(self, matrix):
        return np.array([[0.55, 0.45]])


def test_low_confidence_is_rejected_as_unknown():
    artifact = {
        "estimator": FakeEstimator(),
        "label_mapping": {"label_to_id": {"a": 0, "b": 1}, "id_to_label": {"0": "a", "1": "b"}},
        "model_metadata": {"unknown_threshold": 0.60},
    }
    result = predict_normalized(artifact, np.zeros(129, dtype=np.float32))
    assert result["unknown"] is True
    assert result["label"] == "unknown"


def test_artifact_default_threshold_is_used_when_metadata_is_missing():
    artifact = {
        "estimator": FakeEstimator(),
        "label_mapping": {"label_to_id": {"a": 0, "b": 1}, "id_to_label": {"0": "a", "1": "b"}},
    }
    assert resolve_unknown_threshold(artifact) == DEFAULT_UNKNOWN_THRESHOLD
    assert predict_normalized(artifact, np.zeros(129, dtype=np.float32))["unknown"] is True


def test_explicit_artifact_and_runtime_thresholds_are_not_ignored():
    artifact = make_artifact(
        FakeEstimator(),
        {"a": 0, "b": 1},
        {"unknown_threshold": 0.91},
        unknown_threshold=0.40,
    )
    assert artifact["model_metadata"]["unknown_threshold"] == pytest.approx(0.40)
    assert resolve_unknown_threshold(artifact) == pytest.approx(0.40)
    assert predict_normalized(artifact, np.zeros(129, dtype=np.float32))["unknown"] is False
    assert resolve_unknown_threshold(artifact, override=0.60) == pytest.approx(0.60)
    assert predict_normalized(
        artifact, np.zeros(129, dtype=np.float32), confidence_threshold=0.60
    )["unknown"] is True


def test_two_hands_are_ordered_by_wrist_x_and_include_offset():
    from signai_ml.features import normalize_landmarks
    def hand(x0):
        pts = np.zeros((21, 3)); pts[:, 0] = x0; pts[9] = [x0, 2.0, 0.0]; pts[1] = [x0 + 1.0, 0.0, 0.0]
        return pts
    left, right = hand(0.2), hand(0.7)
    a = normalize_landmarks(np.stack([left, right]))
    b = normalize_landmarks(np.stack([right, left]))   # order of input must not matter
    assert a.shape == (129,) and np.allclose(a, b)
    assert np.allclose(a[:63], a[63:126])                # identical shapes -> identical blocks
    assert np.allclose(a[126:], [0.25, 0.0, 0.0])        # (0.7-0.2)/scale(2.0)

def test_single_hand_zero_pads_second_hand():
    from signai_ml.features import normalize_landmarks
    pts = np.zeros((21, 3)); pts[9] = [0, 2.0, 0]
    v = normalize_landmarks(pts)
    assert v.shape == (129,) and not v[63:].any()