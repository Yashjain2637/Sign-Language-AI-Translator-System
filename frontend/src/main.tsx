import React from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import "./index.css";
import "./styles-extra.css";
import "./visual-refresh.css";
import "./sr.css";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { AppShell } from "./components/AppShell";
import { ErrorBoundary } from "./components/ErrorBoundary";
import { ToastViewport } from "./components/toast";
import { Landing } from "./pages/Landing";
import { Documentation } from "./pages/Documentation";
import { AuthPage } from "./pages/AuthPage";
import { Dashboard } from "./pages/Dashboard";
import { Recognize } from "./pages/Recognize";
import { History } from "./pages/History";
import { Settings } from "./pages/Settings";
import { Status } from "./pages/Status";
function Protected() {
  const { user, loading } = useAuth();
  if (loading)
    return <div className="loading-screen">Checking your session…</div>;
  return user ? <AppShell /> : <Navigate to="/login" replace />;
}
function App() {
  return (
    <AuthProvider>
      <Routes>
        <Route path="/" element={<Landing />} />
        <Route path="/docs" element={<Documentation />} />
        <Route path="/register" element={<AuthPage mode="register" />} />
        <Route path="/login" element={<AuthPage mode="login" />} />
        <Route element={<Protected />}>
          <Route path="/app" element={<Dashboard />} />
          <Route path="/recognize" element={<Recognize />} />
          <Route path="/history" element={<History />} />
          <Route path="/settings" element={<Settings />} />
        <Route path="/status" element={<Status />} />
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
      <ToastViewport />
    </AuthProvider>
  );
}
createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <ErrorBoundary>
      <BrowserRouter>
        <App />
      </BrowserRouter>
    </ErrorBoundary>
  </React.StrictMode>,
);
