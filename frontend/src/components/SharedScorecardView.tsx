"use client";

import Link from "next/link";
import { Award, Check, Download, Quote, Sparkles } from "lucide-react";

import { BELTS } from "@/lib/dojo-constants";
import { downloadScorecardMarkdown } from "@/lib/scorecard-markdown";
import type { SharedScorecard } from "@/lib/types";

import { MessageText } from "./MessageText";

function formatDimensionTitle(key: string): string {
  return key
    .replace(/_/g, " ")
    .replace(/\b\w/g, (c) => c.toUpperCase());
}

export function SharedScorecardView({ scorecard }: { scorecard: SharedScorecard }) {
  const belt = BELTS[scorecard.belt?.toLowerCase()] || BELTS.white;
  const dimensions = Object.entries(scorecard.dimensions || {});

  return (
    <div className="min-h-screen bg-sumi-vignette bg-tatami-grid px-4 py-10 sm:py-16">
      <div className="mx-auto w-full max-w-3xl space-y-5">
        <header className="flex items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <Award className="h-4 w-4 text-bamboo" />
            <span className="font-mono text-[10px] uppercase tracking-[0.2em] text-slate-500">
              DesignDojo · Verified Scorecard
            </span>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => downloadScorecardMarkdown(scorecard)}
              className="inline-flex items-center gap-1.5 rounded-full border border-white/[0.08] bg-white/[0.04] px-2.5 py-1 font-mono text-[10px] uppercase text-slate-300 transition-colors hover:bg-white/[0.08]"
            >
              <Download className="h-3 w-3" />
              Markdown
            </button>
            <span className="rounded-full border border-white/[0.08] bg-white/[0.04] px-2 py-1 font-mono text-[10px] uppercase text-slate-400">
              {scorecard.status === "provisional" ? "Provisional" : "Complete"}
            </span>
          </div>
        </header>

        <section className="rounded-2xl border border-white/[0.08] bg-tatami/90 p-5 sm:p-6">
          <p className="text-[11px] font-mono uppercase tracking-wider text-slate-500">
            Kata
          </p>
          <h1 className="mt-1 text-xl font-extrabold tracking-tight text-white sm:text-2xl">
            {scorecard.title}
          </h1>

          <div className="mt-5 flex items-center justify-between gap-4 rounded-xl border border-white/[0.08] bg-obsidian/60 p-4">
            <div>
              <p className="text-[10px] font-mono uppercase tracking-wider text-slate-500">
                Final Evaluation
              </p>
              <div className="mt-1 flex items-baseline gap-2">
                <span className="text-2xl font-bold text-white">{belt.label} Belt</span>
                <span className="font-kanji text-xs text-slate-500">{belt.kanji}</span>
              </div>
            </div>
            <div className="text-right">
              <div className="font-mono text-3xl font-bold leading-none text-white">
                {scorecard.total_score}
                <span className="text-sm font-normal text-slate-500">/100</span>
              </div>
              <div className="ml-auto mt-2 h-1.5 w-24 overflow-hidden rounded-full bg-white/[0.07]">
                <div
                  className={`h-full rounded-full bg-gradient-to-r ${belt.bar}`}
                  style={{ width: `${Math.max(4, Math.min(100, scorecard.total_score))}%` }}
                />
              </div>
            </div>
          </div>
        </section>

        {dimensions.length > 0 && (
          <section className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            {dimensions.map(([key, dimension]) => (
              <div
                key={key}
                className="rounded-xl border border-white/[0.07] bg-tatami/60 p-4"
              >
                <div className="flex items-center justify-between gap-3">
                  <span className="text-xs font-medium text-slate-200">
                    {formatDimensionTitle(key)}
                  </span>
                  <span className="font-mono text-xs text-slate-300">
                    {dimension.score}
                    <span className="text-slate-500">/5</span>
                  </span>
                </div>
                <div className="mt-2.5 h-1.5 w-full overflow-hidden rounded-full bg-white/[0.06]">
                  <div
                    className="h-full rounded-full bg-katana"
                    style={{ width: `${Math.max(10, Math.min(100, (dimension.score / 5) * 100))}%` }}
                  />
                </div>
                {dimension.feedback && (
                  <div className="mt-2.5 text-xs leading-relaxed text-slate-400">
                    <MessageText text={dimension.feedback} />
                  </div>
                )}
              </div>
            ))}
          </section>
        )}

        {(scorecard.strengths.length > 0 || scorecard.weaknesses.length > 0) && (
          <section className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            {scorecard.strengths.length > 0 && (
              <div className="rounded-xl border border-bamboo/20 bg-bamboo/[0.05] p-4">
                <h2 className="mb-2 text-[11px] font-mono uppercase tracking-wider text-bamboo">
                  Strengths
                </h2>
                <ul className="space-y-1.5 text-xs text-slate-300">
                  {scorecard.strengths.map((strength, index) => (
                    <li key={index} className="flex gap-1.5">
                      <span aria-hidden="true">•</span>
                      <MessageText text={strength} className="min-w-0" />
                    </li>
                  ))}
                </ul>
              </div>
            )}
            {scorecard.weaknesses.length > 0 && (
              <div className="rounded-xl border border-amber-500/20 bg-amber-500/[0.05] p-4">
                <h2 className="mb-2 text-[11px] font-mono uppercase tracking-wider text-amber-400">
                  Next Steps
                </h2>
                <ul className="space-y-1.5 text-xs text-slate-300">
                  {scorecard.weaknesses.map((weakness, index) => (
                    <li key={index} className="flex gap-1.5">
                      <span aria-hidden="true">•</span>
                      <MessageText text={weakness} className="min-w-0" />
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </section>
        )}

        {scorecard.evidence.length > 0 && (
          <section className="rounded-2xl border border-white/[0.07] bg-tatami/60 p-4 sm:p-5">
            <h2 className="mb-3 flex items-center gap-2 text-[11px] font-mono uppercase tracking-wider text-slate-400">
              <Quote className="h-3.5 w-3.5 text-katana" />
              Verbatim Transcript Receipts ({scorecard.evidence.length})
            </h2>
            <div className="space-y-2">
              {scorecard.evidence.map((item, index) => (
                <div
                  key={index}
                  className="rounded-xl border-l-2 border-katana/60 bg-obsidian p-3 text-xs"
                >
                  <div className="mb-1 flex items-center justify-between font-mono text-[10px] text-slate-500">
                    <span>{formatDimensionTitle(item.rubric)}</span>
                    <span>Turn {item.turn}</span>
                  </div>
                  <div className="font-mono leading-relaxed text-slate-300">
                    <MessageText text={item.quote} className="font-mono" />
                  </div>
                </div>
              ))}
            </div>
          </section>
        )}

        <footer className="flex flex-col items-center gap-3 pt-2 sm:flex-row sm:justify-between">
          <span className="inline-flex items-center gap-1.5 text-[10px] font-mono text-slate-500">
            <Check className="h-3 w-3 text-bamboo" />
            Evidence-backed · read-only snapshot
          </span>
          <Link
            href="/"
            className="flex h-9 items-center gap-1.5 rounded-lg bg-torii px-4 text-xs font-semibold text-white transition-colors hover:bg-orange-500"
          >
            <Sparkles className="h-3.5 w-3.5" />
            Practice a kata on DesignDojo
          </Link>
        </footer>
      </div>
    </div>
  );
}
