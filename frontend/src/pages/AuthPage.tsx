import { FormEvent, useMemo, useState } from "react";
import { Eye, EyeOff } from "lucide-react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { Brand, Button, Notice } from "../components/ui";
import { useAuth } from "../context/AuthContext";
export function AuthPage({ mode }: { mode: "login" | "register" }) {
  const isRegister = mode === "register";
  const { login, register } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [confirm, setConfirm] = useState("");
  const [show, setShow] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const strength = useMemo(
    () =>
      password.length >= 16
        ? "Strong passphrase"
        : password.length >= 12
          ? "Meets the 12-character minimum"
          : `Use at least 12 characters (${password.length}/12)`,
    [password],
  );
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    if (!email.includes("@")) return setError("Enter a valid email address.");
    if (isRegister && password.length < 12)
      return setError("Use at least 12 characters for your password.");
    if (isRegister && password !== confirm)
      return setError("Passwords do not match.");
    setBusy(true);
    try {
      if (isRegister) await register(email, password, displayName, confirm);
      else await login(email, password);
      navigate((location.state as { from?: string })?.from || "/app");
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="auth-page">
      <aside className="auth-aside">
        <Brand />
        <div className="auth-quote">
          A sign observed.
          <br />
          <span>A sentence reviewed by you.</span>
        </div>
        <p className="auth-meta">
          SignAI supports a limited vocabulary. It keeps camera capture explicit
          and makes unavailable capabilities visible.
        </p>
      </aside>
      <main className="auth-form-side">
        <div className="form-card">
          <h1>{isRegister ? "Create your account" : "Welcome back"}</h1>
          <p className="sub">
            {isRegister
              ? "Start with a careful, private recognition workspace."
              : "Sign in to continue to your recognition workspace."}
          </p>
          {error && (
            <div style={{ marginBottom: 18 }}>
              <Notice tone="error">{error}</Notice>
            </div>
          )}
          <form className="form-stack" onSubmit={submit}>
            {isRegister && (
              <div className="field">
                <label htmlFor="displayName">
                  Display name <span className="muted">(optional)</span>
                </label>
                <input
                  id="displayName"
                  value={displayName}
                  onChange={(e) => setDisplayName(e.target.value)}
                  autoComplete="name"
                />
              </div>
            )}
            <div className="field">
              <label htmlFor="email">Email address</label>
              <input
                id="email"
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                autoComplete="email"
                required
              />
            </div>
            <div className="field">
              <label htmlFor="password">Password</label>
              <div className="password-wrap">
                <input
                  id="password"
                  type={show ? "text" : "password"}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  autoComplete={
                    isRegister ? "new-password" : "current-password"
                  }
                  minLength={isRegister ? 12 : undefined}
                  required
                />
                <button
                  type="button"
                  onClick={() => setShow(!show)}
                  aria-label={show ? "Hide password" : "Show password"}
                >
                  {show ? <EyeOff size={17} /> : <Eye size={17} />}
                </button>
              </div>
              {isRegister && <small>{strength}</small>}
            </div>
            {isRegister && (
              <div className="field">
                <label htmlFor="confirm">Confirm password</label>
                <input
                  id="confirm"
                  type={show ? "text" : "password"}
                  value={confirm}
                  onChange={(e) => setConfirm(e.target.value)}
                  autoComplete="new-password"
                  minLength={12}
                  required
                />
              </div>
            )}
            <Button type="submit" loading={busy}>
              {isRegister ? "Create account" : "Sign in"}
            </Button>
          </form>
          <p className="form-footer">
            {isRegister ? "Already have an account? " : "Need an account? "}
            <Link className="link" to={isRegister ? "/login" : "/register"}>
              {isRegister ? "Sign in" : "Register"}
            </Link>
          </p>
        </div>
      </main>
    </div>
  );
}
