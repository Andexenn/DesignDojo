"use client";

import React, { useState } from "react";
import { Check, Copy } from "lucide-react";
import ReactMarkdown, { type Components, type Options } from "react-markdown";
import rehypeHighlight from "rehype-highlight";
import rehypeKatex from "rehype-katex";
import rehypeSanitize, { defaultSchema } from "rehype-sanitize";
import remarkBreaks from "remark-breaks";
import remarkGfm from "remark-gfm";
import remarkMath from "remark-math";

import { DiagramPreview } from "./DiagramPreview";

const clipboardIcon = "w-3 h-3";

/**
 * Sanitising runs before the KaTeX/highlight plugins on purpose: raw markdown
 * HTML has no way in (react-markdown never renders it), and only trusted plugin
 * output is added afterwards. Class names stay allowed so math nodes survive
 * until KaTeX turns them into formatted math.
 */
const SANITIZE_SCHEMA = {
  ...defaultSchema,
  attributes: {
    ...defaultSchema.attributes,
    "*": [...(defaultSchema.attributes?.["*"] ?? []), "className"],
    th: [...(defaultSchema.attributes?.th ?? []), "align"],
    td: [...(defaultSchema.attributes?.td ?? []), "align"],
    a: [...(defaultSchema.attributes?.a ?? []), "target", "rel"],
  },
};

const REMARK_PLUGINS: Options["remarkPlugins"] = [remarkGfm, remarkMath, remarkBreaks];
const REHYPE_PLUGINS: Options["rehypePlugins"] = [
  [rehypeSanitize, SANITIZE_SCHEMA],
  rehypeKatex,
  rehypeHighlight,
];

function nodeText(node: React.ReactNode): string {
  if (node === null || node === undefined || typeof node === "boolean") return "";
  if (typeof node === "string" || typeof node === "number") return String(node);
  if (Array.isArray(node)) return node.map(nodeText).join("");
  if (React.isValidElement<{ children?: React.ReactNode }>(node)) {
    return nodeText(node.props.children);
  }
  return "";
}

