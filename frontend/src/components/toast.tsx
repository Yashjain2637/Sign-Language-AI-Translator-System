import { useCallback, useEffect, useRef, useState } from "react";
import { AlertCircle, Check, Info, X } from "lucide-react";
import "./toast.css";

export type ToastTone = "success" | "error" | "info";
type ToastMessage = { id: number; message: string; tone: ToastTone };
const eventName = "signai:toast";
let nextId = 0;

export function showToast(message: string, tone: ToastTone = "success") {
  if (typeof window === "undefined" || !message.trim()) return;
  const detail: ToastMessage = { id: ++nextId, message, tone };
  window.dispatchEvent(new CustomEvent<ToastMessage>(eventName, { detail }));
}

export function ToastViewport() {
  const [items, setItems] = useState<ToastMessage[]>([]);
  const timers = useRef(new Map<number, number>());

  const dismiss = useCallback((id: number) => {
    const timer = timers.current.get(id);
    if (timer !== undefined) window.clearTimeout(timer);
    timers.current.delete(id);
    setItems((current) => current.filter((item) => item.id !== id));
  }, []);

  useEffect(() => {
    const onToast = (event: Event) => {
      const detail = (event as CustomEvent<ToastMessage>).detail;
      if (!detail || !detail.message.trim()) return;
      setItems((current) => [...current, detail].slice(-3));
      timers.current.set(
        detail.id,
        window.setTimeout(() => dismiss(detail.id), 5000),
      );
    };
    window.addEventListener(eventName, onToast);
    return () => {
      window.removeEventListener(eventName, onToast);
      timers.current.forEach((timer) => window.clearTimeout(timer));
      timers.current.clear();
    };
  }, [dismiss]);

  return (
    <div
      className="toast-viewport"
      aria-label="Notifications"
      aria-live="polite"
      aria-relevant="additions text"
      aria-atomic="false"
    >
      {items.map((item) => {
        const Icon =
          item.tone === "success"
            ? Check
            : item.tone === "error"
              ? AlertCircle
              : Info;
        return (
          <div
            className={`toast toast-${item.tone}`}
            role={item.tone === "error" ? "alert" : "status"}
            key={item.id}
          >
            <Icon className="toast-icon" size={17} aria-hidden="true" />
            <span className="toast-message">{item.message}</span>
            <button
              className="toast-dismiss"
              type="button"
              aria-label="Dismiss notification"
              onClick={() => dismiss(item.id)}
            >
              <X size={15} aria-hidden="true" />
            </button>
          </div>
        );
      })}
    </div>
  );
}
