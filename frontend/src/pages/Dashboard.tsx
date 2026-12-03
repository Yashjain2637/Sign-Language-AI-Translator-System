import { ArrowRight, Camera, Clock3, Settings2 } from "lucide-react";
import { Link } from "react-router-dom";
import { useEffect, useState } from "react";
import {
  api,
  type RecognitionStatus,
  type Session,
  type SessionsPage,
  type UserSettings,
} from "../lib/api";
import { PageTitle, StatusBadge, Notice, Button } from "../components/ui";
import { useAuth } from "../context/AuthContext";
export function Dashboard() {
  const { user } = useAuth();
  const [sessions, setSessions] = useState<Session[]>([]);
  const [total, setTotal] = useState(0);
  const [recognition, setRecognition] = useState<RecognitionStatus | null>(
    null,
  );
  const [language, setLanguage] = useState("Not reported");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const load = () => {
    setBusy(true);
    setError("");
    Promise.allSettled([
      api<SessionsPage>("/sessions?page=1&page_size=5"),
      api<RecognitionStatus>("/recognition/status"),
      api<UserSettings>("/settings"),
    ])
      .then(([page, status, settings]) => {
        const failures = [page, status, settings].filter(
          (result) => result.status === "rejected",
        ) as PromiseRejectedResult[];
        if (page.status === "fulfilled") {
          setSessions(page.value.items || []);
          setTotal(page.value.total || 0);
        }
        if (status.status === "fulfilled") setRecognition(status.value);
        if (settings.status === "fulfilled")
          setLanguage(settings.value.recognition_language || "Not reported");
        if (failures.length)
          setError(
            failures[0].reason instanceof Error
              ? failures[0].reason.message
              : "Some workspace data could not be loaded.",
          );
      })
      .finally(() => setBusy(false));
  };
  useEffect(load, []);
  const title = `Good to see you${user?.display_name ? `, ${user.display_name}` : ""}.`;
  const modelReady = Boolean(
    recognition?.available && recognition?.model_loaded,
  );
  const modelLabel = recognition
    ? recognition.available
      ? modelReady
        ? "Available"
        : "Available · loading"
      : "Unavailable"
    : "Checking…";
  return (
    <>
      <PageTitle
        eyebrow="Workspace overview"
        title={title}
        action={
          <Button variant="secondary" onClick={load} disabled={busy}>
            Refresh
          </Button>
        }
      />
      <div className="grid grid-3">
        <div className="card stat-card">
          <span className="stat-label">Saved sessions</span>
          <strong className="stat-value">{total}</strong>
          <span className="stat-note">Total saved to your account</span>
        </div>
        <div className="card stat-card">
          <span className="stat-label">Recognition model</span>
          <strong className="stat-value" style={{ fontSize: "1.35rem" }}>
            {modelLabel}
          </strong>
          <StatusBadge
            status={
              recognition
                ? modelReady
                  ? "ready"
                  : recognition.available
                    ? "pending"
                    : "unavailable"
                : "pending"
            }
          >
            {recognition?.reason ||
              recognition?.model_version ||
              "Checking availability"}
          </StatusBadge>
          <span className="stat-note">
            Language: {language} · Vocabulary:{" "}
            {recognition?.vocabulary?.length
              ? recognition.vocabulary.join(", ")
              : recognition
                ? "None reported"
                : "Checking…"}
          </span>
        </div>
        <div className="card stat-card">
          <span className="stat-label">Privacy mode</span>
          <strong className="stat-value" style={{ fontSize: "1.35rem" }}>
            Landmarks only
          </strong>
          <span className="stat-note">No camera frames uploaded</span>
        </div>
      </div>
      {error && (
        <div style={{ marginTop: 18 }}>
          <Notice tone="error">
            {error}{" "}
            <button className="link" onClick={load}>
              Retry
            </button>
          </Notice>
        </div>
      )}
      <div className="section-heading">
        <h2>Quick start</h2>
      </div>
      <div className="grid grid-2">
        <div className="card">
          <Camera size={20} />
          <h3 style={{ marginTop: 18 }}>Open recognition</h3>
          <p className="muted">
            Start your camera when you are ready. Nothing begins until you click
            start.
          </p>
          <Link
            to="/recognize"
            className="button button-primary"
            style={{ marginTop: 15 }}
          >
            Start recognizing <ArrowRight size={16} />
          </Link>
        </div>
        <div className="card">
          <Settings2 size={20} />
          <h3 style={{ marginTop: 18 }}>Review setup</h3>
          <p className="muted">
            Choose language and speech preferences, and see what is actually
            configured.
          </p>
          <Link
            to="/settings"
            className="button button-secondary"
            style={{ marginTop: 15 }}
          >
            Open settings
          </Link>
        </div>
      </div>
      <div className="section-heading">
        <h2>Recent sessions</h2>
        <Link className="link" to="/history">
          View all
        </Link>
      </div>
      <div className="table-wrap">
        {sessions.length ? (
          <table className="session-table">
            <thead>
              <tr>
                <th>Date</th>
                <th>Observed labels</th>
                <th>Reviewed text</th>
              </tr>
            </thead>
            <tbody>
              {sessions.map((s) => (
                <tr key={s.id}>
                  <td>
                    <Clock3 size={14} style={{ verticalAlign: "middle" }} />{" "}
                    {new Date(s.created_at).toLocaleDateString()}
                  </td>
                  <td>{s.labels?.join(" · ") || "No labels saved"}</td>
                  <td>
                    {s.generated_text || (
                      <span className="muted">Not generated</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : error ? (
          <div className="empty">
            Recent sessions could not be loaded. Use Retry above.
          </div>
        ) : (
          <div className="empty">
            No saved sessions yet. Your first reviewed session will appear here.
          </div>
        )}
      </div>
    </>
  );
}
