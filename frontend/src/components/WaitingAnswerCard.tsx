"use client";

import React from "react";
import type { AgentMeta } from "@/lib/dojo-constants";

interface WaitingAnswerCardProps {
  agent: AgentMeta;
  elapsedSeconds: number;
}

export function WaitingAnswerCard({
  agent,
  elapsedSeconds,
}: WaitingAnswerCardProps) {
  const Icon = agent.icon;
  const label = elapsedSeconds < 4 ? "Thinking" : "Drafting response";

  return (
    <article
      aria-live="polite"
      aria-label={`${agent.name} is ${label.toLowerCase()}`}
      className="flex items-start gap-3.5 animate-dojo-fade-up"
    >
      <div
        className={`w-8 h-8 rounded-xl border flex items-center justify-center shrink-0 mt-0.5 ${agent.crestClass}`}
      >
        <Icon className="w-4 h-4" />
      </div>

      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-2 mb-1.5">
          <span className="text-xs font-semibold text-slate-200">{agent.name}</span>
          <span className="text-[10px] font-mono text-slate-500 ml-auto tabular-nums">
            {elapsedSeconds}s
          </span>
        </div>

        <div className={`pl-3.5 border-l-2 ${agent.messageBorder} py-0.5`}>
          <div className="inline-flex items-center gap-2 text-sm">
            <span className="dojo-text-shimmer font-medium tracking-[-0.01em]">
              {label}
            </span>
            <span className="inline-flex items-center gap-1" aria-hidden="true">
              <span className="w-1 h-1 rounded-full bg-slate-400 animate-dojo-dot-1" />
              <span className="w-1 h-1 rounded-full bg-slate-400 animate-dojo-dot-2" />
              <span className="w-1 h-1 rounded-full bg-slate-400 animate-dojo-dot-3" />
            </span>
          </div>
        </div>
      </div>
    </article>
  );
}
