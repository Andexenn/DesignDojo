"use client";

import React, { useEffect } from "react";
import {
  ArrowRight,
  AtSign,
  BookOpen,
  Compass,
  Settings,
  Sparkles,
  X,
} from "lucide-react";

interface WelcomeGuideModalProps {
  isOpen: boolean;
  /** Whether the user is opening the guide from inside an active interview. */
  inSession?: boolean;
  /** Deployment mode determines whether guest free tier or local setup is noted. */
  deploymentMode?: "local" | "cloud";
  /** True when a local deployment does not yet have a configured model key. */
  needsLocalSetup?: boolean;
  /** Starter problem label & id for the 1-click quick start button. */
  starterProblemId?: string;
  starterProblemTitle?: string;
  isStarting?: boolean;
  onClose: () => void;
  onStartStarter?: (problemId: string) => void;
  onOpenSettings?: () => void;
}

const STAGE_WALKTHROUGH = [
  {
    name: "Clarify",
    detail: "Ask the Analyst for scale, latency, and constraints.",
  },
  {
    name: "High-Level",
    detail: "Propose services, APIs, and sketch on the canvas.",
  },
  {
    name: "Deep Dive",
    detail: "Defend storage, bottlenecks, and failure drills.",
  },
  {
    name: "Wrap-Up",
    detail: "Get a Belt Scorecard with exact transcript quotes.",
  },
];

