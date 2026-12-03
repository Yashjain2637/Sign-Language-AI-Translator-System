import { useEffect, useState } from "react";
import { Trash2 } from "lucide-react";
import { api, type Session, type SessionsPage } from "../lib/api";
import { Button, Notice, PageTitle } from "../components/ui";
import { showToast } from "../components/toast";
function durationLabel(session: Session) {
  if (!session.started_at || !session.completed_at) return "—";
  const seconds =
    (Date.parse(session.completed_at) - Date.parse(session.started_at)) / 1000;
  return Number.isFinite(seconds) && seconds >= 0
    ? `${Math.round(seconds)} sec`
    : "—";
}
export function History() {
  const [items, setItems] = useState<Session[]>([]);
  const [page, setPage] = useState(1);
  const [total, setTotal] = useState(0);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const load = () => {
    setBusy(true);
    setError("");
    api<SessionsPage>(`/sessions?page=${page}&page_size=10`)
      .then((d) => {
        setItems(d.items || []);
        setTotal(d.total || 0);
      })
      .catch((e) => setError((e as Error).message))
      .finally(() => setBusy(false));
  };
  useEffect(load, [page]);
  const remove = async (id: string) => {
    if (!window.confirm("Delete this saved session? This cannot be undone."))
      return;
    try {
      await api(`/sessions/${id}`, { method: "DELETE" });
      showToast("Saved session deleted.");
      load();
    } catch (e) {
      setError((e as Error).message);
    }
  };
  return (
    <>
      <PageTitle
        eyebrow="Your record"
        title="History"
        detail="Saved only when you choose. Camera frames and raw recordings are not stored by default."
      />
      <div aria-live="polite">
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
      </div>
      <div className="table-wrap">
        {busy ? (
          <div className="empty">Loading your sessions…</div>
        ) : error ? (
          <div className="empty">
            Your history could not be loaded. Use Retry to try again.
          </div>
        ) : items.length ? (
          <table className="session-table">
            <thead>
              <tr>
                <th>Date</th>
                <th>Duration</th>
                <th>Observed labels</th>
                <th>Reviewed text</th>
                <th>
                  <span className="sr-only">Actions</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {items.map((s) => (
                <tr key={s.id}>
                  <td>{new Date(s.created_at).toLocaleString()}</td>
                  <td>{durationLabel(s)}</td>
                  <td>{s.labels?.join(" · ") || "—"}</td>
                  <td>
                    {s.generated_text || (
                      <span className="muted">Not generated</span>
                    )}
                  </td>
                  <td>
                    <button
                      className="icon-button"
                      onClick={() => remove(s.id)}
                      aria-label={`Delete session from ${new Date(s.created_at).toLocaleDateString()}`}
                    >
                      <Trash2 size={15} />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <div className="empty">
            No saved sessions yet. Recognize and save a reviewed sequence to
            build your history.
          </div>
        )}
      </div>
      {total > 10 && (
        <div className="pagination">
          <Button
            variant="secondary"
            disabled={page === 1}
            onClick={() => setPage((p) => p - 1)}
          >
            Previous
          </Button>
          <span className="mono" style={{ padding: "12px 6px" }}>
            Page {page}
          </span>
          <Button
            variant="secondary"
            disabled={page * 10 >= total}
            onClick={() => setPage((p) => p + 1)}
          >
            Next
          </Button>
        </div>
      )}
    </>
  );
}
