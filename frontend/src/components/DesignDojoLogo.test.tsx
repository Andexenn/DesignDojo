import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { DesignDojoLogo } from "./DesignDojoLogo";

function markPaths(container: HTMLElement) {
  const svg = container.querySelector('svg[aria-hidden="true"]');
  expect(svg).not.toBeNull();
  return Array.from(svg!.querySelectorAll("path"));
}

describe("DesignDojoLogo", () => {
  it("renders the editorial wordmark and Double-D monogram at the default size", () => {
    const { container } = render(<DesignDojoLogo />);

    expect(screen.getByText("Design").tagName).toBe("SPAN");
    expect(screen.getByText("Dojo")).toBeInTheDocument();
    expect(screen.getByText("道場")).toBeInTheDocument();
    expect(screen.getByText("System Design Sparring")).toBeInTheDocument();

    const paths = markPaths(container);
    expect(paths).toHaveLength(3);
    expect(paths[0]).toHaveAttribute("fill", "#F8FAFC");
    expect(paths[1]).toHaveAttribute("fill", "#EA580C");
    expect(paths[2]).toHaveAttribute("fill", "#EA580C");
  });

  it("renders the same lockup at the large size", () => {
    const { container } = render(<DesignDojoLogo size="lg" />);

    expect(screen.getByText("Design")).toBeInTheDocument();
    expect(screen.getByText("Dojo")).toBeInTheDocument();
    expect(screen.getByText("道場")).toBeInTheDocument();
    expect(screen.getByText("System Design Sparring")).toBeInTheDocument();

    expect(markPaths(container)).toHaveLength(3);
    const iconBox = container.firstElementChild?.firstElementChild;
    expect(iconBox).toHaveClass("w-12", "h-12");
  });
});
