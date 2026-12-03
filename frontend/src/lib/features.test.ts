import { describe, expect, it } from "vitest";
import { normalizeHands, normalizeLandmarks } from "./features";
const points = Array.from({ length: 21 }, (_, i) => ({
  x: i * 0.02,
  y: i * 0.01,
  z: i * 0.005,
}));
describe("normalizeLandmarks", () => {
  it("returns 63 wrist-relative, scale-normalized features and handedness", () => {
    const result = normalizeLandmarks(points, "Right");
    expect(result?.features).toHaveLength(63);
    expect(result?.features.slice(0, 3)).toEqual([0, 0, 0]);
    expect(result?.handedness).toBe("Right");
    expect(result?.features.every(Number.isFinite)).toBe(true);
  });
  it("rejects invalid point count, non-finite values, and zero scale", () => {
    expect(normalizeLandmarks(points.slice(0, 20))).toBeNull();
    expect(
      normalizeLandmarks(points.map((p) => ({ ...p, x: NaN }))),
    ).toBeNull();
    expect(
      normalizeLandmarks(points.map(() => ({ x: 1, y: 1, z: 1 }))),
    ).toBeNull();
  });
});

describe("normalizeHands", () => {
  const hand = (x0: number) =>
    Array.from({ length: 21 }, (_, i) => ({
      x: x0 + (i === 1 ? 1 : 0),
      y: i === 9 ? 2 : 0,
      z: 0,
    })).map((p, i) => (i === 0 ? { x: x0, y: 0, z: 0 } : p));
  it("returns 129 features for one hand with a zero second block", () => {
    const r = normalizeHands([points], "Right");
    expect(r?.features).toHaveLength(129);
    expect(r?.features.slice(63).every((v) => v === 0)).toBe(true);
    expect(r?.features.slice(0, 63)).toEqual(normalizeLandmarks(points)?.features);
  });
  it("orders two hands by wrist x and appends the wrist offset", () => {
    const a = normalizeHands([hand(0.2), hand(0.7)]);
    const b = normalizeHands([hand(0.7), hand(0.2)]);
    expect(a?.features).toHaveLength(129);
    expect(a?.features).toEqual(b?.features);
    expect(a?.features.slice(126)[0]).toBeCloseTo(0.25);
  });
  it("returns null when no hand is valid", () => {
    expect(normalizeHands([])).toBeNull();
    expect(normalizeHands([points.slice(0, 20)])).toBeNull();
  });
});