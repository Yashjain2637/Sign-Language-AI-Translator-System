import { NavLink, Outlet, useNavigate } from "react-router-dom";
import {
  BarChart3,
  Camera,
  ChevronDown,
  Clock3,
  LogOut,
  Menu,
  Settings,
  ShieldCheck,
  X,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Brand } from "./ui";
import { useAuth } from "../context/AuthContext";
import { api, type UserSettings } from "../lib/api";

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
const links = [
  { to: "/app", label: "Overview", icon: BarChart3 },
  { to: "/recognize", label: "Recognize", icon: Camera },
  { to: "/history", label: "History", icon: Clock3 },
  { to: "/settings", label: "Settings", icon: Settings },
  { to: "/status", label: "System status", icon: ShieldCheck },
];
export function AppShell() {
  const { user, logout } = useAuth();
  const [open, setOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const navigate = useNavigate();
  const themePreference = useRef<ThemePreference>("system");
  const profileRef = useRef<HTMLDivElement>(null);
  const profileTriggerRef = useRef<HTMLButtonElement>(null);
  const displayName = user?.display_name || "Signed-in user";

  useEffect(() => {
    const media =
      typeof window.matchMedia === "function"
        ? window.matchMedia("(prefers-color-scheme: dark)")
        : null;
    const sync = () => applyThemePreference(themePreference.current);
    sync();
    const onChange = () => {
      if (themePreference.current === "system") sync();
    };
    const closeOnOutsidePress = (event: PointerEvent) => {
      if (!profileRef.current?.contains(event.target as Node)) {
        setProfileOpen(false);
      }
    };
    const closeOnEscape = (event: KeyboardEvent) => {
      if (
        event.key === "Escape" &&
        profileTriggerRef.current?.getAttribute("aria-expanded") === "true"
      ) {
        setProfileOpen(false);
        profileTriggerRef.current?.focus();
      }
    };
    media?.addEventListener?.("change", onChange);
    document.addEventListener("pointerdown", closeOnOutsidePress);
    document.addEventListener("keydown", closeOnEscape);
    void api<UserSettings>("/settings")
      .then((settings) => {
        themePreference.current =
          settings.theme === "dark" || settings.theme === "light"
            ? settings.theme
            : "system";
        sync();
      })
      .catch(() => {
        /* Settings reports failures; retain system default. */
      });
    return () => {
      media?.removeEventListener?.("change", onChange);
      document.removeEventListener("pointerdown", closeOnOutsidePress);
      document.removeEventListener("keydown", closeOnEscape);
    };
  }, []);

  const signOut = async () => {
    await logout();
    navigate("/login");
  };

  return (
    <div className="app-shell">
      <aside className={`sidebar ${open ? "sidebar-open" : ""}`}>
        <div className="sidebar-top">
          <Brand compact />
          <button
            className="icon-button mobile-only"
            onClick={() => setOpen(false)}
            aria-label="Close navigation"
          >
            <X size={20} />
          </button>
        </div>
        <nav aria-label="Application navigation" onClick={() => setOpen(false)}>
          {links.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              className={({ isActive }) =>
                `nav-link ${isActive ? "active" : ""}`
              }
            >
              <Icon size={18} />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="profile" ref={profileRef}>
            <button
              ref={profileTriggerRef}
              type="button"
              className="profile-trigger"
              aria-label={`Profile options for ${displayName}`}
              aria-expanded={profileOpen}
              aria-controls="profile-menu"
              onClick={() => setProfileOpen((value) => !value)}
            >
              <span className="avatar" aria-hidden="true">
                {(user?.display_name || user?.email || "S")
                  .slice(0, 1)
                  .toUpperCase()}
              </span>
              <span className="profile-copy">
                <strong>{displayName}</strong>
                <span>{user?.email || "Account"}</span>
              </span>
              <ChevronDown
                size={16}
                className={`profile-chevron ${profileOpen ? "is-open" : ""}`}
                aria-hidden="true"
              />
            </button>
            <div
              id="profile-menu"
              className="profile-menu"
              aria-label="Profile menu"
              hidden={!profileOpen}
            >
              <div className="profile-menu-heading">
                <strong>{displayName}</strong>
                <span>{user?.email || "Signed-in account"}</span>
              </div>
              <NavLink
                to="/settings"
                className="profile-menu-link"
                onClick={() => setProfileOpen(false)}
              >
                <Settings size={16} aria-hidden="true" />
                Account settings
              </NavLink>
              <button
                type="button"
                className="profile-menu-link"
                onClick={() => {
                  setProfileOpen(false);
                  void signOut();
                }}
              >
                <LogOut size={16} aria-hidden="true" />
                Log out
              </button>
            </div>
          </div>
        </div>
      </aside>
      <div className="shell-main">
        <header className="mobile-header">
          <button
            className="icon-button"
            onClick={() => setOpen(true)}
            aria-label="Open navigation"
          >
            <Menu size={21} />
          </button>
          <Brand compact />
        </header>
        {open && (
          <button
            className="sidebar-scrim"
            onClick={() => setOpen(false)}
            aria-label="Close navigation overlay"
          />
        )}
        <main className="app-content">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
