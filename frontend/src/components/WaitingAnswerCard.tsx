"use client";

import React from "react";
import { Sparkles } from "lucide-react";
import type { AgentMeta } from "@/lib/dojo-constants";

interface WaitingAnswerCardProps {
  agent: AgentMeta;
  elapsedSeconds: number;
  jevEnabled: boolean;
}

export function WaitingAnswerCard({
  agent,
  elapsedSeconds,
  jevEnabled,
}: WaitingAnswerCardProps) {
  const Icon = agent.icon;

  const statusText =
    elapsedSeconds < 2
      ? "Analyzing your turn and constraints..."
      : elapsedSeconds < 5
        ? jevEnabled
          ? "Verifying routing & stage gates with OpenJev..."
          : "Checking stage gates & problem bank..."
        : elapsedSeconds < 11
          ? `${agent.shortName} is drafting a response...`
          : "Checking OutputGuard contracts & word budget...";

  return (
    <article
      aria-live="polite"
      aria-label={`${agent.name} is preparing a response`}
      className="flex items-start gap-3.5 animate-dojo-fade-up"
    >
      <div
        className={`w-8 h-8 rounded-xl border flex items-center justify-center shrink-0 mt-0.5 ring-2 ring-offset-2 ring-offset-obsidian ${agent.crestClass} ${agent.ringColor} animate-dojo-breathe`}
      >
        <Icon className="w-4 h-4" />
      </div>

      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-2 mb-2">
          <span className="text-xs font-semibold text-slate-200">{agent.name}</span>
          <span className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full bg-white/[0.04] border border-white/[0.08] text-[10px] font-mono text-katana">
            <Sparkles className="w-2.5 h-2.5 animate-pulse" />
            <span>{statusText}</span>
          </span>
          <span className="text-[10px] font-mono text-slate-500 ml-auto tabular-nums">
            {elapsedSeconds}s
          </span>
        </div>

        <div
          className={`relative pl-3.5 border-l-2 ${agent.messageBorder} rounded-r-xl bg-tatami/45 border border-l-2 border-white/[0.06] py-3.5 pr-4 overflow-hidden`}
        >
          {/* Sweeping light progress track */}
          <div className="absolute top-0 left-0 right-0 h-[2px] bg-white/[0.04] overflow-hidden">
            <div className="w-2/5 h-full bg-gradient-to-r from-transparent via-katana/80 to-torii/80 animate-dojo-scan" />
          </div>

          {/* Animated shimmering answer lines */}
          <div className="space-y-2.5">
            <div className="h-3 rounded-md w-[92%] animate-dojo-shimmer" />
            <div
              className="h-3 rounded-md w-[78%] animate-dojo-shimmer"
              style={{ animationDelay: "160ms" }}
            />
            <div className="flex items-center gap-2">
              <div
                className="h-3 rounded-md w-[52%] animate-dojo-shimmer"
                style={{ animationDelay: "320ms" }}
              />
              <span className="inline-block w-1.5 h-3.5 rounded-xs bg-katana/80 animate-pulse" />
            </div>
          </div>

          <div className="mt-3 flex items-center gap-1.5 text-[11px] text-slate-500 font-mono">
            <span className="flex items-center gap-1">
              <span className="w-1.5 h-1.5 rounded-full bg-katana/80 animate-dojo-dot-1" />
              <span className="w-1.5 h-1.5 rounded-full bg-katana/80 animate-dojo-dot-2" />
              <span className="w-1.5 h-1.5 rounded-full bg-katana/80 animate-dojo-dot-3" />
            </span>
            <span>Composing turn</span>
          </div>
        </div>
      </div>
    </article>
  );
}
