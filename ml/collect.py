#!/usr/bin/env python3
"""Consent-gated local landmark collection; raw video is never written.

Uses the maintained MediaPipe Tasks Vision HandLandmarker API, not the legacy
``mp.solutions`` API. The model asset must be supplied locally by the operator.
"""
from __future__ import annotations
import argparse
import json
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path


def _consent(label: str) -> None:
    print("Informed consent: only 21 hand landmarks and collection metadata will be saved locally.")
    print("No camera frames or raw video will be saved. You chose the vocabulary label:", label)
    answer = input("Type CONSENT to continue, or anything else to abort: ").strip()
    if answer != "CONSENT":
        raise SystemExit("Collection aborted: explicit informed consent was not provided.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--label", required=True, help="explicit vocabulary label selected by the participant")
    parser.add_argument("--signer-id", required=True)
    parser.add_argument("--session-id", required=True)
    parser.add_argument("--dataset-id", required=True)
    parser.add_argument("--variation", required=True, help="description such as angle/scale/lighting/hand orientation")
    parser.add_argument("--model-asset", required=True, help="local hand_landmarker.task model asset; not downloaded or stored by this tool")
    parser.add_argument("--output", default="data/raw/session.jsonl")
    parser.add_argument("--source", default="camera", help="camera index (default: camera) or a local video path; input is never copied")
    parser.add_argument("--min-samples", type=int, default=20)
    parser.add_argument("--sample-every-ms", type=int, default=150)
    args = parser.parse_args()
    if not args.label.strip() or not args.variation.strip() or args.min_samples < 2:
        parser.error("label and variation are required; --min-samples must be at least 2")
    _consent(args.label.strip())
    try:
        import cv2
        import mediapipe as mp
        from mediapipe.tasks import python
        from mediapipe.tasks.python import vision
    except ImportError:
        parser.error("collection requires optional dependencies; install with pip install -r requirements-optional.txt")
    asset = Path(args.model_asset)
    if not asset.is_file():
        parser.error(f"MediaPipe model asset not found: {asset}; obtain it separately and pass a local path")
    source = 0 if args.source == "camera" else (int(args.source) if args.source.isdigit() else args.source)
    capture = cv2.VideoCapture(source)
    if not capture.isOpened():
        parser.error(f"could not open local source {args.source}")
    options = vision.HandLandmarkerOptions(base_options=python.BaseOptions(model_asset_path=str(asset)), running_mode=vision.RunningMode.VIDEO, num_hands=2)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    count, last_sample_ms = 0, -args.sample_every_ms
    consented_at = datetime.now(timezone.utc).isoformat()
    try:
        with vision.HandLandmarker.create_from_options(options) as landmarker, output.open("a", encoding="utf-8") as handle:
            while count < args.min_samples:
                ok, frame = capture.read()
                if not ok:
                    break
                timestamp_ms = int(time.monotonic() * 1000)
                if timestamp_ms - last_sample_ms < args.sample_every_ms:
                    continue
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
                result = landmarker.detect_for_video(mp_image, timestamp_ms)
                if not result.hand_landmarks:
                    cv2.imshow("SignAI collection (press q to stop)", frame)
                    if cv2.waitKey(1) & 0xFF == ord("q"):
                        break
                    continue
                hands = [[{"x": float(point.x), "y": float(point.y), "z": float(point.z)} for point in hand] for hand in result.hand_landmarks[:2]]
                if any(len(hand) != 21 for hand in hands):
                    continue
                landmarks = hands[0] if len(hands) == 1 else hands  # one hand: 21 points; two hands: [hand, hand]
                record = {"record_id": str(uuid.uuid4()), "label": args.label.strip(), "signer_id": args.signer_id.strip(), "session_id": args.session_id.strip(), "dataset_id": args.dataset_id.strip(), "variation": args.variation.strip(), "consent_version": "landmark-only-v1", "consented_at_utc": consented_at, "captured_at_utc": datetime.now(timezone.utc).isoformat(), "landmarks": landmarks}
                handle.write(json.dumps(record, separators=(",", ":")) + "\n")
                handle.flush()
                count += 1
                last_sample_ms = timestamp_ms
                cv2.imshow(f"SignAI collection {count}/{args.min_samples} (q to stop)", frame)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
    finally:
        capture.release()
        cv2.destroyAllWindows()
    if count < args.min_samples:
        print(f"Only {count} samples collected; require at least {args.min_samples}. No training was run.", file=sys.stderr)
        return 2
    print(json.dumps({"output": str(output), "samples": count, "raw_video_saved": False}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())