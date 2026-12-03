import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { AuthProvider } from "../context/AuthContext";
import { AppShell } from "./AppShell";

const originalFetch = globalThis.fetch;
const jsonResponse = (payload: unknown, status = 200) =>
  new Response(JSON.stringify(payload), {
    status,
    headers: { "Content-Type": "application/json" },
  });

function renderShell() {
  return render(
    <MemoryRouter initialEntries={["/app"]}>
      <AuthProvider>
        <Routes>
          <Route path="/app" element={<AppShell />}>
            <Route index element={<div>Dashboard area</div>} />
          </Route>
          <Route path="/settings" element={<div>Settings page</div>} />
          <Route path="/login" element={<div>Login page</div>} />
        </Routes>
      </AuthProvider>
    </MemoryRouter>,
  );
}

describe("dashboard profile menu", () => {
  beforeEach(() => {
    globalThis.fetch = vi.fn((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/auth/me"))
        return Promise.resolve(
          jsonResponse({
            id: "u1",
            email: "ada@example.com",
            display_name: "Ada",
          }),
        );
      if (url.endsWith("/settings"))
        return Promise.resolve(jsonResponse({ theme: "light" }));
      if (url.endsWith("/auth/csrf"))
        return Promise.resolve(jsonResponse({ csrf_token: "test-csrf" }));
      if (url.endsWith("/auth/logout"))
        return Promise.resolve(jsonResponse({ logged_out: true }));
      return Promise.resolve(
        jsonResponse({ detail: "Unexpected request" }, 404),
      );
    }) as typeof fetch;
  });

  afterEach(() => {
    globalThis.fetch = originalFetch;
    vi.restoreAllMocks();
  });

  it("opens with the signed-in profile, closes on Escape, and opens settings", async () => {
    renderShell();
    const trigger = await screen.findByRole("button", {
      name: "Profile options for Ada",
    });
    fireEvent.click(trigger);
    expect(
      screen.getByRole("link", { name: /account settings/i }),
    ).toBeVisible();
    expect(screen.getByLabelText("Profile menu")).not.toHaveAttribute("hidden");

    fireEvent.keyDown(document, { key: "Escape" });
    expect(screen.getByLabelText("Profile menu")).toHaveAttribute("hidden");
    expect(trigger).toHaveFocus();

    fireEvent.click(trigger);
    fireEvent.click(screen.getByRole("link", { name: /account settings/i }));
    expect(await screen.findByText("Settings page")).toBeInTheDocument();
  });

  it("closes on outside press and logs out from the profile menu", async () => {
    renderShell();
    const trigger = await screen.findByRole("button", {
      name: "Profile options for Ada",
    });
    fireEvent.click(trigger);
    fireEvent.pointerDown(document.body);
    expect(screen.getByLabelText("Profile menu")).toHaveAttribute("hidden");

    fireEvent.click(trigger);
    fireEvent.click(screen.getByRole("button", { name: "Log out" }));
    expect(await screen.findByText("Login page")).toBeInTheDocument();
    await waitFor(() => {
      const calls = (globalThis.fetch as unknown as ReturnType<typeof vi.fn>)
        .mock.calls;
      expect(
        calls.some(
          ([input, init]) =>
            String(input).endsWith("/auth/logout") && init?.method === "POST",
        ),
      ).toBe(true);
    });
  });
});
