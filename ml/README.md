# SignAI landmark ML workflow

This directory contains a **consent-based, landmark-only** dataset workflow. It does not contain a dataset, trained classifier, metric, or model asset. No dummy rows are included. The `data/raw/` and `data/processed/` directories are empty apart from `.gitkeep` files.

## Production feature contract

Browser production inference is **MediaPipe Tasks Vision -> backend scikit-learn**. The transport contains no camera frames: send one hand as 21 `(x, y, z)` landmarks. `signai_ml.features.normalize_landmarks()` applies the exact shared contract:

1. Require shape `21 x 3` and finite numeric values.
2. Subtract landmark index `0` (wrist) from every landmark.
3. Divide by the Euclidean 3-D distance from wrist index `0` to middle MCP index `9`.
4. Reject missing/non-finite values and scale `<= 1e-6`.
5. Flatten `(x, y, z)` in landmark index order to exactly **63 float32 values**.

The backend should use the same implementation/logic or an equivalent implementation and reject invalid requests before calling the estimator. `model.joblib` is intentionally not present; it is generated only by training on supplied data.

## Consent and collection rules

`collect.py` is a **local dataset-preparation utility**, not a competing production inference pipeline. It uses OpenCV only to read a local webcam/video and the maintained **MediaPipe Tasks Vision HandLandmarker API** (`mediapipe.tasks.python.vision`), not the legacy `mp.solutions` API. The operator must provide a local `hand_landmarker.task` model asset; the script never downloads or stores it.

Collection requires:

- an explicit `--label` chosen vocabulary label;
- `--signer-id`, `--session-id`, `--dataset-id`, and a human-readable `--variation` (angle, lighting, scale, orientation, etc.);
- an informed-consent prompt; the participant must type `CONSENT`;
- at least two samples (`--min-samples` defaults to 20), with the recommended run using several labeled samples per chosen label and several variation sessions;
- local-only output of landmarks and metadata. It never writes frames or raw video.

Raw JSONL records include the 21 landmarks, label, signer/session/dataset/variation fields, consent version/timestamp, and capture timestamp. They do not include images or video. The raw JSONL is deliberately separate from the processed `.npz`: processing normalizes landmarks and adds integer labels for training.

Example (after obtaining a model asset separately):

```bash
cd /home/ubuntu/signai/ml
python collect.py --label hello --signer-id signer-01 --session-id s01 \
  --dataset-id signai-v1 --variation "front, neutral lighting" \
  --model-asset /secure/local/path/hand_landmarker.task \
  --output data/raw/signer-01_s01.jsonl --min-samples 40
```

A video path may be supplied with `--source /local/input.mp4` for local preparation. The input is read, not copied. Do not collect anyone who has not consented.

## Optional environment

The base sandbox does not need OpenCV, MediaPipe, scikit-learn, or pytest for feature-library use. For collection/training/evaluation, install the scoped optional pins:

```bash
cd /home/ubuntu/signai/ml
python -m pip install -r requirements-optional.txt
```

The requirements pin the maintained MediaPipe Tasks-compatible package family (`mediapipe>=0.10.14,<0.11`) and do not bundle a model asset.

## Prepare data

After one or more real, consented raw JSONL files exist:

```bash
python prepare_dataset.py data/raw/signer-01_s01.jsonl \
  --output data/processed/dataset.npz --label-map label_map.json
```

This command fails if the input is empty, malformed, has missing metadata, or has invalid landmarks. It creates a real label map from observed labels (sorted deterministically), then writes normalized `X` (`n x 63`), integer `y`, and signer/session/dataset/variation/record metadata to the processed NPZ. `label_map.json` starts empty and is populated only by this command; do not hand-add labels without samples.

## Train

```bash
python train.py --data data/processed/dataset.npz --label-map label_map.json \
  --output model.joblib --seed 20241001 --trees 300 --unknown-threshold 0.60
```

Training fails with an instructive message and writes no model when data is absent, empty, has fewer than two labels, or has fewer than two samples for any label. The baseline is a deterministic-seed `RandomForestClassifier` with balanced subsampling. It uses a signer/session group holdout when feasible; if the data has only one usable group, it explicitly records a stratified random fallback. Group-aware split is preferable and should be enforced by the data collection plan (multiple signers and sessions).

The artifact is a `joblib` dictionary containing:

- `estimator`: fitted scikit-learn estimator;
- `classes`: estimator class IDs;
- `label_mapping`: `label_to_id` and `id_to_label`;
- `model_metadata`: feature count/normalization, seed, split method, test indices, data counts, threshold, and model parameters.

The artifact's `model_metadata.unknown_threshold` is the authoritative default for
prediction and evaluation (the stable default is **0.60**). Backend
`CONFIDENCE_THRESHOLD` is an explicit runtime override when supplied; the
recognition config endpoint displays that effective value and inference uses the
same value. Invalid threshold values are rejected rather than ignored.

This shape is designed for the backend loader. The backend transport should normalize its received 63-float-compatible landmark input according to the shared contract and use `predict_normalized()`/equivalent with the artifact.

## Evaluate actual data only

```bash
python evaluate.py --data data/processed/dataset.npz --model model.joblib
```

By default, evaluation uses the held-out `test_indices` recorded by `train.py`; `--test-index path.npy` can override this. It prints actual accuracy, per-class precision/recall/F1/support, macro F1, confusion matrix, and prediction latency (mean/p50/p95/max milliseconds). It also prints confidence-threshold unknown rejection count/rate. That rejection statistic is **not** open-set unknown accuracy: a labeled unknown set is required for an open-set metric, and none is fabricated here. No metrics are printed when the data/model/evaluation set is missing or empty.

## Tests and checks

Run from this directory after installing optional dependencies (pytest is only needed for tests):

```bash
python -m pytest -q
python -m compileall -q signai_ml collect.py prepare_dataset.py train.py evaluate.py
```

The tests cover 63 dimensions, expected normalization, finite/zero-scale rejection, matrix validation, deterministic label mapping, and confidence-based unknown rejection. Since this repository contains no dataset, tests do not claim model quality.

## File map

- `signai_ml/features.py`: reusable normalization and validation contract.
- `signai_ml/labels.py`: stable label map utilities.
- `signai_ml/dataset.py`: raw JSONL -> processed NPZ conversion.
- `signai_ml/model.py`: artifact structure and inference/unknown rejection helpers.
- `collect.py`: consent-gated local OpenCV + MediaPipe Tasks collection.
- `prepare_dataset.py`: processing CLI.
- `train.py`: RandomForest training CLI.
- `evaluate.py`: actual-data evaluation CLI.
- `requirements-optional.txt`: scoped optional pins.
- `label_map.json`: empty no-fabrication template, populated during preparation.
- `tests/test_ml_contract.py`: contract tests.
