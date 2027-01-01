"use client";

import React from "react";
import { Compass, X } from "lucide-react";
import { STAGE_GUIDE_TIPS } from "@/lib/onboarding";
import type { StageKey } from "@/lib/types";

interface StageGuideStripProps {
  stage: StageKey;
  onDismiss: () => void;
  onOpenGuide: () => void;
}

/**
 * Quiet, dismissible stage orientation strip shown above the composer during a
 * newcomer's session so they always know the expected move for the current stage.
 */
export function StageGuideStrip({
  stage,
  onDismiss,
  onOpenGuide,
}: StageGuideStripProps) {
  const tip = STAGE_GUIDE_TIPS[stage];

  return (
    <div
      role="status"
      aria-label={`Stage tip: ${tip.heading}`}
      className="mb-2 flex items-start justify-between gap-3 rounded-xl border border-white/[0.08] bg-tatami/75 px-3 py-2 text-xs text-slate-300"
    >
      <div className="flex items-start gap-2 min-w-0">
        <Compass className="w-3.5 h-3.5 text-torii shrink-0 mt-0.5" />
        <p className="leading-relaxed">
          <strong className="font-semibold text-slate-100">{tip.heading}:</strong>{" "}
          <span className="text-slate-400">{tip.body}</span>{" "}
          <button
            type="button"
            onClick={onOpenGuide}
            className="text-slate-300 underline decoration-white/25 underline-offset-2 hover:text-white transition-colors"
          >
            Full guide
          </button>
        </p>
      </div>
      <button
        type="button"
        onClick={onDismiss}
        aria-label="Dismiss stage tip"
        title="Hide stage tips"
        className="p-1 rounded-md text-slate-500 hover:text-slate-200 hover:bg-white/[0.06] shrink-0 transition-colors"
      >
        <X className="w-3.5 h-3.5" />
      </button>
    </div>
  );
}
