#!/usr/bin/env python3
"""Convert a public labeled hand-sign IMAGE dataset into SignAI landmark JSONL.

Expected layout: one folder per sign; the folder name becomes the label.

    dataset_root/
      A/ img1.jpg img2.jpg ...
      B/ ...
      1/ ...

MediaPipe HandLandmarker runs on each image. Only the landmarks and metadata are
written (no pixels). One-hand and two-hand images are both supported (up to 2 hands).
Images with no detected hand are skipped and counted. Output feeds prepare_dataset.py.

If a label is a two-hand sign but MediaPipe finds only one hand in many of its images,
the table shows it ("one_hand" column): drop that label or fix the images.

Use only datasets whose license permits this use.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dataset_root", help="folder containing one sub-folder per label")
    ap.add_argument("--model-asset", required=True, help="path to hand_landmarker.task")
    ap.add_argument("--output", default="data/raw/public.jsonl")
    ap.add_argument("--dataset-id", required=True, help="e.g. kaggle-isl-v1")
    ap.add_argument("--signer-id", default="public-dataset")
    ap.add_argument("--labels", nargs="*", help="only these folders (default: all)")
    ap.add_argument("--max-per-label", type=int, default=300)
    ap.add_argument("--single-hand-only", action="store_true",
                    help="skip images where two hands are detected (old behaviour)")
    ap.add_argument("--mirror", action="store_true",
                    help="also write an x-mirrored copy of each sample (covers left/right hand and mirrored webcams)")
    ap.add_argument("--seed", type=int, default=1)
    args = ap.parse_args()

    try:
        import cv2
        import mediapipe as mp
        from mediapipe.tasks import python
        from mediapipe.tasks.python import vision
    except ImportError:
        ap.error("needs opencv + mediapipe: pip install -r requirements-optional.txt")

    root = Path(args.dataset_root)
    asset = Path(args.model_asset)
    if not root.is_dir():
        ap.error(f"dataset folder not found: {root}")
    if not asset.is_file():
        ap.error(f"model asset not found: {asset}")

    rng = random.Random(args.seed)
    by_label: dict[str, list[Path]] = {}
    for p in root.rglob("*"):
        if p.suffix.lower() in IMAGE_EXT and p.is_file():
            by_label.setdefault(p.parent.name.strip(), []).append(p)
    if args.labels:
        wanted = {l.strip() for l in args.labels}
        by_label = {k: v for k, v in by_label.items() if k in wanted}
    if not by_label:
        ap.error("no images found in label sub-folders")

    options = vision.HandLandmarkerOptions(
        base_options=python.BaseOptions(model_asset_path=str(asset)),
        running_mode=vision.RunningMode.IMAGE,
        num_hands=2,
        min_hand_detection_confidence=0.5,
    )
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc).isoformat()
    kept, skipped, nhands = Counter(), Counter(), Counter()

    with vision.HandLandmarker.create_from_options(options) as lm, out.open("w", encoding="utf-8") as fh:
        for label in sorted(by_label):
            files = sorted(by_label[label])
            rng.shuffle(files)
            for path in files:
                if kept[label] >= args.max_per_label:
                    break
                img = cv2.imread(str(path))
                if img is None:
                    skipped[(label, "unreadable")] += 1
                    continue
                rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
                res = lm.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb))
                n = len(res.hand_landmarks)
                if n == 0:
                    skipped[(label, "no_hand")] += 1
                    continue
                if n > 1 and args.single_hand_only:
                    skipped[(label, "two_hands")] += 1
                    continue
                hands = [[[float(p.x), float(p.y), float(p.z)] for p in h] for h in res.hand_landmarks[:2]]
                nhands[(label, len(hands))] += 1
                pack = lambda hs: hs[0] if len(hs) == 1 else hs  # 1 hand: 21 pts; 2 hands: [hand, hand]
                variants = [("original", pack(hands))]
                if args.mirror:
                    mirrored = [[[1.0 - x, y, z] for x, y, z in h] for h in hands]
                    variants.append(("mirrored", pack(mirrored)))
                for tag, landmarks in variants:
                    rec = {
                        "record_id": str(uuid.uuid4()),
                        "label": label,
                        "signer_id": args.signer_id,
                        "session_id": "public-images",
                        "dataset_id": args.dataset_id,
                        "variation": f"public image dataset, {tag}",
                        "consent_version": "public-dataset-license",
                        "consented_at_utc": now,
                        "captured_at_utc": now,
                        "landmarks": landmarks,
                    }
                    fh.write(json.dumps(rec, separators=(",", ":")) + "\n")
                kept[label] += 1

    print(f"\nWrote {sum(kept.values())} images' landmarks to {out}\n")
    print(f"{'label':<14}{'kept':>6}{'one_hand':>10}{'two_hands':>11}{'no_hand':>9}{'unreadable':>12}")
    for label in sorted(by_label):
        print(f"{label:<14}{kept[label]:>6}{nhands[(label,1)]:>10}{nhands[(label,2)]:>11}"
              f"{skipped[(label,'no_hand')]:>9}{skipped[(label,'unreadable')]:>12}")
    weak = [l for l in by_label if kept[l] < 30]
    if weak:
        print(f"\nWARNING: fewer than 30 usable samples for: {', '.join(sorted(weak))}. "
              "Drop these labels (hand not detected well) or add data.", file=sys.stderr)
    return 0 if kept else 2


if __name__ == "__main__":
    raise SystemExit(main())