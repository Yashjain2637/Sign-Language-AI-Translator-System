#!/usr/bin/env python3
"""Evaluate an existing artifact on actual processed landmark data; never invent metrics."""
from __future__ import annotations
import argparse
import json
import time
import numpy as np
from signai_ml.dataset import load_processed
from signai_ml.model import predict_normalized, resolve_unknown_threshold


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", default="data/processed/dataset.npz")
    parser.add_argument("--model", default="model.joblib")
    parser.add_argument("--test-index", help="optional .npy integer indices; otherwise uses artifact-held-out indices, or all records for legacy artifacts")
    args = parser.parse_args()
    try:
        import joblib
        from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score, precision_recall_fscore_support
        data = load_processed(args.data)
        artifact = joblib.load(args.model)
        if not isinstance(artifact, dict) or "estimator" not in artifact or "label_mapping" not in artifact:
            raise ValueError("model artifact must be a dict containing estimator, classes/label mapping, and model metadata")
        threshold = resolve_unknown_threshold(artifact)
        recorded_indices = artifact.get("model_metadata", {}).get("test_indices")
        indices = np.load(args.test_index) if args.test_index else (np.asarray(recorded_indices, dtype=int) if recorded_indices is not None else np.arange(len(data["X"])))
        indices = np.asarray(indices, dtype=int)
        if indices.size == 0:
            raise ValueError("evaluation set is empty; no metrics were produced")
        y_true = data["y"].astype(int)[indices]
        predictions, confidences, rejected, latencies = [], [], [], []
        for vector in data["X"][indices]:
            start = time.perf_counter_ns()
            result = predict_normalized(artifact, vector)
            latencies.append((time.perf_counter_ns() - start) / 1_000_000.0)
            label_to_id = artifact["label_mapping"]["label_to_id"]
            predictions.append(-1 if result["unknown"] else int(label_to_id[result["label"]]))
            confidences.append(result["confidence"])
            rejected.append(result["unknown"])
        labels = sorted(set(y_true.tolist()) | set(predictions))
        names = [artifact["label_mapping"]["id_to_label"].get(str(x), "unknown") for x in labels]
        precision, recall, f1, support = precision_recall_fscore_support(y_true, predictions, labels=labels, zero_division=0)
        report = classification_report(y_true, predictions, labels=labels, target_names=names, output_dict=True, zero_division=0)
        result = {"sample_count": int(len(y_true)), "accuracy": float(accuracy_score(y_true, predictions)), "macro_f1": float(f1_score(y_true, predictions, labels=labels, average="macro", zero_division=0)), "per_class": {name: {"precision": float(p), "recall": float(r), "f1": float(f), "support": int(s)} for name, p, r, f, s in zip(names, precision, recall, f1, support)}, "confusion_matrix_labels": names, "confusion_matrix": confusion_matrix(y_true, predictions, labels=labels).tolist(), "latency_ms": {"mean": float(np.mean(latencies)), "p50": float(np.percentile(latencies, 50)), "p95": float(np.percentile(latencies, 95)), "max": float(np.max(latencies))}, "unknown_rejection": {"threshold": threshold, "rejected_count": int(sum(rejected)), "rejected_rate": float(np.mean(rejected)), "note": "This is confidence-threshold rejection on supplied known records; open-set unknown accuracy requires a labeled unknown set and is not claimed here."}}
    except ImportError:
        parser.error("evaluation requires optional dependencies; install with pip install -r requirements-optional.txt")
    except (OSError, ValueError, KeyError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