export function WelcomeGuideModal({
  isOpen,
  inSession = false,
  deploymentMode = "cloud",
  needsLocalSetup = false,
  starterProblemId = "url-shortener",
  starterProblemTitle = "URL Shortener",
  isStarting = false,
  onClose,
  onStartStarter,
  onOpenSettings,
}: WelcomeGuideModalProps) {
  useEffect(() => {
    if (!isOpen) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  return (
    <div
      className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="welcome-guide-title"
      onClick={onClose}
    >
      <div
        className="w-full max-w-2xl max-h-[90vh] bg-[#0d121d] border border-white/[0.1] rounded-2xl shadow-2xl flex flex-col overflow-hidden animate-dojo-scale-in"
        onClick={(event) => event.stopPropagation()}
      >
        {/* Header */}
        <div className="px-6 pt-5 pb-4 border-b border-white/[0.07] flex items-start justify-between gap-4 shrink-0">
          <div className="min-w-0">
            <div className="flex items-center gap-2 text-xs text-slate-400 mb-1.5">
              <Compass className="w-3.5 h-3.5 text-torii shrink-0" />
              <span>Quick start guide</span>
            </div>
            <h2
              id="welcome-guide-title"
              className="text-xl font-bold tracking-[-0.02em] text-white"
            >
              How DesignDojo works
            </h2>
            <p className="text-sm text-slate-400 mt-1 max-w-xl leading-relaxed">
              You lead a structured system design interview while five specialists test your
              assumptions. Ask questions first — the panel never lectures or volunteers hidden
              numbers.
            </p>
          </div>

          <button
            type="button"
            onClick={onClose}
            aria-label="Close guide"
            className="w-8 h-8 rounded-lg hover:bg-white/[0.06] text-slate-400 hover:text-slate-100 flex items-center justify-center shrink-0 transition-colors"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Body: Genuine 3-step chronological workflow */}
        <div className="flex-1 overflow-y-auto px-6 py-5 space-y-5">
          {/* Step 01 */}
          <section className="flex items-start gap-3.5">
            <span className="font-mono text-xs font-semibold text-torii bg-torii/10 border border-torii/25 rounded-lg w-7 h-7 flex items-center justify-center shrink-0 mt-0.5">
              01
            </span>
            <div className="min-w-0 flex-1">
              <h3 className="text-sm font-semibold text-slate-100">
                Pick a problem and start right away
              </h3>
              <p className="text-xs text-slate-400 mt-1 leading-relaxed">
                Start with <strong className="text-slate-200 font-medium">{starterProblemTitle}</strong>{" "}
                for a crisp first run and leave difficulty on{" "}
                <strong className="text-slate-200 font-medium">Auto</strong> — belt levels adjust
                traffic scale and how hard the panel pushes back.{" "}
                {deploymentMode === "cloud"
                  ? "No account is needed to try a session; sign in later if you want to save history."
                  : "Running locally? Connect your model provider in Settings before starting."}
              </p>
            </div>
          </section>

          {/* Step 02 */}
          <section className="flex items-start gap-3.5 pt-4 border-t border-white/[0.06]">
            <span className="font-mono text-xs font-semibold text-torii bg-torii/10 border border-torii/25 rounded-lg w-7 h-7 flex items-center justify-center shrink-0 mt-0.5">
              02
            </span>
            <div className="min-w-0 flex-1">
              <h3 className="text-sm font-semibold text-slate-100">
                Drive the four interview stages
              </h3>
              <p className="text-xs text-slate-400 mt-1 leading-relaxed">
                The Moderator tracks stage progress automatically and moves the room forward once
                each stage&apos;s goals are met.
              </p>

              <ol className="mt-3 grid grid-cols-1 sm:grid-cols-2 gap-2">
                {STAGE_WALKTHROUGH.map((step, index) => (
                  <li
                    key={step.name}
                    className="rounded-xl bg-tatami/70 border border-white/[0.07] px-3 py-2.5"
                  >
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-[11px] text-slate-500">
                        {index + 1}.
                      </span>
                      <span className="text-xs font-semibold text-slate-100">
                        {step.name}
                      </span>
                    </div>
                    <p className="text-[11px] text-slate-400 mt-1 leading-relaxed">
                      {step.detail}
                    </p>
                  </li>
                ))}
              </ol>
            </div>
          </section>

          {/* Step 03 */}
          <section className="flex items-start gap-3.5 pt-4 border-t border-white/[0.06]">
            <span className="font-mono text-xs font-semibold text-torii bg-torii/10 border border-torii/25 rounded-lg w-7 h-7 flex items-center justify-center shrink-0 mt-0.5">
              03
            </span>
            <div className="min-w-0 flex-1">
              <h3 className="text-sm font-semibold text-slate-100">
                Use the Arena tools when you need them
              </h3>
              <ul className="mt-2.5 space-y-2 text-xs text-slate-400">
                <li className="flex items-start gap-2.5">
                  <Sparkles className="w-3.5 h-3.5 text-torii shrink-0 mt-0.5" />
                  <span>
                    <strong className="text-slate-200 font-medium">Suggested replies</strong>{" "}
                    appear below the chat when you want a grounded next question.
                  </span>
                </li>
                <li className="flex items-start gap-2.5">
                  <AtSign className="w-3.5 h-3.5 text-katana shrink-0 mt-0.5" />
                  <span>
                    <strong className="text-slate-200 font-medium">Direct a specialist</strong> by
                    clicking their name above the transcript or typing{" "}
                    <code className="font-mono text-[11px] text-slate-300">@analyst</code>,{" "}
                    <code className="font-mono text-[11px] text-slate-300">@architect</code>, or{" "}
                    <code className="font-mono text-[11px] text-slate-300">@skeptic</code>.
                  </span>
                </li>
                <li className="flex items-start gap-2.5">
                  <BookOpen className="w-3.5 h-3.5 text-bamboo shrink-0 mt-0.5" />
                  <span>
                    <strong className="text-slate-200 font-medium">Workspace drawer</strong>{" "}
                    records your live Design Doc, interactive Architecture canvas, and Rubric
                    checklist as you speak.
                  </span>
                </li>
              </ul>
            </div>
          </section>
        </div>

        {/* Footer Actions */}
        <div className="px-6 py-4 border-t border-white/[0.07] bg-obsidian/50 flex flex-wrap items-center justify-between gap-3 shrink-0">
          <div className="flex items-center gap-2">
            {needsLocalSetup && onOpenSettings ? (
              <button
                type="button"
                onClick={() => {
                  onClose();
                  onOpenSettings();
                }}
                className="h-9 px-3 rounded-lg bg-white/[0.04] hover:bg-white/[0.08] border border-white/[0.09] text-xs font-medium text-slate-200 flex items-center gap-1.5 transition-colors"
              >
                <Settings className="w-3.5 h-3.5" />
                <span>Configure model</span>
              </button>
            ) : (
              <span className="text-[11px] text-slate-500">
                Reopen anytime from <strong className="text-slate-400 font-medium">Guide</strong>{" "}
                in the top bar.
              </span>
            )}
          </div>

          <div className="flex items-center gap-2 ml-auto">
            {inSession ? (
              <button
                type="button"
                onClick={onClose}
                className="h-9 px-4 rounded-xl bg-torii hover:bg-orange-500 text-white text-xs font-semibold transition-colors"
              >
                Back to session
              </button>
            ) : (
              <>
                <button
                  type="button"
                  onClick={onClose}
                  className="h-9 px-3.5 rounded-xl bg-white/[0.04] hover:bg-white/[0.08] border border-white/[0.08] text-xs font-medium text-slate-200 transition-colors"
                >
                  Browse problems
                </button>
                {onStartStarter && (
                  <button
                    type="button"
                    disabled={isStarting}
                    onClick={() => onStartStarter(starterProblemId)}
                    className="h-9 px-4 rounded-xl bg-torii hover:bg-orange-500 disabled:opacity-50 text-white text-xs font-semibold inline-flex items-center gap-1.5 transition-colors"
                  >
                    <span>
                      {isStarting ? "Starting..." : `Start ${starterProblemTitle}`}
                    </span>
                    <ArrowRight className="w-3.5 h-3.5" />
                  </button>
                )}
              </>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
