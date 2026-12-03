import { useEffect, useState } from "react";
import {
  ArrowRight,
  GitBranch,
  LockKeyhole,
  ScanLine,
  Accessibility,
} from "lucide-react";
import { Link } from "react-router-dom";
import { api, type RecognitionConfig } from "../lib/api";
import { Brand } from "../components/ui";

export function Landing() {
  const contact = import.meta.env.VITE_CONTACT_EMAIL?.trim();
  const github = import.meta.env.VITE_GITHUB_URL?.trim();
  const [config, setConfig] = useState<RecognitionConfig | null>(null);
  const [configError, setConfigError] = useState("");
  const [configLoading, setConfigLoading] = useState(true);
  useEffect(() => {
    let active = true;
    api<RecognitionConfig>("/recognition/config")
      .then((data) => {
        if (active) setConfig(data);
      })
      .catch(() => {
        if (active)
          setConfigError(
            "The configured vocabulary and model status could not be loaded. No labels or predictions are shown.",
          );
      })
      .finally(() => {
        if (active) setConfigLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  return (
    <div className="landing">
      <header className="landing-nav">
        <Brand />
        <div className="landing-nav-actions">
          <a href="#how">How it works</a>
          <Link to="/login">Sign in</Link>
          <Link to="/register" className="button button-primary">
            Get started <ArrowRight size={15} />
          </Link>
        </div>
      </header>
      <main>
        <section className="hero">
          <div>
            <p className="eyebrow">
              Bridging communication through intelligent vision.
            </p>
            <h1>Communication, understood.</h1>
            <p className="hero-copy">
              SignAI turns supported, isolated hand gestures into a
              user-reviewed sequence—then helps you shape it into speech. Your
              camera stays in your browser; only compact landmark coordinates
              are sent for recognition.
            </p>
            <div className="hero-actions">
              <Link to="/register" className="button button-primary">
                Start Recognizing <ArrowRight size={16} />
              </Link>
              <a href="#how" className="button button-secondary">
                Explore How It Works
              </a>
            </div>
          </div>
          <div
            className="hero-visual"
            aria-label="Illustration of the recognition workspace"
          >
            <div className="preview-window">
              <div className="preview-top">
                <span>RECOGNITION / READY</span>
                <span>LOCAL CAMERA</span>
              </div>
              <div className="preview-stage">
                <div className="hand-outline" aria-hidden="true" />
              </div>
              <div className="preview-foot">
                <div className="preview-line" />
                <div className="preview-line short" />
                <p className="disclosure">
                  Interface preview only. No live prediction, confidence, or
                  camera stream is shown here.
                </p>
              </div>
            </div>
          </div>
        </section>
        <section
          className="landing-config-section"
          aria-labelledby="configured-heading"
        >
          <div className="section-inner">
            <p className="section-kicker">Deployment disclosure</p>
            <h2 id="configured-heading">What is configured here</h2>
            {configLoading ? (
              <p className="muted">Checking the recognition configuration…</p>
            ) : configError ? (
              <div className="notice notice-error">{configError}</div>
            ) : config ? (
              <div className="configured-grid">
                <div>
                  <span className="mono">LANGUAGE</span>
                  <strong>{config.language || "Not specified"}</strong>
                  <p className="muted">
                    Only this configured language is used; no alternate
                    vocabulary is implied.
                  </p>
                </div>
                <div>
                  <span className="mono">MODEL</span>
                  <strong>
                    {config.model_available
                      ? "Trained model available"
                      : "No trained model available"}
                  </strong>
                  <p className="muted">
                    {config.model_available
                      ? "Recognition can report results when the model and camera are ready."
                      : config.detail ||
                        "Recognition will not produce predictions until a trained model is configured."}
                  </p>
                </div>
                <div className="configured-labels">
                  <span className="mono">CONFIGURED LABELS</span>
                  {config.vocabulary.length ? (
                    <ul>
                      {config.vocabulary.map((label) => (
                        <li key={label}>{label}</li>
                      ))}
                    </ul>
                  ) : (
                    <p className="muted">No configured labels are available.</p>
                  )}
                </div>
              </div>
            ) : (
              <p className="muted">
                No recognition configuration is available.
              </p>
            )}
          </div>
        </section>
        <section className="steps-section" id="how">
          <div className="section-inner">
            <p className="section-kicker">A deliberate four-step flow</p>
            <h2>Observed first. Reviewed by you.</h2>
            <div className="step-grid">
              {[
                [
                  "01",
                  "Capture",
                  "Start the camera only when you choose. The browser detects real hand landmarks locally.",
                ],
                [
                  "02",
                  "Recognize",
                  "A configured model can receive normalized coordinates—not image frames.",
                ],
                [
                  "03",
                  "Refine",
                  "Correct, reorder, undo, or clear the observed sequence before language is proposed.",
                ],
                [
                  "04",
                  "Speak",
                  "Edit the reviewed sentence and request speech only when it is ready.",
                ],
              ].map(([n, t, d]) => (
                <article className="step" key={n}>
                  <span className="step-num">{n}</span>
                  <h3>{t}</h3>
                  <p>{d}</p>
                </article>
              ))}
            </div>
          </div>
        </section>
        <section className="honesty-section">
          <div className="honesty-grid">
            <div>
              <p className="section-kicker">Designed for clarity</p>
              <h2>Useful without pretending to be universal.</h2>
              <p>
                SignAI is a limited-vocabulary interface for isolated supported
                gestures. It does not translate full sign-language grammar,
                infer a person’s intent, or manufacture a result when the model
                is unavailable.
              </p>
            </div>
            <ul className="honesty-list">
              <li>
                <strong>
                  <LockKeyhole size={16} aria-hidden="true" /> Privacy by
                  default
                </strong>
                Camera frames stay in the browser. Landmark data is the only
                recognition input sent.
              </li>
              <li>
                <strong>
                  <Accessibility size={16} aria-hidden="true" /> Built for
                  access
                </strong>
                Keyboard-friendly controls, clear status language, and
                reduced-motion support are part of the interface.
              </li>
              <li>
                <strong>
                  <ScanLine size={16} aria-hidden="true" /> Real state, visible
                </strong>
                Model, provider, camera, and speech availability are shown as
                they are—not as a demo.
              </li>
            </ul>
          </div>
        </section>
      </main>
      <footer className="landing-footer">
        <span>© SignAI · Communication, understood.</span>
        <span>
          <Link to="/docs">Documentation</Link>
          {contact ? (
            <a href={`mailto:${contact}`}>Contact</a>
          ) : (
            <span aria-label="Contact not configured">
              Contact not configured
            </span>
          )}
          {github ? (
            <a href={github} target="_blank" rel="noreferrer">
              <GitBranch size={13} style={{ verticalAlign: "middle" }} /> GitHub
            </a>
          ) : (
            <span aria-label="Repository not connected">
              Repository not connected
            </span>
          )}
        </span>
      </footer>
    </div>
  );
}
