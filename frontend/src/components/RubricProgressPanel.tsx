"use client";

import { Check, Circle, Quote } from "lucide-react";

import { STAGES } from "@/lib/dojo-constants";
import type { CoverageTopic, StageKey } from "@/lib/types";

interface RubricProgressPanelProps {
  stage: StageKey;
  coverage: Record<string, CoverageTopic>;
  /** Canonical checklist from engine state, so outstanding topics stay visible. */
  topics: string[];
}

function formatTopic(topic: string): string {
  return topic
    .replace(/_/g, " ")
    .replace(/\b\w/g, (c) => c.toUpperCase());
}

/**
 * Engine-truth rubric view (#33): the four interview stages plus the deep-dive
 * coverage checklist, marking every canonical topic addressed or outstanding.
 * It renders only state the server sent — no inferred or spoiler content.
 */
export function RubricProgressPanel({
  stage,
  coverage,
  topics,
}: RubricProgressPanelProps) {
  const activeStageIdx = Math.max(
    0,
    STAGES.findIndex((s) => s.key === stage)
  );

  const covered = coverage || {};
  const orderedTopics = [...topics];
  for (const key of Object.keys(covered)) {
    if (!orderedTopics.includes(key)) orderedTopics.push(key);
  }

  const coveredCount = orderedTopics.filter((topic) => covered[topic]?.covered).length;
  const total = orderedTopics.length;

  return (
    <div className="flex-1 overflow-y-auto p-4 space-y-5">
      <section className="animate-dojo-fade-up">
        <h4 className="text-[11px] font-mono uppercase tracking-wider text-slate-500 mb-2.5">
          Interview Stages
        </h4>
        <ol className="space-y-1.5">
          {STAGES.map((s, idx) => {
            const isDone = idx < activeStageIdx;
            const isCurrent = idx === activeStageIdx;
            return (
              <li
                key={s.key}
                aria-current={isCurrent ? "step" : undefined}
                title={s.hint}
                className={`flex items-center gap-2.5 rounded-xl border px-3 py-2 text-xs transition-colors ${
                  isCurrent
                    ? "border-white/[0.12] bg-white/[0.05] text-slate-100"
                    : isDone
                      ? "border-bamboo/20 bg-bamboo/[0.04] text-bamboo/90"
                      : "border-white/[0.06] bg-white/[0.02] text-slate-500"
                }`}
              >
                <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full border border-white/[0.08] font-mono text-[10px]">
                  {isDone ? (
                    <Check className="h-3 w-3 text-bamboo" />
                  ) : isCurrent ? (
                    <span className="h-1.5 w-1.5 rounded-full bg-torii animate-dojo-breathe" />
                  ) : (
                    idx + 1
                  )}
                </span>
                <span className="font-medium">{s.label}</span>
                <span className="ml-auto font-mono text-[10px] text-slate-500">
                  {s.hint}
                </span>
              </li>
            );
          })}
        </ol>
      </section>

      <section className="animate-dojo-fade-up border-t border-white/[0.06] pt-4">
        <div className="mb-2.5 flex items-center justify-between gap-2">
          <h4 className="text-[11px] font-mono uppercase tracking-wider text-slate-500">
            Coverage Checklist
          </h4>
          <span className="font-mono text-[10px] text-slate-500">
            {coveredCount}/{total} covered
          </span>
        </div>

        {total === 0 ? (
          <p className="text-xs text-slate-500">
            No coverage checklist is available for this session.
          </p>
        ) : (
          <ul className="space-y-1.5">
            {orderedTopics.map((topic) => {
              const item = covered[topic];
              const isCovered = Boolean(item?.covered);
              return (
                <li
                  key={topic}
                  className={`rounded-xl border px-3 py-2 transition-colors ${
                    isCovered
                      ? "border-bamboo/25 bg-bamboo/[0.05]"
                      : "border-white/[0.07] bg-white/[0.02]"
                  }`}
                >
                  <div className="flex items-center gap-2">
                    {isCovered ? (
                      <Check className="h-3.5 w-3.5 shrink-0 text-bamboo" />
                    ) : (
                      <Circle className="h-3.5 w-3.5 shrink-0 text-slate-600" />
                    )}
                    <span
                      className={`text-xs font-medium ${
                        isCovered ? "text-slate-100" : "text-slate-400"
                      }`}
                    >
                      {formatTopic(topic)}
                    </span>
                    <span
                      className={`ml-auto rounded-full px-2 py-0.5 font-mono text-[10px] ${
                        isCovered
                          ? "bg-bamboo/15 text-bamboo"
                          : "bg-white/[0.04] text-slate-500"
                      }`}
                    >
                      {isCovered ? "Addressed" : "Outstanding"}
                    </span>
                  </div>
                  {isCovered && item?.turn_covered != null && (
                    <div className="mt-1.5 flex items-start gap-1.5 pl-5 text-[11px] text-slate-400">
                      <Quote className="mt-0.5 h-3 w-3 shrink-0 text-katana/70" />
                      <span className="leading-relaxed">
                        <span className="font-mono text-slate-500">
                          Turn {item.turn_covered}:
                        </span>{" "}
                        {item.evidence_quote || "addressed in this turn"}
                      </span>
                    </div>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </section>
    </div>
  );
}
