import type { StageKey } from "@/lib/types";

const ONBOARDING_SEEN_KEY = "designdojo_onboarding_seen_v1";
const STAGE_GUIDE_DISMISSED_KEY = "designdojo_stage_guide_dismissed_v1";

export interface StageGuideTip {
  heading: string;
  body: string;
}

export const STAGE_GUIDE_TIPS: Record<StageKey, StageGuideTip> = {
  CLARIFYING: {
    heading: "Clarify first",
    body: "Ask the Analyst about traffic, latency, and scope — hidden numbers are only shared when you ask, or pick a suggestion below.",
  },
  HIGH_LEVEL: {
    heading: "Outline the system",
    body: "Propose your core services and APIs, or open Workspace → Architecture to sketch components.",
  },
  DEEP_DIVE: {
    heading: "Defend your design",
    body: "Walk through storage, sharding, and failure handling. Check Workspace → Rubric to see which topics remain.",
  },
  WRAP_UP: {
    heading: "Review your scorecard",
    body: "Open your Belt Scorecard to inspect rubric scores and exact quotes from your session.",
  },
};

export function loadOnboardingSeen(): boolean {
  if (typeof window === "undefined") return true;
  try {
    return window.localStorage.getItem(ONBOARDING_SEEN_KEY) === "1";
  } catch {
    return true;
  }
}

export function saveOnboardingSeen(seen: boolean): void {
  if (typeof window === "undefined") return;
  try {
    if (seen) {
      window.localStorage.setItem(ONBOARDING_SEEN_KEY, "1");
    } else {
      window.localStorage.removeItem(ONBOARDING_SEEN_KEY);
    }
  } catch {
    // Ignore storage quota or private-mode restrictions.
  }
}

export function loadStageGuideDismissed(): boolean {
  if (typeof window === "undefined") return false;
  try {
    return window.localStorage.getItem(STAGE_GUIDE_DISMISSED_KEY) === "1";
  } catch {
    return false;
  }
}

export function saveStageGuideDismissed(dismissed: boolean): void {
  if (typeof window === "undefined") return;
  try {
    if (dismissed) {
      window.localStorage.setItem(STAGE_GUIDE_DISMISSED_KEY, "1");
    } else {
      window.localStorage.removeItem(STAGE_GUIDE_DISMISSED_KEY);
    }
  } catch {
    // Ignore storage quota or private-mode restrictions.
  }
}
