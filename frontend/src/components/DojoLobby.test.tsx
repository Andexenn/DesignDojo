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
        onStartDemo={noop}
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
        onStartDemo={noop}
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
        onStartDemo={noop}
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
});
