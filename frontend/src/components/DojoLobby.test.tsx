import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { DojoLobby } from "./DojoLobby";
import type { ProblemMeta } from "@/lib/types";

const problems: ProblemMeta[] = [
  {
    id: "url-shortener",
    title: "URL Shortener",
    belt: "white",
    difficulty: "white → green",
    prompt: "Design a URL shortener service like TinyURL or Bitly.",
  },
];

const noop = vi.fn();

describe("DojoLobby", () => {
  it("renders the editorial hero and the kata grid", () => {
    render(
      <DojoLobby
        problems={problems}
        selectedProblem="url-shortener"
        selectedBelt=""
        onSelectProblem={noop}
        onSelectBelt={noop}
        onEnterDojo={noop}
        isStarting={false}
        conversationCount={0}
        traceCount={0}
        onOpenConversations={noop}
        onOpenConfig={noop}
        onOpenTraces={noop}
      />
    );

    expect(screen.getByText(/The AI System Design Panel/i)).toBeInTheDocument();
    expect(screen.getByText("URL Shortener")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /enter dojo/i })).toBeInTheDocument();
  });

  it("filters a large catalogue by search and by belt", () => {
    
    const catalogue: ProblemMeta[] = [
      ...problems,
      {
        id: "news-feed",
        title: "News Feed",
        belt: "green",
        floor_belt: "yellow",
        ceiling_belt: "black",
        difficulty: "yellow → black",
        prompt: "Design a reverse-chronological home feed.",
      },
      {
        id: "notification-service",
        title: "Notification Service",
        belt: "yellow",
        floor_belt: "yellow",
        ceiling_belt: "blue",
        difficulty: "yellow → blue",
        prompt: "Design a multi-channel notification service.",
      },
    ];

    render(
      <DojoLobby
        problems={catalogue}
        selectedProblem="url-shortener"
        selectedBelt=""
        onSelectProblem={noop}
        onSelectBelt={noop}
        onEnterDojo={noop}
        isStarting={false}
        conversationCount={0}
        traceCount={0}
        onOpenConversations={noop}
        onOpenConfig={noop}
        onOpenTraces={noop}
      />
    );

    expect(screen.getByText("3/3 katas")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText(/search katas/i), { target: { value: "feed" } });
    expect(screen.getByText("News Feed")).toBeInTheDocument();
    expect(screen.queryByText("URL Shortener")).not.toBeInTheDocument();
    expect(screen.getByText("1/3 katas")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /clear search/i }));
    fireEvent.click(screen.getByRole("button", { name: /^Blue$/i }));

    // Blue is inside news-feed's yellow..black range and notification-service's yellow..blue
    // range, but outside url-shortener's white..green range.
    expect(screen.getByText("News Feed")).toBeInTheDocument();
    expect(screen.getByText("Notification Service")).toBeInTheDocument();
    expect(screen.queryByText("URL Shortener")).not.toBeInTheDocument();
  });

  it("shows an empty state when nothing matches", () => {
    
    render(
      <DojoLobby
        problems={problems}
        selectedProblem="url-shortener"
        selectedBelt=""
        onSelectProblem={noop}
        onSelectBelt={noop}
        onEnterDojo={noop}
        isStarting={false}
        conversationCount={0}
        traceCount={0}
        onOpenConversations={noop}
        onOpenConfig={noop}
        onOpenTraces={noop}
      />
    );

    fireEvent.change(screen.getByLabelText(/search katas/i), { target: { value: "zzz" } });
    expect(screen.getByText(/no kata matches that search/i)).toBeInTheDocument();
    expect(screen.getByText("0/1 katas")).toBeInTheDocument();
  });

  it("does not render the demo seeded-session panel", () => {
    render(
      <DojoLobby
        problems={problems}
        selectedProblem="url-shortener"
        selectedBelt=""
        onSelectProblem={noop}
        onSelectBelt={noop}
        onEnterDojo={noop}
        isStarting={false}
        conversationCount={0}
        traceCount={0}
        onOpenConversations={noop}
        onOpenConfig={noop}
        onOpenTraces={noop}
      />
    );

    expect(screen.queryByText(/seeded sessions, not a real candidate run/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/mid-clarification/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/wrap-ready/i)).not.toBeInTheDocument();
  });

  it("gives the kata scroll container top padding so selected cards are not clipped", () => {
    render(
      <DojoLobby
        problems={problems}
        selectedProblem="url-shortener"
        selectedBelt=""
        onSelectProblem={noop}
        onSelectBelt={noop}
        onEnterDojo={noop}
        isStarting={false}
        conversationCount={0}
        traceCount={0}
        onOpenConversations={noop}
        onOpenConfig={noop}
        onOpenTraces={noop}
      />
    );

    const scroll = screen.getByTestId("kata-scroll");
    expect(scroll.className).toMatch(/\bpt-2\b/);
    expect(scroll.className).toMatch(/\boverflow-y-auto\b/);
  });

  it("exposes the quick-start guide trigger when wired", () => {
    const onOpenGuide = vi.fn();
    render(
      <DojoLobby
        problems={problems}
        selectedProblem="url-shortener"
        selectedBelt=""
        onSelectProblem={noop}
        onSelectBelt={noop}
        onEnterDojo={noop}
        isStarting={false}
        conversationCount={0}
        traceCount={0}
        onOpenConversations={noop}
        onOpenConfig={noop}
        onOpenTraces={noop}
        onOpenGuide={onOpenGuide}
      />
    );

    fireEvent.click(screen.getByRole("button", { name: /^guide$/i }));
    expect(onOpenGuide).toHaveBeenCalledTimes(1);
  });
});

describe("DojoLobby history affordances", () => {
  const base = {
    problems,
    selectedProblem: "url-shortener",
    selectedBelt: "",
    onSelectProblem: noop,
    onSelectBelt: noop,
    onEnterDojo: noop,
    isStarting: false,
    conversationCount: 7,
    traceCount: 7,
    onOpenConversations: noop,
    onOpenConfig: noop,
    onOpenTraces: noop,
  };

  it("shows history counters to accounts", () => {
    render(<DojoLobby {...base} canViewHistory />);

    expect(screen.getByRole("button", { name: /conversations/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /traces/i })).toBeInTheDocument();
  });

  it("hides conversations and traces for guests", () => {
    render(<DojoLobby {...base} canViewHistory={false} />);

    expect(screen.queryByRole("button", { name: /conversations/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /traces/i })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /enter dojo/i })).toBeInTheDocument();
  });
});

describe("DojoLobby diagnostics gating", () => {
  const base = {
    problems,
    selectedProblem: "url-shortener",
    selectedBelt: "",
    onSelectProblem: noop,
    onSelectBelt: noop,
    onEnterDojo: noop,
    isStarting: false,
    conversationCount: 7,
    traceCount: 7,
    onOpenConversations: noop,
    onOpenConfig: noop,
    onOpenTraces: noop,
  };

  it("keeps conversations but hides traces when diagnostics are off", () => {
    render(<DojoLobby {...base} canViewHistory canViewTraces={false} />);

    expect(screen.getByRole("button", { name: /conversations/i })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /traces/i })).not.toBeInTheDocument();
  });
});
