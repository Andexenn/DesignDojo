import { act, fireEvent, render, screen } from "@testing-library/react";
import type { ComponentProps } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ChatComposer } from "./ChatComposer";

/** Minimal stand-in for the browser SpeechRecognition object. */
class FakeRecognition {
  static last: FakeRecognition | null = null;

  lang = "";
  continuous = false;
  interimResults = false;
  maxAlternatives = 1;
  started = false;
  onstart: (() => void) | null = null;
  onend: (() => void) | null = null;
  onerror: ((event: { error: string }) => void) | null = null;
  onresult: ((event: unknown) => void) | null = null;
  abort = vi.fn(() => {
    this.started = false;
  });

  constructor() {
    FakeRecognition.last = this;
  }

  start() {
    this.started = true;
    this.onstart?.();
  }

  stop() {
    this.started = false;
    this.onend?.();
  }

  emit(transcript: string, isFinal: boolean) {
    this.onresult?.({
      resultIndex: 0,
      results: { length: 1, 0: { isFinal, length: 1, 0: { transcript } } },
    });
  }
}

function renderComposer(overrides: Partial<ComponentProps<typeof ChatComposer>> = {}) {
  const props: ComponentProps<typeof ChatComposer> = {
    value: "",
    onChange: vi.fn(),
    onSend: vi.fn(),
    disabled: false,
    busy: false,
    queued: [],
    onRemoveQueued: vi.fn(),
    stage: "DEEP_DIVE",
    needsProvisionalConfirm: false,
    ...overrides,
  };
  render(<ChatComposer {...props} />);
  return props;
}

function installSpeechApi() {
  (window as unknown as { SpeechRecognition?: unknown }).SpeechRecognition = FakeRecognition;
}

function uninstallSpeechApi() {
  delete (window as unknown as { SpeechRecognition?: unknown }).SpeechRecognition;
  delete (window as unknown as { webkitSpeechRecognition?: unknown }).webkitSpeechRecognition;
  FakeRecognition.last = null;
}

describe("ChatComposer dictation", () => {
  afterEach(uninstallSpeechApi);

  it("hides the mic where the browser has no speech API", () => {
    uninstallSpeechApi();
    renderComposer();

    expect(screen.queryByRole("button", { name: /dictation/i })).not.toBeInTheDocument();
  });

  it("starts and stops browser dictation from the mic button", () => {
    installSpeechApi();
    renderComposer();

    const mic = screen.getByRole("button", { name: /start dictation/i });
    fireEvent.click(mic);

    expect(FakeRecognition.last?.started).toBe(true);
    expect(mic).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: /stop dictation/i })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /stop dictation/i }));
    expect(FakeRecognition.last?.started).toBe(false);
  });

  it("appends a final transcript to the existing draft", () => {
    installSpeechApi();
    const props = renderComposer({ value: "Design a URL shortener" });

    fireEvent.click(screen.getByRole("button", { name: /start dictation/i }));
    act(() => {
      FakeRecognition.last?.emit("read heavy with 10x writes", true);
    });

    expect(props.onChange).toHaveBeenCalledWith(
      "Design a URL shortener read heavy with 10x writes"
    );
  });

  it("shows interim words without touching the draft", () => {
    installSpeechApi();
    const props = renderComposer();

    fireEvent.click(screen.getByRole("button", { name: /start dictation/i }));
    act(() => {
      FakeRecognition.last?.emit("we need", false);
    });

    expect(screen.getByText("we need")).toBeInTheDocument();
    expect(props.onChange).not.toHaveBeenCalled();
  });

  it("surfaces a blocked-microphone error and stops listening", () => {
    installSpeechApi();
    renderComposer();

    fireEvent.click(screen.getByRole("button", { name: /start dictation/i }));
    act(() => {
      FakeRecognition.last?.onerror?.({ error: "not-allowed" });
    });

    expect(screen.getByRole("alert")).toHaveTextContent(/microphone access was blocked/i);
    expect(screen.getByRole("button", { name: /start dictation/i })).toBeInTheDocument();
  });

  it("stops the microphone when the turn is sent", () => {
    installSpeechApi();
    const props = renderComposer({ value: "Scale to 10x" });

    fireEvent.click(screen.getByRole("button", { name: /start dictation/i }));
    const recognition = FakeRecognition.last;
    fireEvent.click(screen.getByRole("button", { name: /send message/i }));

    expect(recognition?.started).toBe(false);
    expect(props.onSend).toHaveBeenCalledTimes(1);
  });
});