function languageOf(className: string | undefined): string {
  const match = /(?:^|\s)(?:language-|lang-)([\w+#.-]+)/.exec(className ?? "");
  return (match?.[1] ?? "").toLowerCase();
}

function CodeBlock({
  language,
  code,
  children,
}: {
  language: string;
  code: string;
  children: React.ReactNode;
}) {
  const [copied, setCopied] = useState(false);

  async function copyCode() {
    try {
      if (!navigator.clipboard?.writeText) return;
      await navigator.clipboard.writeText(code);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    } catch {
      // Clipboard permission can be denied; the button simply stays idle.
    }
  }

  return (
    <div className="my-3 overflow-hidden rounded-xl border border-white/[0.09] bg-[#0a0e16]">
      <div className="flex items-center justify-between gap-3 border-b border-white/[0.07] bg-white/[0.035] px-3 py-1.5">
        <span className="font-mono text-[10px] uppercase tracking-wider text-slate-400">
          {language || "code"}
        </span>
        <button
          type="button"
          onClick={copyCode}
          aria-label={copied ? "Copied code" : "Copy code"}
          className="flex items-center gap-1 rounded px-1.5 py-1 text-[10px] text-slate-400 transition-colors hover:bg-white/[0.07] hover:text-slate-100"
        >
          {copied ? <Check className={clipboardIcon} /> : <Copy className={clipboardIcon} />}
          <span>{copied ? "Copied" : "Copy"}</span>
        </button>
      </div>
      <pre className="overflow-x-auto p-3 font-mono text-xs leading-relaxed text-slate-100">
        {children}
      </pre>
    </div>
  );
}

const components: Components = {
  h1: ({ node: _node, children }) => (
    <h1 className="mb-2 mt-4 text-lg font-bold text-white first:mt-0">{children}</h1>
  ),
  h2: ({ node: _node, children }) => (
    <h2 className="mb-2 mt-4 text-base font-bold text-white first:mt-0">{children}</h2>
  ),
  h3: ({ node: _node, children }) => (
    <h3 className="mb-1.5 mt-3 text-sm font-semibold text-white first:mt-0">{children}</h3>
  ),
  h4: ({ node: _node, children }) => (
    <h4 className="mb-1.5 mt-3 text-sm font-semibold text-slate-100 first:mt-0">{children}</h4>
  ),
  p: ({ node: _node, children }) => (
    <p className="my-1.5 leading-[1.7] first:mt-0 last:mb-0">{children}</p>
  ),
  a: ({ node: _node, href, children, ...props }) => {
    const external = Boolean(href && /^https?:\/\//i.test(href));
    return (
      <a
        href={href}
        {...props}
        {...(external ? { target: "_blank", rel: "noopener noreferrer" } : {})}
        className="text-katana underline decoration-katana/40 underline-offset-2 hover:decoration-katana"
      >
        {children}
      </a>
    );
  },
  ul: ({ node: _node, children }) => (
    <ul className="my-1.5 list-disc space-y-1 pl-5 marker:text-slate-500">{children}</ul>
  ),
  ol: ({ node: _node, children }) => (
    <ol className="my-1.5 list-decimal space-y-1 pl-5 marker:text-slate-500">{children}</ol>
  ),
  li: ({ node: _node, children }) => <li className="leading-relaxed">{children}</li>,
  blockquote: ({ node: _node, children }) => (
    <blockquote className="my-2 border-l-2 border-katana/50 pl-3 text-slate-300">
      {children}
    </blockquote>
  ),
  hr: ({ node: _node }) => <hr className="my-3 border-white/[0.1]" />,
  pre: ({ node: _node, children }) => {
    const child = React.Children.toArray(children)[0];
    if (!React.isValidElement<{ className?: string; children?: React.ReactNode }>(child)) {
      return <pre className="my-3 overflow-x-auto rounded-xl bg-[#0a0e16] p-3">{children}</pre>;
    }
    const language = languageOf(child.props.className);
    const raw = nodeText(child.props.children);
    if (language === "mermaid") {
      return <DiagramPreview chart={raw.trim()} />;
    }
    return (
      <CodeBlock language={language} code={raw}>
        {child}
      </CodeBlock>
    );
  },
  code: ({ node: _node, className, children, ...props }) => {
    const isBlock = Boolean(languageOf(className) || /\bhljs\b/.test(className ?? ""));
    if (isBlock) {
      return (
        <code className={`${className ?? ""} block`} {...props}>
          {children}
        </code>
      );
    }
    return (
      <code
        className="rounded bg-white/[0.08] px-1.5 py-0.5 font-mono text-[0.85em] text-katana break-all"
        {...props}
      >
        {children}
      </code>
    );
  },
  table: ({ node: _node, children }) => (
    <div className="my-3 overflow-x-auto rounded-lg border border-white/[0.09]">
      <table className="w-full border-collapse text-left text-xs">{children}</table>
    </div>
  ),
  thead: ({ node: _node, children }) => (
    <thead className="bg-white/[0.05] text-[11px] uppercase tracking-wide text-slate-300">
      {children}
    </thead>
  ),
  tbody: ({ node: _node, children }) => (
    <tbody className="divide-y divide-white/[0.07]">{children}</tbody>
  ),
  tr: ({ node: _node, children }) => (
    <tr className="transition-colors hover:bg-white/[0.025]">{children}</tr>
  ),
  th: ({ node: _node, children, ...props }) => (
    <th
      {...props}
      className="border-b border-white/[0.09] px-2.5 py-1.5 font-semibold text-slate-200"
    >
      {children}
    </th>
  ),
  td: ({ node: _node, children, ...props }) => (
    <td {...props} className="px-2.5 py-1.5 align-top text-slate-300">
      {children}
    </td>
  ),
};

export function MessageText({ text, className = "" }: { text: string; className?: string }) {
  // Strip raw martial-arts emoji glyph so chat prose renders cleanly without blurry monochrome icons.
  const cleaned = text.replace(/🥋\s*/g, "");

  return (
    <div className={`md-content min-w-0 break-words [overflow-wrap:anywhere] ${className}`}>
      <ReactMarkdown
        remarkPlugins={REMARK_PLUGINS}
        rehypePlugins={REHYPE_PLUGINS}
        components={components}
        skipHtml
      >
        {cleaned}
      </ReactMarkdown>
    </div>
  );
}
