import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor, within } from "@testing-library/react";
import { Status } from "./Status";

type Dependency = {
  configured: boolean;
  available: boolean;
  reason: string | null;
};

type ReadyPayload = {
  ready: boolean;
  database: Dependency;
  recognition: Dependency;
  llm: Dependency;
  tts: Dependency;
};

const dependency = (
  configured: boolean,
  available: boolean,
  reason: string | null = null,
): Dependency => ({ configured, available, reason });

const healthyReady: ReadyPayload = {
  ready: true,
  database: dependency(true, true),
  recognition: dependency(true, true),
  llm: dependency(true, true),
  tts: dependency(true, true),
};

const recognitionStatus = {
  available: true,
  model_loaded: true,
  model_version: "test-model",
  reason: null,
  vocabulary: [],
};

function row(label: string): HTMLElement {
  const element = screen.getByText(label).closest(".system-row");
  if (!element) throw new Error(`Missing status row: ${label}`);
  return element as HTMLElement;
}

function jsonResponse(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("Status health rendering", () => {
  beforeEach(() => {
    vi.stubGlobal(
      "fetch",
      vi.fn((input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith("/health/live")) {
          return Promise.resolve(jsonResponse(200, { status: "ok" }));
        }
        if (url.endsWith("/health/ready")) {
          return Promise.resolve(jsonResponse(200, healthyReady));
        }
        if (url.endsWith("/recognition/status")) {
          return Promise.resolve(jsonResponse(200, recognitionStatus));
        }
        return Promise.resolve(jsonResponse(404, { detail: "not found" }));
      }),
    );
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("shows configured-but-unavailable dependencies from an HTTP 503 detail and keeps liveness healthy", async () => {
    const notReady: ReadyPayload = {
      ready: false,
      database: dependency(true, false, "Database is unavailable"),
      recognition: dependency(true, false, "Recognition model is unavailable"),
      llm: dependency(true, false, "Groq provider timed out"),
      tts: dependency(false, false, "Cartesia is not configured"),
    };
    vi.mocked(fetch).mockImplementation((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/health/live")) {
        return Promise.resolve(jsonResponse(200, { status: "ok" }));
      }
      if (url.endsWith("/health/ready")) {
        return Promise.resolve(jsonResponse(503, { detail: notReady }));
      }
      return Promise.resolve(
        jsonResponse(200, { ...recognitionStatus, available: false }),
      );
    });

    render(<Status />);

    await waitFor(() =>
      expect(within(row("Backend API")).getByText("Ready")).toBeInTheDocument(),
    );
    expect(within(row("Backend readiness")).getByText("Unavailable")).toBeInTheDocument();
    expect(within(row("Database")).getByText("Unavailable")).toBeInTheDocument();
    expect(within(row("Database")).getByText("Database is unavailable")).toBeInTheDocument();
    expect(within(row("Recognition service")).getByText("Unavailable")).toBeInTheDocument();
    expect(within(row("Sentence refinement")).getByText("Unavailable")).toBeInTheDocument();
    expect(within(row("Text to speech")).getByText("Not configured")).toBeInTheDocument();
    expect(within(row("Text to speech")).getByText("Cartesia is not configured")).toBeInTheDocument();
  });

  it("shows every dependency as available for a healthy HTTP 200 readiness response", async () => {
    render(<Status />);

    await waitFor(() =>
      expect(within(row("Backend readiness")).getByText("Ready")).toBeInTheDocument(),
    );
    for (const label of [
      "Database",
      "Recognition service",
      "Sentence refinement",
      "Text to speech",
    ]) {
      expect(row(label).querySelector(".status-badge")).toHaveTextContent(
        "Available",
      );
    }
  });
});
