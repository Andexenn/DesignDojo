"use client";

import { useState } from "react";
import { Activity, Check, Copy, RefreshCw, Undo2 } from "lucide-react";

interface MessageActionsProps {
  markdown: string;
  canRegenerate: boolean;
  canViewTrace: boolean;
  canRewind?: boolean;
  onRegenerate: () => void;
  onViewTrace: () => void;
  onRewind?: () => void;
  className?: string;
}

const BUTTON_CLASS =
  "flex h-6 items-center gap-1 rounded px-1.5 text-[10px] font-medium text-slate-400 " +
  "transition-colors hover:bg-white/[0.08] hover:text-slate-100 " +
  "focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-katana/70";

/**
 * Copy / regenerate / trace controls for one message.
 *
 * The bar is always mounted (the parent hides it with opacity until hover or
 * keyboard focus), so revealing it never reflows the transcript. Every control
 * is a real button and therefore Tab-reachable.
 */
export function MessageActions({
  markdown,
  canRegenerate,
  canViewTrace,
  canRewind = false,
  onRegenerate,
  onViewTrace,
  onRewind,
  className = "",
}: MessageActionsProps) {
  const [copied, setCopied] = useState(false);

  async function copyMarkdown() {
    try {
      if (!navigator.clipboard?.writeText) return;
      await navigator.clipboard.writeText(markdown);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1600);
    } catch {
      // Clipboard permission can be denied; leave the control idle.
    }
  }

  return (
    <div
      className={`flex items-center gap-0.5 rounded-lg border border-white/[0.07] bg-obsidian/85 p-0.5 backdrop-blur-sm ${className}`}
    >
      <button
        type="button"
        onClick={copyMarkdown}
        className={`${BUTTON_CLASS} min-w-[52px] justify-center`}
        title="Copy as Markdown"
        aria-label={copied ? "Copied" : "Copy message as Markdown"}
      >
        {copied ? <Check className="w-3 h-3 text-bamboo" /> : <Copy className="w-3 h-3" />}
        <span className={copied ? "text-bamboo" : ""}>{copied ? "Copied" : "Copy"}</span>
      </button>

      {canRegenerate && (
        <button
          type="button"
          onClick={onRegenerate}
          className={BUTTON_CLASS}
          title="Regenerate the last answer"
          aria-label="Regenerate last answer"
        >
          <RefreshCw className="w-3 h-3" />
          <span>Regenerate</span>
        </button>
      )}

      {canViewTrace && (
        <button
          type="button"
          onClick={onViewTrace}
          className={BUTTON_CLASS}
          title="View this turn's trace"
          aria-label="View trace for this turn"
        >
          <Activity className="w-3 h-3" />
          <span>Trace</span>
        </button>
      )}

      {canRewind && onRewind && (
        <button
          type="button"
          onClick={onRewind}
          className={BUTTON_CLASS}
          title="Rewind to this answer and re-answer it"
          aria-label="Rewind to this turn"
        >
          <Undo2 className="w-3 h-3" />
          <span>Rewind</span>
        </button>
      )}
    </div>
  );
}
