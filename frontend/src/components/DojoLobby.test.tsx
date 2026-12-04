import { render, screen } from "@testing-library/react";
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
});