"use client";

import { Clock } from "lucide-react";

export function formatReset(resetAt: number): string {
  const seconds = Math.ceil(resetAt - Date.now() / 1000);
  if (seconds <= 0) return "soon";
  const minutes = Math.ceil(seconds / 60);
  if (minutes < 60) return `in ${minutes}m`;
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  return rest ? `in ${hours}h ${rest}m` : `in ${hours}h`;
}

interface UsageMeterProps {
  remaining: number;
  limit: number;
  resetAt: number;
}

/** Compact, always-visible free-tier runway shown above the composer. */
export function UsageMeter({ remaining, limit, resetAt }: UsageMeterProps) {
  const safeLimit = Math.max(1, limit);
  const pct = Math.max(0, Math.min(100, (remaining / safeLimit) * 100));
  const nearLimit = remaining <= Math.max(2, Math.ceil(safeLimit * 0.25));

  return (
    <div
      data-testid="usage-meter"
      data-near-limit={nearLimit ? "true" : "false"}
      className={`mb-1.5 flex items-center gap-2 text-[10px] font-mono ${
        nearLimit ? "text-amber-300" : "text-slate-500"
      }`}
      title={`${remaining} of ${limit} free turns left this hour`}
    >
      <div className="h-1 w-14 overflow-hidden rounded-full bg-white/[0.08]">
        <div
          className={`h-full rounded-full transition-all duration-300 ${
            nearLimit ? "bg-amber-400" : "bg-bamboo/70"
          }`}
          style={{ width: `${pct}%` }}
        />
      </div>
      <span>
        {remaining} of {limit} turns left
      </span>
      <span className="hidden sm:inline-flex items-center gap-1 text-slate-600">
        <Clock className="h-2.5 w-2.5" />
        resets {formatReset(resetAt)}
      </span>
    </div>
  );
}
