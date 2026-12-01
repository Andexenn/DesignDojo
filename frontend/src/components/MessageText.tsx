"use client";

import React from "react";

const INLINE_TOKEN_RE = /(\*\*[^*]+\*\*|`[^`]+`|\*[^*\n]+\*)/g;

function renderInlineTokens(line: string, lineKey: number): React.ReactNode[] {
  const parts = line.split(INLINE_TOKEN_RE);
  return parts.map((part, idx) => {
    const key = `${lineKey}-${idx}`;
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
      return (
        <strong key={key} className="font-semibold text-white">
          {part.slice(2, -2)}
        </strong>
      );
    }
    if (part.startsWith("`") && part.endsWith("`") && part.length > 2) {
      return (
        <code
          key={key}
          className="px-1.5 py-0.5 rounded bg-white/[0.08] font-mono text-[0.85em] text-katana break-all"
        >
          {part.slice(1, -1)}
        </code>
      );
    }
    if (part.startsWith("*") && part.endsWith("*") && part.length > 2) {
      return (
        <em key={key} className="italic text-slate-100">
          {part.slice(1, -1)}
        </em>
      );
    }
    return <React.Fragment key={key}>{part}</React.Fragment>;
  });
}

export function MessageText({ text }: { text: string }) {
  // Strip raw martial-arts emoji glyph so chat prose renders cleanly without blurry monochrome icons.
  const cleaned = text.replace(/🥋\s*/g, "");
  const lines = cleaned.split("\n");

  return (
    <>
      {lines.map((line, i) => (
        <React.Fragment key={i}>
          {renderInlineTokens(line, i)}
          {i < lines.length - 1 ? "\n" : null}
        </React.Fragment>
      ))}
    </>
  );
}
