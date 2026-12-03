export type Point3 = { x: number; y: number; z: number; visibility?: number };
export type NormalizedHand = {
  features: number[];
  handedness?: string;
  source: Point3[];
};
export function normalizeLandmarks(
  points: Point3[],
  handedness?: string,
): NormalizedHand | null {
  if (points.length !== 21) return null;
  if (
    points.some(
      (p) =>
        !Number.isFinite(p.x) || !Number.isFinite(p.y) || !Number.isFinite(p.z),
    )
  )
    return null;
  const wrist = points[0];
  const scale = Math.hypot(
    points[9].x - wrist.x,
    points[9].y - wrist.y,
    points[9].z - wrist.z,
  );
  if (!Number.isFinite(scale) || scale <= 1e-6) return null;
  const features = points.flatMap((p) => [
    (p.x - wrist.x) / scale,
    (p.y - wrist.y) / scale,
    (p.z - wrist.z) / scale,
  ]);
  if (features.length !== 63 || features.some((v) => !Number.isFinite(v)))
    return null;
  return { features, handedness, source: points };
}

export const N_FEATURES = 129; // hand A (63) | hand B (63, zeros if absent) | wrist offset (3)

/**
 * Normalize one or two hands into the 129-value contract shared with the backend and ML code.
 * Hands are ordered left-to-right by wrist x, so MediaPipe's handedness label is not needed.
 * A hand that cannot be normalized (e.g. zero scale) is dropped; null if none remain.
 */
export function normalizeHands(
  hands: Point3[][],
  handedness?: string,
): NormalizedHand | null {
  const valid = hands
    .slice(0, 2)
    .filter((hand) => normalizeLandmarks(hand) !== null)
    .sort((a, b) => a[0].x - b[0].x || a[0].y - b[0].y);
  if (valid.length === 0) return null;
  const first = normalizeLandmarks(valid[0]);
  if (!first) return null;
  let second = new Array<number>(63).fill(0);
  let offset = [0, 0, 0];
  if (valid.length === 2) {
    const other = normalizeLandmarks(valid[1]);
    if (!other) return null;
    second = other.features;
    const scale = Math.hypot(
      valid[0][9].x - valid[0][0].x,
      valid[0][9].y - valid[0][0].y,
      valid[0][9].z - valid[0][0].z,
    );
    offset = [
      (valid[1][0].x - valid[0][0].x) / scale,
      (valid[1][0].y - valid[0][0].y) / scale,
      (valid[1][0].z - valid[0][0].z) / scale,
    ];
  }
  const features = [...first.features, ...second, ...offset];
  if (features.length !== N_FEATURES || features.some((v) => !Number.isFinite(v)))
    return null;
  return { features, handedness, source: valid[0] };
}