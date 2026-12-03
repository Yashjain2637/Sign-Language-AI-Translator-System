import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi, beforeEach, afterEach } from "vitest";
import { AuthProvider, useAuth } from "./AuthContext";

function Harness() {
  const { user, loading, login } = useAuth();
  return (
    <div>
      {loading ? "loading" : user?.email || "signed out"}
      <button
        onClick={() => void login("person@example.com", "a secure password")}
      >
        login
      </button>
    </div>
  );
}

describe("authentication contract", () => {
  const originalFetch = globalThis.fetch;
  beforeEach(() => {
    globalThis.fetch = vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/auth/me"))
        return Promise.resolve(new Response("", { status: 401 }));
      if (url.endsWith("/auth/csrf"))
        return Promise.resolve(
          new Response(JSON.stringify({ csrf_token: "anonymous-token" }), {
            status: 200,
            headers: { "Content-Type": "application/json" },
          }),
        );
      if (url.endsWith("/auth/login"))
        return Promise.resolve(
          new Response(
            JSON.stringify({ user: { id: "u1", email: "person@example.com" } }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      throw new Error(`unexpected request ${url} ${init?.method || "GET"}`);
    }) as typeof fetch;
  });
  afterEach(() => {
    globalThis.fetch = originalFetch;
    vi.restoreAllMocks();
  });

  it("fetches anonymous CSRF and unwraps the login user while including cookies", async () => {
    render(
      <AuthProvider>
        <Harness />
      </AuthProvider>,
    );
    await waitFor(() =>
      expect(screen.getByText("signed out")).toBeInTheDocument(),
    );
    fireEvent.click(screen.getByRole("button", { name: "login" }));
    await waitFor(() =>
      expect(screen.getByText("person@example.com")).toBeInTheDocument(),
    );
    const calls = (globalThis.fetch as unknown as ReturnType<typeof vi.fn>).mock
      .calls;
    const loginCall = calls.find(([input]) =>
      String(input).endsWith("/auth/login"),
    );
    expect(loginCall?.[1]).toMatchObject({
      credentials: "include",
      method: "POST",
    });
    expect(new Headers(loginCall?.[1]?.headers).get("X-CSRF-Token")).toBe(
      "anonymous-token",
    );
  });
});
