import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { ConversationSidebar } from "./ConversationSidebar";
import type { ProblemMeta, SessionSummaryItem } from "@/lib/types";

const problems: ProblemMeta[] = [];

function session(overrides: Partial<SessionSummaryItem>): SessionSummaryItem {
  return {
    session_id: "s-1",
    problem_id: "url-shortener",
    kata: "url-shortener",
    title: "URL Shortener",
    stage: "CLARIFYING",
    turn_count: 2,
    updated_at: "2026-12-05T10:00:00Z",
    completed: false,
    preview: "We expect 100M URLs",
    message_count: 3,
    pinned: false,
    ...overrides,
  };
}

function renderSidebar(sessions: SessionSummaryItem[], overrides = {}) {
  const props = {
    isOpen: true,
    onClose: vi.fn(),
    sessions,
    activeSessionId: null,
    problems,
    loadingSessionId: null,
    isRefreshing: false,
    onSelectSession: vi.fn(),
    onDeleteSession: vi.fn().mockResolvedValue(undefined),
    onRenameSession: vi.fn().mockResolvedValue(undefined),
    onTogglePin: vi.fn().mockResolvedValue(undefined),
    onNewConversation: vi.fn(),
    ...overrides,
  };
  render(<ConversationSidebar {...props} />);
  return props;
}

describe("ConversationSidebar", () => {
  it("searches by kata as well as title", () => {
    renderSidebar([
      session({ session_id: "s-1", title: "URL Shortener", kata: "url-shortener" }),
      session({
        session_id: "s-2",
        title: "Payment Ledger",
        kata: "payment-ledger",
        preview: "Money movement",
      }),
      session({ session_id: "s-3", title: "Chat Fanout", kata: "chat-fanout" }),
      session({ session_id: "s-4", title: "Rate Limiter", kata: "rate-limiter" }),
    ]);

    fireEvent.change(screen.getByPlaceholderText(/search title, kata/i), {
      target: { value: "payment-ledger" },
    });

    expect(screen.getByText("Payment Ledger")).toBeInTheDocument();
    expect(screen.queryByText("URL Shortener")).not.toBeInTheDocument();
    expect(screen.queryByText("Chat Fanout")).not.toBeInTheDocument();
  });

  it("renames a session and resets to the kata title when cleared", async () => {
    const props = renderSidebar([session({ title: "URL Shortener" })]);

    fireEvent.click(screen.getByRole("button", { name: /rename url shortener/i }));
    const input = screen.getByRole("textbox", { name: /rename url shortener/i });
    fireEvent.change(input, { target: { value: "My scaling run" } });
    fireEvent.click(screen.getByRole("button", { name: /^save$/i }));

    await waitFor(() =>
      expect(props.onRenameSession).toHaveBeenCalledWith("s-1", "My scaling run")
    );

    fireEvent.click(screen.getByRole("button", { name: /rename url shortener/i }));
    const resetInput = screen.getByRole("textbox", { name: /rename url shortener/i });
    fireEvent.change(resetInput, { target: { value: "   " } });
    fireEvent.click(screen.getByRole("button", { name: /^save$/i }));

    await waitFor(() =>
      expect(props.onRenameSession).toHaveBeenLastCalledWith("s-1", null)
    );
  });

  it("pins a session and shows it in the pinned group", async () => {
    const props = renderSidebar([
      session({ session_id: "s-1", title: "Pinned run", pinned: true }),
      session({ session_id: "s-2", title: "Active run" }),
      session({
        session_id: "s-3",
        title: "Scored run",
        completed: true,
        score: 84,
      }),
    ]);

    expect(screen.getByText("Pinned")).toBeInTheDocument();
    expect(screen.getByText("In progress")).toBeInTheDocument();
    expect(screen.getByText("Scored")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /unpin pinned run/i }));
    await waitFor(() =>
      expect(props.onTogglePin).toHaveBeenCalledWith("s-1", false)
    );
  });

  it("asks for confirmation before deleting", async () => {
    const props = renderSidebar([session({ title: "Delete me" })]);

    fireEvent.click(screen.getByRole("button", { name: /delete delete me/i }));
    expect(props.onDeleteSession).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: /^delete$/i }));
    await waitFor(() =>
      expect(props.onDeleteSession).toHaveBeenCalledWith("s-1")
    );
  });
});
