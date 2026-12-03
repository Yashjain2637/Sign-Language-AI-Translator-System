import { useCallback, useEffect, useRef, useState } from "react";
import {
  Camera,
  CameraOff,
  Check,
  CircleStop,
  Download,
  Eraser,
  Mic,
  Pause,
  Play,
  Plus,
  RotateCcw,
  Save,
  Square,
  Volume2,
} from "lucide-react";
import {
  ApiError,
  api,
  apiBase,
  apiBlob,
  csrfToken,
  type RecognitionConfig,
  type RecognitionPrediction,
  type RefineResponse,
  type UserSettings,
} from "../lib/api";
import { normalizeHands, type Point3 } from "../lib/features";
import { Button, Notice, PageTitle, StatusBadge } from "../components/ui";

type Detection = { points: Point3[]; handedness: string | null };
type SampleRecord = {
  landmarks: Point3[];
  label: string;
  signer_id: string;
  session_id: string;
  dataset_id: string;
  variation: string;
  consent_version: string;
  consented_at_utc: string;
  captured_at_utc: string;
  record_id: string;
};
type DetectorResource = { close?: () => void } | null | undefined;
type AudioResource = {
  pause: () => void;
  onended: ((event: Event) => void) | null;
  onerror: ((event: Event) => void) | null;
};

export function releaseHandLandmarker(detector: DetectorResource): void {
  try {
    detector?.close?.();
  } catch {
    // A detector may already have been released by a late cancellation.
  }
}

export function isCurrentRecognitionStart(
  mounted: boolean,
  operation: number,
  currentOperation: number,
): boolean {
  return mounted && operation === currentOperation;
}

export function manualLabelFeedback(
  value: string,
  vocabulary: readonly string[] | null | undefined,
): string | null {
  const label = value.trim();
  if (!vocabulary?.length)
    return "Manual labels are unavailable because no recognition vocabulary is configured.";
  if (!label) return "Enter a configured vocabulary label.";
  if (!vocabulary.some((configured) => configured.trim() === label))
    return `Unsupported label. Choose one of: ${vocabulary.join(", ")}.`;
  return null;
}

export function releaseAudioResource(
  audio: AudioResource | null | undefined,
  url: string,
  revoke: (url: string) => void,
): string {
  if (audio) {
    audio.onended = null;
    audio.onerror = null;
    audio.pause();
  }
  if (url) revoke(url);
  return "";
}

type SampleRecordInput = Omit<
  SampleRecord,
  "consent_version" | "consented_at_utc" | "captured_at_utc" | "record_id"
> & {
  consented_at_utc: string;
  captured_at_utc: string;
  record_id: string;
};

export function createSampleRecord(input: SampleRecordInput): SampleRecord {
  return {
    landmarks: input.landmarks.map((point) => ({ ...point })),
    label: input.label.trim(),
    signer_id: input.signer_id.trim(),
    session_id: input.session_id.trim(),
    dataset_id: input.dataset_id.trim(),
    variation: input.variation.trim(),
    consent_version: "landmark-only-v1",
    consented_at_utc: input.consented_at_utc,
    captured_at_utc: input.captured_at_utc,
    record_id: input.record_id,
  };
}
const connections = [
  [0, 1],
  [1, 2],
  [2, 3],
  [3, 4],
  [0, 5],
  [5, 6],
  [6, 7],
  [7, 8],
  [5, 9],
  [9, 10],
  [10, 11],
  [11, 12],
  [9, 13],
  [13, 14],
  [14, 15],
  [15, 16],
  [13, 17],
  [17, 18],
  [18, 19],
  [19, 20],
  [0, 17],
];
export function stableConfirmation(
  prediction: RecognitionPrediction | null,
): { label: string; confidence: number | null } | null {
  const label = prediction?.stable_label?.trim();
  return prediction?.stable && label
    ? { label, confidence: prediction.stable_confidence }
    : null;
}
export function retainStableCandidate(
  previous: RecognitionPrediction | null,
  incoming: RecognitionPrediction,
): RecognitionPrediction {
  if (
    previous?.stable &&
    !incoming.stable &&
    incoming.status === "recognized" &&
    incoming.label === previous.stable_label
  ) {
    return {
      ...incoming,
      stable: true,
      stable_label: previous.stable_label,
      stable_confidence: previous.stable_confidence,
    };
  }
  return incoming;
}
export function recognitionSocketUrl(origin = window.location.origin): string {
  const apiUrl = new URL(apiBase, origin);
  const url = new URL(
    `${apiUrl.pathname.replace(/\/$/, "")}/recognition/ws`,
    apiUrl.origin,
  );
  url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
  return url.toString();
}
export const MAX_SOCKET_BUFFERED_AMOUNT = 65536;
export function canSendInferenceFrame(bufferedAmount: number): boolean {
  return bufferedAmount < MAX_SOCKET_BUFFERED_AMOUNT;
}
export function recognitionAuthFrame(token: string): string {
  return JSON.stringify({ type: "auth", csrf: token });
}
export function recognitionInferenceFrame(
  features: number[],
  handedness: string | null,
): string {
  return JSON.stringify({ features, handedness });
}

