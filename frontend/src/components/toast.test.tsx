import { act, fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { showToast, ToastViewport } from "./toast";

describe("ToastViewport", () => {
  it("announces and lets the user dismiss a success message", () => {
    render(<ToastViewport />);

    act(() => showToast("Preferences saved."));

    expect(screen.getByRole("status")).toHaveTextContent("Preferences saved.");
    fireEvent.click(screen.getByRole("button", { name: "Dismiss notification" }));
    expect(screen.queryByText("Preferences saved.")).not.toBeInTheDocument();
  });

  it("announces errors as alerts", () => {
    render(<ToastViewport />);

    act(() => showToast("The action failed.", "error"));

    expect(screen.getByRole("alert")).toHaveTextContent("The action failed.");
  });
});
