import { fireEvent, render, screen } from "@testing-library/react";
import type { ComponentProps } from "react";
import { describe, expect, it, vi } from "vitest";

import { ChatComposer } from "./ChatComposer";

function renderComposer(overrides: Partial<ComponentProps<typeof ChatComposer>> = {}) {
  const props: ComponentProps<typeof ChatComposer> = {
    value: "Follow up on storage",
    onChange: vi.fn(),
    onSend: vi.fn(),
    disabled: false,
    busy: true,
    queued: [],
    onRemoveQueued: vi.fn(),
    stage: "CLARIFYING",
    needsProvisionalConfirm: false,
    ...overrides,
  };
  render(<ChatComposer {...props} />);
  return props;
}

describe("ChatComposer queueing", () => {
  it("keeps writing enabled and queues a follow-up while a turn is in flight", () => {
    const props = renderComposer();

    const textarea = screen.getByRole("textbox", { name: /queue a follow-up/i });
    expect(textarea).not.toBeDisabled();

    fireEvent.click(screen.getByRole("button", { name: /queue question/i }));
    expect(props.onSend).toHaveBeenCalledTimes(1);
  });

  it("shows queued questions and lets the candidate remove one", () => {
    const onRemoveQueued = vi.fn();
    renderComposer({
      queued: ["First follow-up", "Second follow-up"],
      onRemoveQueued,
    });

    expect(screen.getByText("First follow-up")).toBeInTheDocument();
    fireEvent.click(
      screen.getByRole("button", { name: /remove queued question: first follow-up/i })
    );
    expect(onRemoveQueued).toHaveBeenCalledWith(0);
  });

  it("disables stage actions while the panel is answering", () => {
    renderComposer();

    expect(screen.getByTitle("Stage controls")).toBeDisabled();
  });

  it("switches back to a normal send button when idle", () => {
    renderComposer({ busy: false });

    const textarea = screen.getByRole("textbox", { name: "Message" });
    expect(textarea).not.toBeDisabled();
    expect(screen.getByRole("button", { name: /send message/i })).toBeEnabled();
  });
});
