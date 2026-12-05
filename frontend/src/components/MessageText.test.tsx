import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { MessageText } from "./MessageText";

vi.mock("mermaid", () => ({
  default: {
    initialize: vi.fn(),
    render: vi.fn(async () => ({
      svg: '<svg data-testid="mermaid-svg"><text>A</text></svg>',
    })),
  },
}));

describe("MessageText", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("renders GFM tables with column alignment", () => {
    render(
      <MessageText
        text={"| Metric | Value |\n| :--- | ---: |\n| QPS | 10k |\n| Storage | 2 TB |"}
      />
    );

    const table = screen.getByRole("table");
    expect(within(table).getByRole("columnheader", { name: "Metric" })).toBeInTheDocument();
    expect(within(table).getByRole("cell", { name: "10k" })).toHaveStyle({
      textAlign: "right",
    });
    expect(within(table).getByRole("cell", { name: "2 TB" })).toHaveStyle({
      textAlign: "right",
    });
  });

  it("renders fenced code with a language label and a working copy button", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.assign(navigator, { clipboard: { writeText } });

    render(<MessageText text={"```sql\nSELECT * FROM users;\n```"} />);

    expect(screen.getByText("sql")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /copy code/i }));

    await waitFor(() =>
      expect(writeText).toHaveBeenCalledWith(expect.stringContaining("SELECT * FROM users;"))
    );
    expect(await screen.findByRole("button", { name: /copied code/i })).toBeInTheDocument();
  });

  it("renders mathematical expressions as formatted math", () => {
    const { container } = render(
      <MessageText text={"Throughput: $N = \\frac{Q \\times S}{T}$ requests/sec"} />
    );

    expect(container.querySelector(".katex")).not.toBeNull();
    expect(container.querySelector(".katex-html, .katex-mathml")).not.toBeNull();
  });

  it("renders a mermaid fence as a diagram preview instead of source", async () => {
    render(<MessageText text={"```mermaid\ngraph TD\nA-->B\n```"} />);

    expect(screen.getByTestId("diagram-preview")).toBeInTheDocument();
    expect(await screen.findByTestId("mermaid-svg")).toBeInTheDocument();
    expect(screen.queryByText(/graph TD/)).not.toBeInTheDocument();
  });

  it("drops hostile HTML, event handlers and javascript: links", () => {
    const { container } = render(
      <MessageText
        text={
          '<script>alert("xss")</script>\n\n' +
          '<img src="x" onerror="alert(1)">\n\n' +
          "[click me](javascript:alert(1))"
        }
      />
    );

    expect(container.querySelector("script")).toBeNull();
    expect(container.querySelector("img")).toBeNull();
    expect(container.innerHTML).not.toContain("onerror");

    const link = screen.getByText("click me").closest("a");
    if (link) {
      expect(link.getAttribute("href") ?? "").not.toMatch(/javascript:/i);
    }
  });
});
