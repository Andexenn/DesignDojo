import type { InterviewStatePayload } from "./types";

/** Chips rendered above the composer; kept short so they fit one row. */
export const MAX_SUGGESTIONS = 4;
export const MAX_SUGGESTION_CHARS = 48;

/**
 * Reads the engine-provided quick replies from `state.route.suggested_replies`.
 *
 * The backend computes them deterministically from the stage and banked
 * requirements, so the client only validates and de-duplicates untrusted JSON
 * instead of re-deriving the interview rules.
 */
export function readSuggestedReplies(
  state: InterviewStatePayload | null | undefined
): string[] {
  const raw = state?.route?.suggested_replies;
  if (!Array.isArray(raw)) return [];
  const chips: string[] = [];
  for (const item of raw) {
    if (typeof item !== "string") continue;
    const text = item.trim().replace(/\s+/g, " ");
    if (!text || text.length > MAX_SUGGESTION_CHARS) continue;
    if (chips.some((chip) => chip.toLowerCase() === text.toLowerCase())) continue;
    chips.push(text);
    if (chips.length >= MAX_SUGGESTIONS) break;
  }
  return chips;
}
