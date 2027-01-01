import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { WelcomeGuideModal } from "./WelcomeGuideModal";

describe("WelcomeGuideModal", () => {
  it("renders the three-step walkthrough and launches the starter kata", () => {
    const onClose = vi.fn();
    const onStartStarter = vi.fn();

    render(
      <WelcomeGuideModal
        isOpen
        deploymentMode="cloud"
        onClose={onClose}
        onStartStarter={onStartStarter}
      />
    );

    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(screen.getByText(/How DesignDojo works/i)).toBeInTheDocument();
    expect(screen.getByText("01")).toBeInTheDocument();
    expect(screen.getByText("02")).toBeInTheDocument();
    expect(screen.getByText("03")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /start url shortener/i }));
    expect(onStartStarter).toHaveBeenCalledWith("url-shortener");

    fireEvent.click(screen.getByRole("button", { name: /browse problems/i }));
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("shows a safe Back to session CTA when opened mid-interview", () => {
    const onClose = vi.fn();
    const onStartStarter = vi.fn();

    render(
      <WelcomeGuideModal
        isOpen
        inSession
        onClose={onClose}
        onStartStarter={onStartStarter}
      />
    );

    expect(screen.queryByRole("button", { name: /start url shortener/i })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /back to session/i }));
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("surfaces a Configure model shortcut for unconfigured local deployments", () => {
    const onClose = vi.fn();
    const onOpenSettings = vi.fn();

    render(
      <WelcomeGuideModal
        isOpen
        deploymentMode="local"
        needsLocalSetup
        onClose={onClose}
        onOpenSettings={onOpenSettings}
      />
    );

    fireEvent.click(screen.getByRole("button", { name: /configure model/i }));
    expect(onClose).toHaveBeenCalledTimes(1);
    expect(onOpenSettings).toHaveBeenCalledTimes(1);
  });

  it("closes on Escape", () => {
    const onClose = vi.fn();
    render(<WelcomeGuideModal isOpen onClose={onClose} />);

    fireEvent.keyDown(window, { key: "Escape" });
    expect(onClose).toHaveBeenCalledTimes(1);
  });
});
