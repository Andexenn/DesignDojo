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

  it("anchors the stage menu to the 3-dot trigger instead of the composer", () => {
    renderComposer({ busy: false, value: "" });

    fireEvent.click(screen.getByTitle("Stage controls"));

    const trigger = screen.getByTitle("Stage controls");
    const menu = screen.getByRole("menu", { name: /stage controls/i });
    const anchor = trigger.parentElement;

    // The menu must live inside the trigger's own positioned wrapper so it opens
    // right above the icon. Anchoring it to the composer pushed it ~60px away.
    expect(anchor).not.toBeNull();
    expect(anchor).toHaveClass("relative");
    expect(anchor).toContainElement(menu);
    expect(menu).toHaveClass("absolute", "bottom-full", "right-0");
    expect(trigger).toHaveAttribute("aria-expanded", "true");
    expect(trigger).toHaveAttribute("aria-haspopup", "menu");
  });

  it("runs the advance-stage action from the 3-dot menu and closes it", () => {
    const onSend = vi.fn();
    renderComposer({ busy: false, value: "", onSend });

    fireEvent.click(screen.getByTitle("Stage controls"));
    fireEvent.click(screen.getByRole("menuitem", { name: /advance stage/i }));

    expect(onSend).toHaveBeenCalledWith("", "advance_stage");
    expect(screen.queryByRole("menu", { name: /stage controls/i })).not.toBeInTheDocument();
  });

  it("requests a wrap-up from the 3-dot menu", () => {
    const onSend = vi.fn();
    renderComposer({ busy: false, value: "", onSend, stage: "DEEP_DIVE" });

    fireEvent.click(screen.getByTitle("Stage controls"));
    fireEvent.click(screen.getByRole("menuitem", { name: /request wrap-up/i }));

    expect(onSend).toHaveBeenCalledWith("", "request_wrap_up");
  });

  it("hides the 3-dot menu entirely in the wrap-up stage", () => {
    renderComposer({ busy: false, value: "", stage: "WRAP_UP" });

    expect(screen.queryByTitle("Stage controls")).not.toBeInTheDocument();
  });

  it("dismisses the stage menu on Escape and on an outside click", () => {
    renderComposer({ busy: false, value: "" });

    fireEvent.click(screen.getByTitle("Stage controls"));
    expect(screen.getByRole("menu", { name: /stage controls/i })).toBeInTheDocument();
    fireEvent.keyDown(document, { key: "Escape" });
    expect(screen.queryByRole("menu", { name: /stage controls/i })).not.toBeInTheDocument();

    fireEvent.click(screen.getByTitle("Stage controls"));
    fireEvent.mouseDown(document.body);
    expect(screen.queryByRole("menu", { name: /stage controls/i })).not.toBeInTheDocument();
  });

  it("switches back to a normal send button when idle", () => {
    renderComposer({ busy: false });

    const textarea = screen.getByRole("textbox", { name: "Message" });
    expect(textarea).not.toBeDisabled();
    expect(screen.getByRole("button", { name: /send message/i })).toBeEnabled();
  });

  it("suggests slash commands and composes a prompt instead of sending the raw command", () => {
    const onChange = vi.fn();
    const onSend = vi.fn();
    renderComposer({ value: "/est", onChange, onSend, busy: false });

    expect(screen.getByRole("listbox", { name: /slash commands/i })).toBeInTheDocument();
    expect(screen.getByText("/estimate")).toBeInTheDocument();
    expect(screen.queryByRole("option", { name: /\/wrap-up/i })).not.toBeInTheDocument();

    fireEvent.keyDown(screen.getByRole("textbox", { name: "Message" }), {
      key: "Enter",
    });

    expect(onChange).toHaveBeenCalledWith(
      "Estimate peak QPS, storage and bandwidth for this design: "
    );
    expect(onSend).not.toHaveBeenCalled();
  });

  it("runs the wrap-up action when its command is selected", () => {
    const onSend = vi.fn();
    renderComposer({ value: "/wrap", onSend, busy: false });

    fireEvent.mouseDown(screen.getByRole("option", { name: /\/wrap-up/i }));

    expect(onSend).toHaveBeenCalledWith("", "request_wrap_up");
  });

  it("sends on Enter and inserts a newline on Shift+Enter", () => {
    const onSend = vi.fn();
    renderComposer({ value: "Ready to answer", onSend, busy: false });
    const textarea = screen.getByRole("textbox", { name: "Message" });

    fireEvent.keyDown(textarea, { key: "Enter", shiftKey: true });
    expect(onSend).not.toHaveBeenCalled();

    fireEvent.keyDown(textarea, { key: "Enter" });
    expect(onSend).toHaveBeenCalledTimes(1);
  });

  it("shows the remaining session budget and keyboard hints", () => {
    renderComposer({
      busy: false,
      contextTokens: 12300,
      sessionTokensUsed: 25000,
      maxSessionTokens: 100000,
    });

    expect(screen.getByText("Session 25k/100k")).toBeInTheDocument();
    expect(screen.getByText(/12\.3k ctx/)).toBeInTheDocument();
    expect(screen.getByText(/Enter sends/)).toBeInTheDocument();
    expect(screen.getByText(/Shift\+Enter/)).toBeInTheDocument();
  });

  it("previews an attached image and lets the candidate remove it", () => {
    const onAttachmentChange = vi.fn();
    renderComposer({
      busy: false,
      attachment: {
        name: "whiteboard.png",
        media_type: "image/png",
        data_url: "data:image/png;base64,AAAA",
      },
      onAttachmentChange,
    });

    expect(screen.getByAltText("whiteboard.png")).toBeInTheDocument();
    fireEvent.click(
      screen.getByRole("button", { name: /remove attached image whiteboard.png/i })
    );
    expect(onAttachmentChange).toHaveBeenCalledWith(null);
  });

  it("opens the full-resolution preview from the attached image thumbnail", () => {
    const onPreviewAttachment = vi.fn();
    renderComposer({
      busy: false,
      attachment: {
        name: "whiteboard.png",
        media_type: "image/png",
        data_url: "data:image/png;base64,AAAA",
        size_bytes: 1_536,
      },
      onPreviewAttachment,
    });

    // The thumbnail keeps its alt text so the existing preview assertion still holds.
    expect(screen.getByAltText("whiteboard.png")).toBeInTheDocument();
    expect(screen.getByText("image/png · 1.5 KB · attached for analysis")).toBeInTheDocument();

    fireEvent.click(
      screen.getByRole("button", { name: /preview attached image whiteboard.png/i })
    );

    expect(onPreviewAttachment).toHaveBeenCalledWith({
      src: "data:image/png;base64,AAAA",
      name: "whiteboard.png",
      media_type: "image/png",
      size_bytes: 1536,
    });
  });
});

describe("ChatComposer quick replies", () => {
  const SUGGESTIONS = ["Scope first, then scale", "Assume 100M requests per month"];

  it("sends a suggestion when its chip is clicked", () => {
    const props = renderComposer({ busy: false, value: "", suggestions: SUGGESTIONS });

    fireEvent.click(screen.getByRole("button", { name: /scope first, then scale/i }));

    expect(props.onSend).toHaveBeenCalledWith("Scope first, then scale");
  });

  it("hides chips while the panel is busy", () => {
    renderComposer({ busy: true, value: "", suggestions: SUGGESTIONS });

    expect(screen.queryByLabelText("Suggested replies")).not.toBeInTheDocument();
  });

  it("hides chips once the candidate starts typing", () => {
    renderComposer({ busy: false, value: "half-typed answer", suggestions: SUGGESTIONS });

    expect(screen.queryByLabelText("Suggested replies")).not.toBeInTheDocument();
  });

  it("renders no group when the engine offers no chips", () => {
    renderComposer({ busy: false, value: "", suggestions: [] });

    expect(screen.queryByLabelText("Suggested replies")).not.toBeInTheDocument();
  });
});
