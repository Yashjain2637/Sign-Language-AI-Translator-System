import { useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import {
  api,
  rootApiResult,
  type DependencyStatus,
  type RecognitionStatus,
  type ReadyOut,
} from "../lib/api";
import { Button, Notice, PageTitle, StatusBadge } from "../components/ui";

type DisplayState =
  | "available"
  | "not configured"
  | "unavailable"
  | "ready"
  | "pending"
  | "unknown";
type DisplayCheck = { status: DisplayState; detail: string };
type ReadyPayload = ReadyOut | { detail: ReadyOut };
type RootResult = { status: number; data?: ReadyPayload };

const fallback = (status: DisplayState, detail: string): DisplayCheck => ({
  status,
  detail,
});

function isDependencyStatus(value: unknown): value is DependencyStatus {
  if (!value || typeof value !== "object") return false;
  const dependency = value as Partial<DependencyStatus>;
  return (
    typeof dependency.configured === "boolean" &&
    typeof dependency.available === "boolean" &&
    (typeof dependency.reason === "string" || dependency.reason === null)
  );
}

function isReadyOut(value: unknown): value is ReadyOut {
  if (!value || typeof value !== "object") return false;
  const ready = value as Partial<ReadyOut>;
  return (
    typeof ready.ready === "boolean" &&
    isDependencyStatus(ready.database) &&
    isDependencyStatus(ready.recognition) &&
    isDependencyStatus(ready.llm) &&
    isDependencyStatus(ready.tts)
  );
}

export function readinessPayload(result: RootResult): ReadyOut | undefined {
  if (result.status === 503) {
    const detail = result.data && "detail" in result.data
      ? result.data.detail
      : undefined;
    return isReadyOut(detail) ? detail : undefined;
  }
  return result.status >= 200 && result.status < 300 && isReadyOut(result.data)
    ? result.data
    : undefined;
}

export function displayDependency(
  dependency: DependencyStatus | undefined,
): DisplayCheck {
  if (!dependency) return fallback("unknown", "Readiness data is unavailable.");
  if (dependency.available) {
    return fallback("available", dependency.reason || "Available");
  }
  if (dependency.configured) {
    return fallback(
      "unavailable",
      dependency.reason || "Configured but unavailable",
    );
  }
  return fallback("not configured", dependency.reason || "Not configured");
}

function badgeStatus(status: DisplayState): "ready" | "unavailable" | "pending" {
  if (status === "available" || status === "ready") return "ready";
  if (status === "pending" || status === "unknown") return "pending";
  return "unavailable";
}

function stateLabel(status: DisplayState): string {
  return status.charAt(0).toUpperCase() + status.slice(1);
}

export function Status() {
  const [checks, setChecks] = useState<Record<string, DisplayCheck>>({});
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const load = () => {
    setBusy(true);
    setError("");
    Promise.allSettled([
      rootApiResult<{ status?: string }>("/health/live"),
      rootApiResult<ReadyPayload>("/health/ready"),
      api<RecognitionStatus>("/recognition/status"),
    ])
      .then(([live, ready, recognition]) => {
        const failures = [live, ready, recognition].filter(
          (result) => result.status === "rejected",
        ) as PromiseRejectedResult[];
        const liveResult = live.status === "fulfilled" ? live.value : null;
        const readyResult = ready.status === "fulfilled" ? ready.value : null;
        const recognitionResult =
          recognition.status === "fulfilled" ? recognition.value : null;
        const readyDetail = readyResult
          ? readinessPayload(readyResult)
          : undefined;
        const next: Record<string, DisplayCheck> = {
          backend:
            liveResult && liveResult.status >= 200 && liveResult.status < 300
              ? fallback("ready", "Liveness endpoint responded")
              : fallback(
                  "unavailable",
                  "Liveness endpoint did not respond successfully",
                ),
          readiness: readyDetail
            ? readyDetail.ready
              ? fallback("ready", "Readiness checks passed")
              : fallback("unavailable", "Readiness checks did not pass")
            : fallback("unknown", "Could not read readiness status"),
          database: displayDependency(readyDetail?.database),
          recognition: displayDependency(readyDetail?.recognition),
          llm: displayDependency(readyDetail?.llm),
          tts: displayDependency(readyDetail?.tts),
        };
        if (recognitionResult)
          next.model = recognitionResult.available
            ? recognitionResult.model_loaded
              ? fallback(
                  "ready",
                  recognitionResult.reason ||
                    `Loaded ${recognitionResult.model_version || "configured model"}`,
                )
              : fallback(
                  "pending",
                  recognitionResult.reason ||
                    "Recognition model is available but still loading",
                )
            : fallback(
                "unavailable",
                recognitionResult.reason ||
                  "Recognition model is not available",
              );
        else
          next.model = fallback("unknown", "Could not read recognition status");
        setChecks(next);
        if (failures.length)
          setError(
            failures[0].reason instanceof Error
              ? failures[0].reason.message
              : "Some status checks could not be loaded.",
          );
      })
      .finally(() => setBusy(false));
  };
  useEffect(load, []);
  return (
    <>
      <PageTitle
        eyebrow="Transparent dependencies"
        title="System status"
        detail="No secret values are shown. An unavailable optional provider does not block camera capture or local landmark detection."
        action={
          <Button variant="secondary" onClick={load} disabled={busy}>
            <RefreshCw size={15} />
            Refresh
          </Button>
        }
      />
      {error && (
        <div style={{ marginBottom: 18 }}>
          <Notice tone="error">
            {error}{" "}
            <button className="link" onClick={load}>
              Retry
            </button>
          </Notice>
        </div>
      )}
      <div className="card">
        <div className="system-list">
          {Object.entries({
            backend: "Backend API",
            readiness: "Backend readiness",
            database: "Database",
            recognition: "Recognition service",
            model: "Recognition model",
            llm: "Sentence refinement",
            tts: "Text to speech",
          }).map(([key, label]) => {
            const check = checks[key] || fallback("pending", "Checking…");
            return (
              <div className="system-row" key={key}>
                <div>
                  <strong>{label}</strong>
                  <p>{check.detail || "No additional detail."}</p>
                </div>
                <StatusBadge status={badgeStatus(check.status)}>
                  {stateLabel(check.status)}
                </StatusBadge>
              </div>
            );
          })}
        </div>
      </div>
      <p className="muted mono" style={{ marginTop: 20 }}>
        Camera inference: browser-side MediaPipe Hand Landmarker · video frames
        remain local
      </p>
    </>
  );
}
