import { afterEach, describe, expect, it } from "vitest";

import {
  loadOnboardingSeen,
  loadStageGuideDismissed,
  saveOnboardingSeen,
  saveStageGuideDismissed,
  STAGE_GUIDE_TIPS,
} from "./onboarding";

describe("onboarding storage", () => {
  afterEach(() => {
    window.localStorage.clear();
  });

  it("defaults to unseen onboarding and visible stage tips on first visit", () => {
    expect(loadOnboardingSeen()).toBe(false);
    expect(loadStageGuideDismissed()).toBe(false);
  });

  it("persists and resets onboarding seen state", () => {
    saveOnboardingSeen(true);
    expect(loadOnboardingSeen()).toBe(true);

    saveOnboardingSeen(false);
    expect(loadOnboardingSeen()).toBe(false);
  });

  it("persists and resets stage guide dismissal", () => {
    saveStageGuideDismissed(true);
    expect(loadStageGuideDismissed()).toBe(true);

    saveStageGuideDismissed(false);
    expect(loadStageGuideDismissed()).toBe(false);
  });

  it("provides guidance for every interview stage", () => {
    expect(STAGE_GUIDE_TIPS.CLARIFYING.heading).toBeTruthy();
    expect(STAGE_GUIDE_TIPS.HIGH_LEVEL.heading).toBeTruthy();
    expect(STAGE_GUIDE_TIPS.DEEP_DIVE.heading).toBeTruthy();
    expect(STAGE_GUIDE_TIPS.WRAP_UP.heading).toBeTruthy();
  });
});
