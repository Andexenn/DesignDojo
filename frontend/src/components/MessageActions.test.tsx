import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ComponentProps } from "react";
import { describe, expect, it, vi } from "vitest";

import { MessageActions } from "./MessageActions";

function renderActions(overrides: Partial<ComponentProps<typeof MessageActions>> = {}) {
  const props: ComponentProps<typeof MessageActions> = {
    markdown: "## Capacity\n\n`10k` QPS",
    canRegenerate: true,
    canViewTrace: true,
    onRegenerate: vi.fn(),
    onViewTrace: vi.fn(),
    ...overrides,
  };
  render(<MessageActions {...props} />);
  return props;
}

describe("MessageActions", () => {
  it("copies the message Markdown and shows a visible confirmation", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.assign(navigator, { clipboard: { writeText } });
    renderActions();

    fireEvent.click(screen.getByRole("button", { name: /copy message as markdown/i }));

    await waitFor(() =>
      expect(writeText).toHaveBeenCalledWith("## Capacity\n\n`10k` QPS")
    );
    expect(await screen.findByRole("button", { name: "Copied" })).toBeInTheDocument();
    expect(screen.getByText("Copied")).toBeInTheDocument();
  });

  it("invokes regenerate for the last answer", () => {
    const props = renderActions();

    fireEvent.click(screen.getByRole("button", { name: /regenerate last answer/i }));

    expect(props.onRegenerate).toHaveBeenCalledTimes(1);
  });

  it("opens the trace scoped to this turn", () => {
    const props = renderActions();

    fireEvent.click(screen.getByRole("button", { name: /view trace for this turn/i }));

    expect(props.onViewTrace).toHaveBeenCalledTimes(1);
  });

  it("invokes rewind when the answer is rewindable", () => {
    const props = renderActions({ canRewind: true, onRewind: vi.fn() });

    fireEvent.click(screen.getByRole("button", { name: /rewind to this turn/i }));

    expect(props.onRewind).toHaveBeenCalledTimes(1);
  });

  it("keeps every control keyboard reachable and hides optional actions when unavailable", () => {
    renderActions({ canRegenerate: false, canViewTrace: false });

    const copy = screen.getByRole("button", { name: /copy message as markdown/i });
    copy.focus();
    expect(copy).toHaveFocus();
    expect(screen.queryByRole("button", { name: /regenerate/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /trace/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /rewind/i })).not.toBeInTheDocument();
  });
});
