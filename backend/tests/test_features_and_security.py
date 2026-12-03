import math
import pytest
from app.core.security import hash_password, verify_password
from app.services.recognition import FeatureValidationError, VoteSmoother, normalize_landmarks

def test_argon2id_hash_verifies_without_plaintext_storage():
    hashed=hash_password('a-long-password')
    assert hashed.startswith('$argon2id$')
    assert verify_password(hashed,'a-long-password')
    assert not verify_password(hashed,'wrong-password')

def test_normalization_is_129_finite_values_relative_to_wrist_and_scale():
    points=[[0.0,0.0,0.0] for _ in range(21)]; points[9]=[2.0,0.0,0.0]; points[1]=[1.0,1.0,1.0]
    features=normalize_landmarks(points)
    assert len(features)==129 and all(math.isfinite(v) for v in features)
    assert features[0:3]==[0.0,0.0,0.0]
    assert features[27:30]==[1.0,0.0,0.0]

def test_invalid_landmarks_are_rejected():
    with pytest.raises(FeatureValidationError): normalize_landmarks([[0,0,0]]*20)
    with pytest.raises(FeatureValidationError): normalize_landmarks([[0,0,0]]*21)
    bad=[[0,0,0] for _ in range(21)]; bad[9]=[float('nan'),0,0]
    with pytest.raises(FeatureValidationError): normalize_landmarks(bad)

def test_vote_smoothing_requires_stable_observations_and_suppresses_duplicates():
    smooth=VoteSmoother(window_size=3,stable_count=2)
    assert smooth.update('HELLO',.9) is None
    assert smooth.update('HELLO',.8)['label']=='HELLO'
    assert smooth.update('HELLO',.9) is None


def test_two_hands_order_independent_with_wrist_offset():
    def hand(x0):
        pts=[[x0,0.0,0.0] for _ in range(21)]; pts[9]=[x0,2.0,0.0]; pts[1]=[x0+1.0,0.0,0.0]; return pts
    a=normalize_landmarks([hand(0.2),hand(0.7)]); b=normalize_landmarks([hand(0.7),hand(0.2)])
    assert len(a)==129 and a==b
    assert a[:63]==a[63:126]
    assert a[126:]==pytest.approx([0.25,0.0,0.0])

def test_single_hand_pads_second_block_with_zeros():
    pts=[[0.0,0.0,0.0] for _ in range(21)]; pts[9]=[0.0,2.0,0.0]
    f=normalize_landmarks(pts)
    assert len(f)==129 and not any(f[63:])