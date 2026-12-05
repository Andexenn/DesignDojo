"use client";

import { KeyRound, Sparkles } from "lucide-react";

import { formatReset } from "./UsageMeter";

interface QuotaExhaustedCardProps {
  limit: number;
  resetAt: number;
  onUseByok: () => void;
  onUpgrade: () => void;
}

/** Calm replacement for the composer when the hourly free budget is spent. */
export function QuotaExhaustedCard({
  limit,
  resetAt,
  onUseByok,
  onUpgrade,
}: QuotaExhaustedCardProps) {
  return (
    <div className="px-4 sm:px-6 pb-5 pt-2 shrink-0">
      <div className="max-w-3xl mx-auto rounded-2xl border border-amber-400/25 bg-amber-400/[0.06] p-4">
        <div className="flex items-start gap-3">
          <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-amber-400/30 bg-amber-400/10 text-amber-300">
            <Sparkles className="h-4 w-4" />
          </div>
          <div className="min-w-0">
            <p className="text-sm font-semibold text-slate-100">
              You&apos;ve used all {limit} free turns for this hour.
            </p>
            <p className="mt-1 text-xs leading-relaxed text-slate-400">
              Your progress is saved. The next free window opens{" "}
              {formatReset(resetAt)} — or keep going right now with your own key.
            </p>
          </div>
        </div>

        <div className="mt-3.5 flex flex-col gap-2 sm:flex-row sm:justify-end">
          <button
            type="button"
            onClick={onUseByok}
            className="flex h-9 items-center justify-center gap-1.5 rounded-lg bg-bamboo px-3.5 text-xs font-semibold text-obsidian transition-colors hover:bg-emerald-400"
          >
            <KeyRound className="h-3.5 w-3.5" />
            Use your own key
          </button>
          <button
            type="button"
            onClick={onUpgrade}
            className="flex h-9 items-center justify-center gap-1.5 rounded-lg border border-white/[0.12] bg-white/[0.05] px-3.5 text-xs font-medium text-slate-200 transition-colors hover:bg-white/[0.09]"
          >
            <Sparkles className="h-3.5 w-3.5 text-amber-300" />
            Upgrade
          </button>
        </div>
      </div>
    </div>
  );
}