export function Recognize() {
  const videoRef = useRef<HTMLVideoElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const landmarkerRef = useRef<any>(null);
  const rafRef = useRef<number | undefined>(undefined);
  const lastInferenceRef = useRef(0);
  const recognitionPausedRef = useRef(false);
  const wsRef = useRef<WebSocket | null>(null);
  const wsReadyRef = useRef(false);
  const hasHandRef = useRef(false);
  const noHandPendingRef = useRef(false);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const audioUrlRef = useRef("");
  const startedAtRef = useRef<string | null>(null);
  const mountedRef = useRef(true);
  const startOperationRef = useRef(0);
  const startInFlightRef = useRef(false);
  const cameraActiveRef = useRef(false);
  const [cameraOn, setCameraOn] = useState(false);
  const [starting, setStarting] = useState(false);
  const [cameraError, setCameraError] = useState("");
  const [config, setConfig] = useState<RecognitionConfig | null>(null);
  const [modelDetail, setModelDetail] = useState("Checking configured model…");
  const [detected, setDetected] = useState<Detection | null>(null);
  const [prediction, setPrediction] = useState<RecognitionPrediction | null>(
    null,
  );
  const [labels, setLabels] = useState<string[]>([]);
  const [confidences, setConfidences] = useState<(number | null)[]>([]);
  const [corrections, setCorrections] = useState<string[]>([]);
  const [draftLabel, setDraftLabel] = useState("");
  const [sentence, setSentence] = useState("");
  const [refining, setRefining] = useState(false);
  const [refineInfo, setRefineInfo] = useState<RefineResponse | null>(null);
  const [speaking, setSpeaking] = useState(false);
  const [speechPaused, setSpeechPaused] = useState(false);
  const [speechEnabled, setSpeechEnabled] = useState(false);
  const [preferredVoice, setPreferredVoice] = useState("");
  const [speechLanguage, setSpeechLanguage] = useState("");
  const [recognitionPaused, setRecognitionPaused] = useState(false);
  const [sessionHistoryEnabled, setSessionHistoryEnabled] = useState(true);
  const [speechError, setSpeechError] = useState("");
  const [saved, setSaved] = useState("");
  const [error, setError] = useState("");
  const [consent, setConsent] = useState(false);
  const [consentTimestamp, setConsentTimestamp] = useState("");
  const [sampleLabel, setSampleLabel] = useState("");
  const [signerId, setSignerId] = useState("");
  const [sampleSessionId, setSampleSessionId] = useState("");
  const [datasetId, setDatasetId] = useState("");
  const [variation, setVariation] = useState("");
  const [samples, setSamples] = useState<SampleRecord[]>([]);
  const [wsState, setWsState] = useState<"idle" | "connected" | "unavailable">(
    "idle",
  );

  useEffect(() => {
    api<RecognitionConfig>("/recognition/config")
      .then((d) => {
        setConfig(d);
        setModelDetail(
          d.model_available
            ? "Configured model reported by backend."
            : d.detail ||
                "No configured classifier is available. Landmark capture remains available.",
        );
      })
      .catch(() =>
        setModelDetail(
          "Recognition configuration is unavailable; no predictions will be shown.",
        ),
      );
    api<UserSettings>("/settings")
      .then((d) => {
        setSpeechEnabled(Boolean(d.speech_enabled));
        setPreferredVoice(d.preferred_voice || "");
        setSpeechLanguage(d.speech_language || "");
        setSessionHistoryEnabled(
          typeof d.session_history_enabled === "boolean"
            ? d.session_history_enabled
            : true,
        );
      })
      .catch(() => {
        /* speech remains disabled until configured */
      });
  }, []);
  const draw = useCallback((hands: Point3[][]) => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    hands.forEach((points) => {
      ctx.strokeStyle = "#fff";
      ctx.lineWidth = 2;
      connections.forEach(([a, b]) => {
        ctx.beginPath();
        ctx.moveTo(points[a].x * canvas.width, points[a].y * canvas.height);
        ctx.lineTo(points[b].x * canvas.width, points[b].y * canvas.height);
        ctx.stroke();
      });
      ctx.fillStyle = "#fff";
      points.forEach((p) => {
        ctx.beginPath();
        ctx.arc(p.x * canvas.width, p.y * canvas.height, 3, 0, Math.PI * 2);
        ctx.fill();
      });
    });
  }, []);
  const process = useCallback(
    (now = performance.now()) => {
      if (!cameraActiveRef.current) {
        rafRef.current = undefined;
        return;
      }
      const video = videoRef.current;
      const canvas = canvasRef.current;
      if (!video || !canvas || !landmarkerRef.current || video.readyState < 2) {
        rafRef.current = requestAnimationFrame(process);
        return;
      }
      if (recognitionPausedRef.current) {
        rafRef.current = requestAnimationFrame(process);
        return;
      }
      if (now - lastInferenceRef.current < 100) {
        rafRef.current = requestAnimationFrame(process);
        return;
      }
      lastInferenceRef.current = now;
      canvas.width = video.videoWidth || 640;
      canvas.height = video.videoHeight || 480;
      try {
        const result = landmarkerRef.current.detectForVideo(video, now);
        const hands = ((result?.landmarks ?? []) as Point3[][])
          .filter((h) => h?.length === 21)
          .slice(0, 2);
        const points = hands[0] ?? null;
        const hand =
          (result?.handednesses?.[0]?.[0]?.categoryName as
            | string
            | undefined) || null;
        draw(hands);
        setDetected(points ? { points, handedness: hand } : null);
        if (points) {
          hasHandRef.current = true;
          if (
            wsReadyRef.current &&
            wsRef.current?.readyState === WebSocket.OPEN
          ) {
            const normalized = normalizeHands(hands, hand || undefined);
            if (
              normalized &&
              canSendInferenceFrame(wsRef.current.bufferedAmount)
            )
              wsRef.current.send(
                recognitionInferenceFrame(
                  normalized.features,
                  normalized.handedness || null,
                ),
              );
          }
        } else if (hasHandRef.current) {
          hasHandRef.current = false;
          setPrediction(null);
          if (
            wsReadyRef.current &&
            wsRef.current?.readyState === WebSocket.OPEN
          ) {
            wsRef.current.send(JSON.stringify({ type: "no_hand" }));
            noHandPendingRef.current = false;
          } else noHandPendingRef.current = true;
        }
      } catch {
        /* Keep camera alive; discard only the failed inference. */
      }
      rafRef.current = requestAnimationFrame(process);
    },
    [draw],
  );
  const stop = useCallback(() => {
    startOperationRef.current += 1;
    startInFlightRef.current = false;
    cameraActiveRef.current = false;
    setStarting(false);
    if (rafRef.current !== undefined) cancelAnimationFrame(rafRef.current);
    rafRef.current = undefined;
    const stream = streamRef.current;
    streamRef.current = null;
    stream?.getTracks().forEach((t) => t.stop());
    if (videoRef.current) videoRef.current.srcObject = null;
    releaseHandLandmarker(landmarkerRef.current);
    landmarkerRef.current = null;
    wsReadyRef.current = false;
    hasHandRef.current = false;
    noHandPendingRef.current = false;
    recognitionPausedRef.current = false;
    wsRef.current?.close();
    wsRef.current = null;
    setWsState("idle");
    setCameraOn(false);
    setRecognitionPaused(false);
    setDetected(null);
    setPrediction(null);
    draw([]);
  }, [draw]);
  const pauseRecognition = () => {
    recognitionPausedRef.current = true;
    hasHandRef.current = false;
    setRecognitionPaused(true);
    setDetected(null);
    setPrediction(null);
    if (wsReadyRef.current && wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: "no_hand" }));
      noHandPendingRef.current = false;
    } else noHandPendingRef.current = true;
  };
  const resumeRecognition = () => {
    recognitionPausedRef.current = false;
    setRecognitionPaused(false);
  };
  const toggleRecognition = () => {
    if (recognitionPausedRef.current) resumeRecognition();
    else pauseRecognition();
  };
  const connectSocket = async (operation: number) => {
    let token: string | undefined;
    try {
      token = await csrfToken();
    } catch {
      if (
        isCurrentRecognitionStart(
          mountedRef.current,
          operation,
          startOperationRef.current,
        )
      )
        setWsState("unavailable");
      return;
    }
    if (
      !isCurrentRecognitionStart(
        mountedRef.current,
        operation,
        startOperationRef.current,
      )
    )
      return;
    if (!token) {
      setWsState("unavailable");
      setError(
        "Recognition could not start because a CSRF token was unavailable.",
      );
      return;
    }
    try {
      const ws = new WebSocket(recognitionSocketUrl());
      if (
        !isCurrentRecognitionStart(
          mountedRef.current,
          operation,
          startOperationRef.current,
        )
      ) {
        ws.close();
        return;
      }
      wsRef.current = ws;
      ws.onopen = () => {
        if (wsRef.current !== ws) return;
        try {
          ws.send(recognitionAuthFrame(token));
        } catch {
          setWsState("unavailable");
        }
      };
      ws.onclose = () => {
        if (wsRef.current !== ws) return;
        wsReadyRef.current = false;
        setWsState("idle");
      };
      ws.onerror = () => {
        if (wsRef.current !== ws) return;
        wsReadyRef.current = false;
        setWsState("unavailable");
      };
      ws.onmessage = (e) => {
        if (wsRef.current !== ws) return;
        try {
          const message = JSON.parse(
            e.data,
          ) as Partial<RecognitionPrediction> & { type?: string };
          if (message.type === "ready") {
            wsReadyRef.current = true;
            setWsState("connected");
            if (noHandPendingRef.current && ws.readyState === WebSocket.OPEN) {
              ws.send(JSON.stringify({ type: "no_hand" }));
              noHandPendingRef.current = false;
            }
            return;
          }
          if (
            !["recognized", "unknown", "unavailable"].includes(
              message.status || "",
            )
          )
            return;
          if (recognitionPausedRef.current) return;
          const nextPrediction: RecognitionPrediction = {
            label: typeof message.label === "string" ? message.label : null,
            confidence:
              typeof message.confidence === "number"
                ? message.confidence
                : null,
            status: message.status as RecognitionPrediction["status"],
            stable: Boolean(message.stable),
            stable_label:
              typeof message.stable_label === "string"
                ? message.stable_label
                : null,
            stable_confidence:
              typeof message.stable_confidence === "number"
                ? message.stable_confidence
                : null,
            recognition_latency_ms:
              typeof message.recognition_latency_ms === "number"
                ? message.recognition_latency_ms
                : undefined,
          };
          setPrediction((previous) =>
            retainStableCandidate(previous, nextPrediction),
          );
        } catch {
          /* Ignore malformed backend messages. */
        }
      };
    } catch {
      if (
        isCurrentRecognitionStart(
          mountedRef.current,
          operation,
          startOperationRef.current,
        )
      )
        setWsState("unavailable");
    }
  };
  const start = async () => {
    if (startInFlightRef.current || cameraOn) return;
    const operation = ++startOperationRef.current;
    startInFlightRef.current = true;
    setStarting(true);
    setCameraError("");
    setError("");
    recognitionPausedRef.current = false;
    setRecognitionPaused(false);
    let stream: MediaStream | null = null;
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        video: {
          facingMode: "user",
          width: { ideal: 640 },
          height: { ideal: 480 },
        },
        audio: false,
      });
      if (
        !isCurrentRecognitionStart(
          mountedRef.current,
          operation,
          startOperationRef.current,
        )
      ) {
        stream.getTracks().forEach((track) => track.stop());
        return;
      }
      streamRef.current = stream;
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        await videoRef.current.play();
      }
      if (
        !isCurrentRecognitionStart(
          mountedRef.current,
          operation,
          startOperationRef.current,
        )
      )
        return;
      try {
        const vision = await import("@mediapipe/tasks-vision");
        const resolver = await vision.FilesetResolver.forVisionTasks(
          "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@1.1.1/wasm",
        );
        if (
          !isCurrentRecognitionStart(
            mountedRef.current,
            operation,
            startOperationRef.current,
          )
        )
          return;
        releaseHandLandmarker(landmarkerRef.current);
        landmarkerRef.current = null;
        const detector = await vision.HandLandmarker.createFromOptions(
          resolver,
          {
            baseOptions: { modelAssetPath: "/models/hand_landmarker.task" },
            runningMode: "VIDEO",
            numHands: 2,
            minHandDetectionConfidence: 0.5,
            minHandPresenceConfidence: 0.5,
            minTrackingConfidence: 0.5,
          },
        );
        if (
          !isCurrentRecognitionStart(
            mountedRef.current,
            operation,
            startOperationRef.current,
          )
        ) {
          releaseHandLandmarker(detector);
          return;
        }
        landmarkerRef.current = detector;
      } catch {
        if (
          isCurrentRecognitionStart(
            mountedRef.current,
            operation,
            startOperationRef.current,
          )
        )
          setCameraError(
            "The landmark model could not load. Camera capture is active, but no landmarks or predictions will be shown.",
          );
      }
      if (
        !isCurrentRecognitionStart(
          mountedRef.current,
          operation,
          startOperationRef.current,
        )
      )
        return;
      cameraActiveRef.current = true;
      setCameraOn(true);
      startedAtRef.current = new Date().toISOString();
      void connectSocket(operation);
      rafRef.current = requestAnimationFrame(process);
    } catch (err) {
      if (
        isCurrentRecognitionStart(
          mountedRef.current,
          operation,
          startOperationRef.current,
        )
      ) {
        if (stream && streamRef.current === stream) {
          stream.getTracks().forEach((track) => track.stop());
          streamRef.current = null;
          if (videoRef.current) videoRef.current.srcObject = null;
        }
        setCameraError(
          (err as DOMException).name === "NotAllowedError"
            ? "Camera permission was denied. Allow camera access and try again."
            : "No compatible camera is available. Check your device and browser permissions.",
        );
      }
    } finally {
      if (startOperationRef.current === operation) {
        startInFlightRef.current = false;
        setStarting(false);
      }
    }
  };
  const clearAudio = useCallback((specific?: HTMLAudioElement | null) => {
    if (specific && audioRef.current !== specific) return;
    audioUrlRef.current = releaseAudioResource(
      audioRef.current,
      audioUrlRef.current,
      (url) => URL.revokeObjectURL(url),
    );
    audioRef.current = null;
    setSpeaking(false);
    setSpeechPaused(false);
  }, []);
  useEffect(
    () => {
      mountedRef.current = true;
      return () => {
        mountedRef.current = false;
        stop();
        clearAudio();
      };
    },
    [clearAudio, stop],
  );
  const add = () => {
    const value = draftLabel.trim();
    const feedback = manualLabelFeedback(value, config?.vocabulary);
    if (feedback) {
      setError(feedback);
      return;
    }
    setError("");
    setLabels((l) => [...l, value]);
    setConfidences((c) => [...c, null]);
    setCorrections((c) => [...c, value]);
    setDraftLabel("");
  };
  const undo = () => {
    setLabels((l) => l.slice(0, -1));
    setConfidences((c) => c.slice(0, -1));
    setCorrections((c) => c.slice(0, -1));
  };
  const clear = () => {
    setLabels([]);
    setConfidences([]);
    setCorrections([]);
    setSentence("");
    setRefineInfo(null);
  };
  const confirmSign = () => {
    const confirmation = stableConfirmation(prediction);
    if (!confirmation) return;
    setLabels((l) => [...l, confirmation.label]);
    setConfidences((c) => [...c, confirmation.confidence]);
    setPrediction((p) => (p ? { ...p, stable: false } : p));
  };
  const recordSample = () => {
    const labelFeedback = manualLabelFeedback(sampleLabel, config?.vocabulary);
    if (labelFeedback) {
      setError(labelFeedback);
      return;
    }
    if (
      !consent ||
      !sampleLabel.trim() ||
      !detected ||
      !signerId.trim() ||
      !sampleSessionId.trim() ||
      !datasetId.trim() ||
      !variation.trim()
    )
      return;
    const now = new Date().toISOString();
    const record = createSampleRecord({
      landmarks: detected.points.map((p) => ({ ...p })),
      label: sampleLabel,
      signer_id: signerId,
      session_id: sampleSessionId,
      dataset_id: datasetId,
      variation,
      consented_at_utc: consentTimestamp || now,
      captured_at_utc: now,
      record_id: crypto.randomUUID
        ? crypto.randomUUID()
        : `${Date.now()}-${Math.random().toString(36).slice(2)}`,
    });
    setSamples((s) => [...s, record]);
  };
  const downloadSamples = () => {
    if (!samples.length) return;
    const blob = new Blob(
      [samples.map((record) => JSON.stringify(record)).join("\n") + "\n"],
      { type: "application/x-ndjson" },
    );
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "signai-landmark-samples.ndjson";
    a.click();
    URL.revokeObjectURL(a.href);
  };
  const refine = async () => {
    if (!labels.length) return;
    setRefining(true);
    setError("");
    try {
      const d = await api<RefineResponse>("/recognition/refine", {
        method: "POST",
        body: JSON.stringify({
          confirmed_labels: labels,
          language: config?.language || "ISL",
          uncertainties: confidences.map((c) => (c === null ? null : 1 - c)),
          corrections,
        }),
      });
      setRefineInfo(d);
      setSentence(d.proposed_text || "");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setRefining(false);
    }
  };
  const speak = async () => {
    if (!sentence.trim()) return;
    if (!speechEnabled) {
      setSpeechError("Speech is disabled in Settings.");
      return;
    }
    setSpeechError("");
    setSpeaking(true);
    let audio: HTMLAudioElement | null = null;
    try {
      const blob = await apiBlob("/tts/speak", {
          method: "POST",
          body: JSON.stringify({
            text: sentence,
            voice_id: preferredVoice || undefined,
            language: speechLanguage || undefined,
          }),
      });
      if (!blob.type.startsWith("audio/"))
        throw new Error("The speech service did not return audio.");
      const url = URL.createObjectURL(blob);
      if (audioUrlRef.current) URL.revokeObjectURL(audioUrlRef.current);
      audioUrlRef.current = url;
      audio = new Audio(url);
      audioRef.current = audio;
      audio.onended = () => {
        clearAudio(audio!);
      };
      audio.onerror = () => {
        if (audioRef.current !== audio) return;
        clearAudio(audio);
        setSpeechError("Audio playback failed.");
      };
      await audio.play();
    } catch (e) {
      if (audio) clearAudio(audio);
      setSpeaking(false);
      setSpeechError((e as Error).message);
    }
  };
  const stopSpeech = () => {
    clearAudio();
  };
  const togglePause = () => {
    const a = audioRef.current;
    if (!a) return;
    if (a.paused) {
      void a
        .play()
        .then(() => setSpeechPaused(false))
        .catch((e) => {
          if (audioRef.current !== a) return;
          clearAudio(a);
          setSpeechError((e as Error).message || "Audio playback failed.");
        });
    } else {
      a.pause();
      setSpeechPaused(true);
    }
  };
  const save = async () => {
    setError("");
    try {
      await api("/recognition/sessions", {
        method: "POST",
        body: JSON.stringify({
          labels,
          confidences,
          corrections,
          language: config?.language || "ISL",
          generated_text: sentence || null,
          started_at: startedAtRef.current,
          completed_at: new Date().toISOString(),
        }),
      });
      setSaved("Session saved.");
      setTimeout(() => setSaved(""), 3000);
    } catch (e) {
      if (e instanceof ApiError && e.status === 403)
        setError(
          "Session history is disabled in Settings; this session was not saved. Enable “Allow saving session history” in Settings and try again.",
        );
      else setError((e as Error).message);
    }
  };
  const candidateLabel = prediction?.stable
    ? prediction.stable_label
    : prediction?.label;
  const candidateConfidence = prediction?.stable
    ? prediction.stable_confidence
    : prediction?.confidence;
  const candidateText =
    !prediction || prediction.status === "unknown"
      ? "Unknown / no sign detected"
      : prediction.status === "unavailable"
        ? "Recognition unavailable"
        : candidateLabel && typeof candidateConfidence === "number"
          ? `${candidateLabel} · ${(candidateConfidence * 100).toFixed(1)}%`
          : "Unknown / no sign detected";
  return (
    <>
      <PageTitle
        eyebrow="Live workspace"
        title="Recognize"
        detail="Start only when you choose. Raw camera frames stay in this browser; only 129-value hand features (one or two hands) are sent at a practical cadence."
        action={
          <StatusBadge
            status={config?.model_available ? "ready" : "unavailable"}
          >
            {config?.model_available ? "Model available" : "Model unavailable"}
          </StatusBadge>
        }
      />
      {!config?.model_available && (
        <div style={{ marginBottom: 18 }}>
          <Notice>{modelDetail}</Notice>
        </div>
      )}
      {cameraError && (
        <div style={{ marginBottom: 18 }}>
          <Notice tone="error">{cameraError}</Notice>
        </div>
      )}
      {error && (
        <div style={{ marginBottom: 18 }}>
          <Notice tone="error">{error}</Notice>
        </div>
      )}
      {saved && (
        <div style={{ marginBottom: 18 }}>
          <Notice tone="success">{saved}</Notice>
        </div>
      )}
      <div className="camera-layout">
        <section className="card camera-card">
          <div className="camera-stage">
            <video
              ref={videoRef}
              className={cameraOn ? "active" : ""}
              playsInline
              muted
              aria-label="Local camera preview"
            />
            <canvas ref={canvasRef} aria-hidden="true" />
            {!cameraOn && (
              <div className="camera-empty">
                <CameraOff size={29} />
                <strong>Camera is off</strong>
                <span>Nothing is captured until you press Start camera.</span>
              </div>
            )}
          </div>
          <div className="camera-controls">
            {cameraOn || starting ? (
              <Button variant="secondary" onClick={stop}>
                <CircleStop size={16} />
                {starting && !cameraOn ? "Cancel camera start" : "Stop camera"}
              </Button>
            ) : (
              <Button onClick={start}>
                <Camera size={16} />
                Start camera
              </Button>
            )}
            {cameraOn && (
              <Button variant="secondary" onClick={toggleRecognition}>
                {recognitionPaused ? <Play size={16} /> : <Pause size={16} />}
                {recognitionPaused ? "Resume recognition" : "Pause recognition"}
              </Button>
            )}
            <StatusBadge
              status={recognitionPaused ? "pending" : detected ? "observed" : "pending"}
            >
              {recognitionPaused
                ? "Recognition paused"
                : detected
                  ? "Landmark observed"
                  : "Waiting for a hand"}
            </StatusBadge>
            <span
              className="mono"
              style={{ color: "#aaa", marginLeft: "auto" }}
            >
              {recognitionPaused
                ? "FEATURES / PAUSED"
                : wsState === "connected"
                ? "FEATURES / CONNECTED"
                : wsState === "unavailable"
                  ? "FEATURES / UNAVAILABLE"
                  : "FEATURES / LOCAL"}
            </span>
          </div>
        </section>
        <aside className="workspace-panel">
          <section className="card">
            <div className="section-heading" style={{ margin: "0 0 9px" }}>
              <h2>Current candidate</h2>
              <StatusBadge
                status={
                  prediction?.stable
                    ? "ready"
                    : prediction?.status === "recognized"
                      ? "observed"
                      : "pending"
                }
              >
                {prediction?.stable ? "Stable" : "Live backend result"}
              </StatusBadge>
            </div>
            <strong style={{ fontSize: "1.25rem" }}>{candidateText}</strong>
            {prediction?.stable && prediction.stable_label && (
              <div className="panel-actions" style={{ marginTop: 13 }}>
                <Button onClick={confirmSign}>
                  <Check size={15} />
                  Confirm sign “{prediction.stable_label}”
                </Button>
              </div>
            )}
            <p className="muted" style={{ fontSize: ".78rem", marginTop: 12 }}>
              Nothing enters the transcript until you explicitly confirm it.
            </p>
          </section>
          <section className="card">
            <div className="section-heading" style={{ margin: "0 0 9px" }}>
              <h2>Confirmed sequence</h2>
              <StatusBadge status="observed">User confirmed</StatusBadge>
            </div>
            <div className="chips">
              {labels.length ? (
                labels.map((label, i) => (
                  <span className="chip" key={`${label}-${i}`}>
                    {label}
                    {confidences[i] !== null && (
                      <small>{` ${(confidences[i]! * 100).toFixed(0)}%`}</small>
                    )}
                  </span>
                ))
              ) : (
                <span className="muted" style={{ fontSize: ".82rem" }}>
                  No labels confirmed.
                </span>
              )}
            </div>
            <p className="muted" style={{ fontSize: ".78rem", margin: "10px 0 0" }}>
              {config?.vocabulary?.length
                ? `Configured labels only: ${config.vocabulary.join(", ")}`
                : "Manual labels are unavailable because no recognition vocabulary is configured."}
            </p>
            <div className="panel-actions">
              <input
                value={draftLabel}
                onChange={(e) => setDraftLabel(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && add()}
                placeholder="Type a configured label"
                aria-label="Label correction"
                style={{
                  flex: 1,
                  minWidth: 130,
                  padding: 10,
                  border: "1px solid #ccc",
                  borderRadius: 6,
                }}
              />
              <Button variant="secondary" onClick={add}>
                <Plus size={15} />
                Add
              </Button>
              <Button variant="ghost" onClick={undo} disabled={!labels.length}>
                <RotateCcw size={15} />
                Undo
              </Button>
              <Button variant="ghost" onClick={clear} disabled={!labels.length}>
                <Eraser size={15} />
                Clear
              </Button>
            </div>
          </section>
          <section className="reviewed">
            <div className="section-heading" style={{ margin: "0 0 0" }}>
              <h2>Reviewed language</h2>
              <StatusBadge status="pending">Editable</StatusBadge>
            </div>
            <textarea
              value={sentence}
              onChange={(e) => setSentence(e.target.value)}
              placeholder="Generate a conservative sentence from your confirmed labels, then edit it here."
              aria-label="Reviewed sentence"
            />
            <div className="panel-actions" style={{ marginTop: 13 }}>
              <Button variant="secondary" loading={refining} onClick={refine}>
                Generate sentence
              </Button>
              <Button
                variant="secondary"
                onClick={speak}
                disabled={!sentence || speaking}
              >
                <Volume2 size={15} />
                Speak
              </Button>
              <Button
                variant="ghost"
                onClick={togglePause}
                disabled={!speaking}
              >
                {speechPaused ? <Play size={15} /> : <Pause size={15} />}{" "}
                {speechPaused ? "Resume" : "Pause"}
              </Button>
              <Button variant="ghost" onClick={stopSpeech} disabled={!speaking}>
                <Square size={13} />
                Stop speaking
              </Button>
            </div>
            {refineInfo && (
              <p style={{ color: "#ccc", fontSize: ".77rem" }}>
                Uncertainty:{" "}
                {refineInfo.uncertainty === null
                  ? "not provided"
                  : `${(refineInfo.uncertainty * 100).toFixed(1)}%`}
                . {refineInfo.explanation}
              </p>
            )}
            {speechError && (
              <p style={{ color: "#ccc", fontSize: ".77rem" }}>{speechError}</p>
            )}
          </section>
          <section className="card">
            <div className="section-heading" style={{ margin: "0 0 10px" }}>
              <h2>Consent-based sample collection</h2>
              <StatusBadge status="pending">Optional</StatusBadge>
            </div>
            <p className="muted" style={{ fontSize: ".8rem" }}>
              Raw landmarks are kept locally and exported as one
              newline-delimited JSON record per captured hand. No image or video
              is stored. Consent and identifiers are required.
            </p>
            <label
              style={{
                display: "flex",
                gap: 8,
                alignItems: "center",
                fontSize: ".8rem",
                margin: "14px 0",
              }}
            >
              <input
                type="checkbox"
                checked={consent}
                onChange={(e) => {
                  setConsent(e.target.checked);
                  if (e.target.checked)
                    setConsentTimestamp(new Date().toISOString());
                }}
              />{" "}
              I consent to collect these landmark samples on this device.
            </label>
            <div className="form-stack" style={{ gap: 8 }}>
              <input
                value={signerId}
                onChange={(e) => setSignerId(e.target.value)}
                placeholder="Signer ID"
                aria-label="Signer ID"
              />
              <input
                value={sampleSessionId}
                onChange={(e) => setSampleSessionId(e.target.value)}
                placeholder="Sample session ID"
                aria-label="Sample session ID"
              />
              <input
                value={datasetId}
                onChange={(e) => setDatasetId(e.target.value)}
                placeholder="Dataset ID"
                aria-label="Dataset ID"
              />
              <input
                value={variation}
                onChange={(e) => setVariation(e.target.value)}
                placeholder="Variation (e.g. front-light)"
                aria-label="Variation"
              />
              <div className="panel-actions">
                <input
                  value={sampleLabel}
                  onChange={(e) => setSampleLabel(e.target.value)}
                  placeholder="Label"
                  aria-label="Sample label"
                  style={{
                    flex: 1,
                    minWidth: 130,
                    padding: 10,
                    border: "1px solid #ccc",
                    borderRadius: 6,
                  }}
                />
                <Button
                  variant="secondary"
                  onClick={recordSample}
                  disabled={
                    !consent ||
                    !sampleLabel ||
                    !detected ||
                    !signerId ||
                    !sampleSessionId ||
                    !datasetId ||
                    !variation
                  }
                >
                  <Mic size={15} />
                  Record raw hand
                </Button>
                <Button
                  variant="ghost"
                  onClick={downloadSamples}
                  disabled={!samples.length}
                >
                  <Download size={15} />
                  Export {samples.length} NDJSON
                </Button>
              </div>
            </div>
          </section>
          {!sessionHistoryEnabled && (
            <p id="session-history-save-help" className="muted" role="status">
              Session history is disabled in Settings. New reviewed sessions
              will not be saved; older saved sessions remain.
            </p>
          )}
          <Button
            onClick={save}
            disabled={!labels.length || !sessionHistoryEnabled}
            aria-describedby={
              !sessionHistoryEnabled ? "session-history-save-help" : undefined
            }
          >
            <Save size={16} />
            Save reviewed session
          </Button>
        </aside>
      </div>
    </>
  );
}