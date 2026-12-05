"use client";

import { useEffect, useId, useState } from "react";

type MermaidApi = typeof import("mermaid").default;

let mermaidPromise: Promise<MermaidApi> | null = null;

/** Loads and configures Mermaid once, on the client only. */
function loadMermaid(): Promise<MermaidApi> {
  if (!mermaidPromise) {
    mermaidPromise = import("mermaid").then((module) => {
      const mermaid = module.default;
      mermaid.initialize({
        startOnLoad: false,
        securityLevel: "strict",
        theme: "dark",
        fontFamily: "inherit",
      });
      return mermaid;
    });
  }
  return mermaidPromise;
}

/**
 * Renders a fenced ```mermaid block as an SVG preview instead of raw source.
 * Strict security mode disables HTML labels and click handlers; if the diagram
 * cannot be parsed we fall back to the source so nothing is silently lost.
 */
export function DiagramPreview({ chart }: { chart: string }) {
  const rawId = useId();
  const [svg, setSvg] = useState<string>("");
  const [error, setError] = useState<string>("");

  useEffect(() => {
    let cancelled = false;
    setSvg("");
    setError("");

    const diagramId = `dd-mermaid-${rawId.replace(/[^a-zA-Z0-9_-]/g, "")}-${Date.now()}`;
    loadMermaid()
      .then((mermaid) => mermaid.render(diagramId, chart))
      .then(({ svg: rendered }) => {
        if (!cancelled) setSvg(rendered);
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Invalid diagram source");
        }
      });

    return () => {
      cancelled = true;
    };
  }, [chart, rawId]);

  return (
    <div
      data-testid="diagram-preview"
      role="img"
      aria-label="Mermaid diagram"
      className="my-3 overflow-x-auto rounded-xl border border-white/[0.09] bg-[#0a0e16] p-3"
    >
      {svg ? (
        <div
          className="[&_svg]:mx-auto [&_svg]:h-auto [&_svg]:max-w-full"
          dangerouslySetInnerHTML={{ __html: svg }}
        />
      ) : error ? (
        <pre className="overflow-x-auto font-mono text-xs text-slate-300">{chart}</pre>
      ) : (
        <span className="text-xs text-slate-500">Rendering diagram…</span>
      )}
    </div>
  );
}
