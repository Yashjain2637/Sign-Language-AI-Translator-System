import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, type RecognitionConfig, type UserSettings } from "../lib/api";
import { Button, Notice, PageTitle } from "../components/ui";
import { showToast } from "../components/toast";
import { useAuth } from "../context/AuthContext";

type ThemePreference = "system" | "light" | "dark";
function applyThemePreference(preference: ThemePreference) {
  const resolved =
    preference === "system"
      ? typeof window.matchMedia === "function" &&
        window.matchMedia("(prefers-color-scheme: dark)").matches
        ? "dark"
        : "light"
      : preference;
  document.documentElement.dataset.theme = resolved;
  document.documentElement.style.colorScheme = resolved;
}

export function Settings() {
  const { clearAuth, logout, user } = useAuth();
  const navigate = useNavigate();
  const [displayName, setDisplayName] = useState(user?.display_name || "");
  const [language, setLanguage] = useState("");
  const [configuredLanguage, setConfiguredLanguage] = useState<string | null>(
    null,
  );
  const [recognitionConfig, setRecognitionConfig] =
    useState<RecognitionConfig | null>(null);
  const [preferredVoice, setPreferredVoice] = useState("");
  const [speechLanguage, setSpeechLanguage] = useState("");
  const [speech, setSpeech] = useState(false);
  const [theme, setTheme] = useState<ThemePreference>("system");
  const [sessionHistoryEnabled, setSessionHistoryEnabled] = useState(true);
  const [error, setError] = useState("");
  const [configError, setConfigError] = useState("");

  useEffect(() => {
    let active = true;
    void Promise.allSettled([
      api<UserSettings>("/settings"),
      api<RecognitionConfig>("/recognition/config"),
    ]).then(([settingsResult, configResult]) => {
      if (!active) return;
      if (settingsResult.status === "fulfilled") {
        const settings = settingsResult.value;
        setDisplayName(settings.display_name || user?.display_name || "");
        setLanguage(settings.recognition_language || "");
        setPreferredVoice(settings.preferred_voice || "");
        setSpeechLanguage(settings.speech_language || "");
        setSpeech(Boolean(settings.speech_enabled));
        setTheme(
          settings.theme === "dark" || settings.theme === "light"
            ? settings.theme
            : "system",
        );
        setSessionHistoryEnabled(
          typeof settings.session_history_enabled === "boolean"
            ? settings.session_history_enabled
            : true,
        );
      } else setError((settingsResult.reason as Error).message);
      if (configResult.status === "fulfilled") {
        const config = configResult.value;
        const actualLanguage = config.language.trim().toUpperCase();
        setRecognitionConfig(config);
        setConfiguredLanguage(actualLanguage || null);
        setLanguage(actualLanguage);
      } else
        setConfigError(
          "Recognition configuration could not be loaded. The configured language, labels, and model availability cannot be verified. No alternate language is offered.",
        );
    });
    return () => {
      active = false;
    };
  }, [user?.display_name]);

  useEffect(() => {
    applyThemePreference(theme);
    const media =
      typeof window.matchMedia === "function"
        ? window.matchMedia("(prefers-color-scheme: dark)")
        : null;
    const onChange = () => {
      if (theme === "system") applyThemePreference("system");
    };
    media?.addEventListener?.("change", onChange);
    return () => media?.removeEventListener?.("change", onChange);
  }, [theme]);

  const save = async () => {
    setError("");
    try {
      const payload: Partial<UserSettings> & {
        display_name: string;
        preferred_voice: string | null;
        speech_language: string | null;
        speech_enabled: boolean;
        theme: ThemePreference;
        session_history_enabled: boolean;
      } = {
        display_name: displayName,
        preferred_voice: preferredVoice || null,
        speech_language: speechLanguage.trim() || null,
        speech_enabled: speech,
        theme,
        session_history_enabled: sessionHistoryEnabled,
      };
      // Do not send a guessed or alternate language when deployment config is unavailable.
      if (configuredLanguage) payload.recognition_language = configuredLanguage;
      await api("/settings", {
        method: "PATCH",
        body: JSON.stringify(payload),
      });
      showToast("Preferences saved.");
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const deleteAccount = async () => {
    if (
      !window.confirm(
        "Delete your account and saved sessions permanently? This cannot be undone.",
      )
    )
      return;
    try {
      await api("/settings/account", { method: "DELETE" });
      clearAuth();
      navigate("/");
    } catch (e) {
      setError((e as Error).message);
    }
  };

  return (
    <>
      <PageTitle
        eyebrow="Preferences"
        title="Settings"
        detail="Keep your account and recognition preferences under your control."
      />
      {error && <Notice tone="error">{error}</Notice>}
      {configError && (
        <div style={{ marginTop: 18 }}>
          <Notice tone="error">{configError}</Notice>
        </div>
      )}
      <div className="grid grid-2">
        <div className="card">
          <h2>Recognition</h2>
          <p className="muted" style={{ lineHeight: 1.6 }}>
            {recognitionConfig
              ? `This deployment is configured for ${configuredLanguage || "an unspecified language"} only. Another language or model is not configured here.`
              : "The deployment language is not available to this page yet, so no language choice is being assumed."}
          </p>
          {recognitionConfig && (
            <div className="configured-summary" aria-live="polite">
              <div>
                <span className="mono">LANGUAGE</span>
                <strong>{configuredLanguage}</strong>
              </div>
              <div>
                <span className="mono">MODEL</span>
                <strong>
                  {recognitionConfig.model_available
                    ? "Trained model available"
                    : "No trained model available"}
                </strong>
              </div>
              <div>
                <span className="mono">LABELS</span>
                <strong>
                  {recognitionConfig.vocabulary.length
                    ? `${recognitionConfig.vocabulary.length} configured`
                    : "None configured"}
                </strong>
              </div>
            </div>
          )}
          <div className="settings-list">
            <div className="setting-row">
              <div>
                <strong>Display name</strong>
                <p className="muted">Shown only in your workspace.</p>
              </div>
              <input
                style={{
                  maxWidth: 220,
                  padding: 10,
                  border: "1px solid #ccc",
                  borderRadius: 6,
                }}
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                aria-label="Display name"
              />
            </div>
            <div className="setting-row">
              <div>
                <strong>Recognition language</strong>
                <p className="muted">
                  Only the backend-configured vocabulary can be used.
                </p>
              </div>
              <select
                value={configuredLanguage || ""}
                onChange={(e) => setLanguage(e.target.value)}
                disabled={!configuredLanguage}
                aria-label="Recognition language"
              >
                {configuredLanguage ? (
                  <option value={configuredLanguage}>
                    {configuredLanguage} · configured vocabulary
                  </option>
                ) : (
                  <option value="">Configured language unavailable</option>
                )}
              </select>
            </div>
          </div>
        </div>
        <div className="card">
          <h2>Speech & display</h2>
          <div className="settings-list">
            <div className="setting-row">
              <div>
                <strong>Preferred voice</strong>
                <p className="muted">Optional backend voice identifier.</p>
              </div>
              <input
                value={preferredVoice}
                onChange={(e) => setPreferredVoice(e.target.value)}
                aria-label="Preferred voice"
                placeholder="Default voice"
                style={{
                  maxWidth: 220,
                  padding: 10,
                  border: "1px solid #ccc",
                  borderRadius: 6,
                }}
              />
            </div>
            <div className="setting-row">
              <div>
                <strong>Speech language / locale</strong>
                <p className="muted">
                  Optional Cartesia code such as en or en-GB. Native accent
                  depends on the selected voice.
                </p>
              </div>
              <input
                value={speechLanguage}
                onChange={(e) => setSpeechLanguage(e.target.value)}
                aria-label="Speech language or locale"
                placeholder="Model default"
                style={{
                  maxWidth: 220,
                  padding: 10,
                  border: "1px solid #ccc",
                  borderRadius: 6,
                }}
              />
            </div>
            <div className="setting-row">
              <div>
                <strong>Speech enabled</strong>
                <p className="muted">TTS runs only after explicit Speak.</p>
              </div>
              <button
                className={`toggle ${speech ? "on" : ""}`}
                onClick={() => setSpeech(!speech)}
                aria-pressed={speech}
                aria-label="Toggle speech"
              >
                {" "}
              </button>
            </div>
            <div className="setting-row">
              <div>
                <strong>Theme</strong>
                <p className="muted">
                  Applied immediately; System follows your device preference.
                </p>
              </div>
              <select
                value={theme}
                onChange={(e) => setTheme(e.target.value as ThemePreference)}
                aria-label="Theme"
              >
                <option value="system">System</option>
                <option value="light">Light</option>
                <option value="dark">Dark</option>
              </select>
            </div>
          </div>
        </div>
        <section
          className="card privacy-card"
          aria-labelledby="privacy-heading"
        >
          <h2 id="privacy-heading">Privacy, in plain language</h2>
          <p className="muted">
            Choose whether new reviewed sessions may be saved. Disabling this
            setting does not delete older saved sessions.
          </p>
          <div className="setting-row">
            <div>
              <strong>Allow saving session history</strong>
              <p className="muted">
                When off, new sessions are not saved. Older saved sessions
                remain available and can still be deleted individually.
              </p>
            </div>
            <button
              type="button"
              className={`toggle ${sessionHistoryEnabled ? "on" : ""}`}
              onClick={() => setSessionHistoryEnabled((enabled) => !enabled)}
              aria-pressed={sessionHistoryEnabled}
              aria-label="Allow saving session history"
            />
          </div>
          <ul className="privacy-list">
            <li>
              <strong>Camera is opt-in.</strong> Nothing starts until you choose
              Start camera, and camera frames remain in your browser.
            </li>
            <li>
              <strong>Recognition receives landmarks only.</strong> The browser
              extracts compact landmark features; raw camera frames are not sent
              to recognition.
            </li>
            <li>
              <strong>Sessions are explicit.</strong> Session metadata is saved
              only when you choose Save session, and raw camera video or audio
              is not persisted by default.
            </li>
            <li>
              <strong>Providers see reviewed input.</strong> Refinement
              providers receive only the user-confirmed sequence. Speech
              providers receive only the reviewed text you request to speak.
            </li>
          </ul>
        </section>
      </div>
      <div style={{ display: "flex", gap: 10, marginTop: 18 }}>
        <Button onClick={save}>Save preferences</Button>
        <Button
          variant="secondary"
          onClick={() => logout().then(() => navigate("/login"))}
        >
          Log out
        </Button>
      </div>
      <div className="card" style={{ marginTop: 35, borderColor: "#bbb" }}>
        <h2>Account</h2>
        <p className="muted">
          Deleting your account removes saved sessions and preferences. This
          cannot be undone.
        </p>
        <Button variant="danger" onClick={deleteAccount}>
          Delete account
        </Button>
      </div>
    </>
  );
}
