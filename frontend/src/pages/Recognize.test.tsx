import { describe, expect, it } from "vitest";
import {
  canSendInferenceFrame,
  createSampleRecord,
  isCurrentRecognitionStart,
  manualLabelFeedback,
  releaseAudioResource,
  releaseHandLandmarker,
  recognitionAuthFrame,
  recognitionInferenceFrame,
  recognitionSocketUrl,
  retainStableCandidate,
  stableConfirmation,
} from "./Recognize";
import type { RecognitionPrediction } from "../lib/api";
import type { Point3 } from "../lib/features";

const base: RecognitionPrediction = {
  label: "hello",
  confidence: 0.91,
  status: "recognized",
  stable: true,
  stable_label: "hello",
  stable_confidence: 0.88,
};

describe("stable prediction confirmation", () => {
  it("returns only the backend stable label and its supplied confidence", () => {
    expect(stableConfirmation(base)).toEqual({
      label: "hello",
      confidence: 0.88,
    });
  });
  it("does not create a transcript label for unstable, unavailable, or empty results", () => {
    expect(stableConfirmation({ ...base, stable: false })).toBeNull();
    expect(
      stableConfirmation({
        ...base,
        status: "unavailable",
        stable_label: null,
      }),
    ).toBeNull();
    expect(stableConfirmation({ ...base, stable_label: "   " })).toBeNull();
  });
  it("keeps a duplicate-suppressed stable sign confirmable until it changes", () => {
    const repeated = retainStableCandidate(base, {
      ...base,
      stable: false,
      stable_label: null,
      stable_confidence: null,
    });
    expect(stableConfirmation(repeated)).toEqual({
      label: "hello",
      confidence: 0.88,
    });
    expect(
      retainStableCandidate(repeated, {
        ...base,
        label: "goodbye",
        stable: false,
        stable_label: null,
        stable_confidence: null,
      }).stable,
    ).toBe(false);
    expect(
      retainStableCandidate(repeated, {
        ...base,
        label: null,
        confidence: null,
        status: "unknown",
        stable: false,
        stable_label: null,
        stable_confidence: null,
      }).stable,
    ).toBe(false);
  });
});

describe("recognition websocket protocol", () => {
  it("uses the same-origin websocket endpoint without a query string", () => {
    expect(recognitionSocketUrl("https://signai.example/app")).toBe(
      "wss://signai.example/api/v1/recognition/ws",
    );
    expect(recognitionSocketUrl("http://localhost:5173")).toBe(
      "ws://localhost:5173/api/v1/recognition/ws",
    );
  });
  it("drops frames when the socket output buffer reaches the safety limit", () => {
    expect(canSendInferenceFrame(0)).toBe(true);
    expect(canSendInferenceFrame(65535)).toBe(true);
    expect(canSendInferenceFrame(65536)).toBe(false);
    expect(canSendInferenceFrame(1000000)).toBe(false);
  });
  it("encodes auth and inference frames in the backend contract shape", () => {
    expect(recognitionAuthFrame("csrf-secret")).toBe(
      '{"type":"auth","csrf":"csrf-secret"}',
    );
    expect(
      recognitionInferenceFrame(
        Array.from({ length: 63 }, (_, i) => i),
        "Left",
      ),
    ).toBe(
      JSON.stringify({
        features: Array.from({ length: 63 }, (_, i) => i),
        handedness: "Left",
      }),
    );
    expect(recognitionInferenceFrame([0], null)).toBe(
      '{"features":[0],"handedness":null}',
    );
  });
});

describe("resource lifecycle and input contracts", () => {
  it("releases an existing hand landmarker safely, including repeated cleanup", () => {
    let closeCount = 0;
    const detector = { close: () => closeCount++ };
    releaseHandLandmarker(detector);
    releaseHandLandmarker(detector);
    releaseHandLandmarker(null);
    expect(closeCount).toBe(2);
  });

  it("recognizes a stopped or unmounted startup as stale", () => {
    expect(isCurrentRecognitionStart(true, 4, 4)).toBe(true);
    expect(isCurrentRecognitionStart(false, 4, 4)).toBe(false);
    expect(isCurrentRecognitionStart(true, 4, 5)).toBe(false);
  });

  it("rejects missing and unsupported manual labels without a configured vocabulary", () => {
    expect(manualLabelFeedback("hello", [])).toMatch(/unavailable/i);
    expect(manualLabelFeedback("hello", ["goodbye"])).toMatch(/unsupported/i);
    expect(manualLabelFeedback(" hello ", ["hello"])).toBeNull();
  });

  it("cleans audio handlers, pauses playback, and revokes its object URL", () => {
    let paused = 0;
    const audio = {
      pause: () => paused++,
      onended: () => undefined,
      onerror: () => undefined,
    };
    const revoked: string[] = [];
    expect(releaseAudioResource(audio, "blob:sample", (url) => revoked.push(url))).toBe(
      "",
    );
    expect(paused).toBe(1);
    expect(audio.onended).toBeNull();
    expect(audio.onerror).toBeNull();
    expect(revoked).toEqual(["blob:sample"]);
  });

  it("exports consented records with 21 raw landmarks and required ML metadata", () => {
    const landmarks: Point3[] = Array.from({ length: 21 }, (_, index) => ({
      x: index / 21,
      y: (index + 1) / 21,
      z: -index / 21,
    }));
    const record = createSampleRecord({
      landmarks,
      label: " hello ",
      signer_id: " signer-01 ",
      session_id: " s01 ",
      dataset_id: " signai-v1 ",
      variation: "front, neutral lighting",
      consented_at_utc: "2026-01-01T00:00:00.000Z",
      captured_at_utc: "2026-01-01T00:00:01.000Z",
      record_id: "record-01",
    });
    expect(record.landmarks).toHaveLength(21);
    expect(record.landmarks).toEqual(landmarks);
    expect(record).toMatchObject({
      label: "hello",
      signer_id: "signer-01",
      session_id: "s01",
      dataset_id: "signai-v1",
      variation: "front, neutral lighting",
      consent_version: "landmark-only-v1",
      consented_at_utc: "2026-01-01T00:00:00.000Z",
      captured_at_utc: "2026-01-01T00:00:01.000Z",
      record_id: "record-01",
    });
  });
});
