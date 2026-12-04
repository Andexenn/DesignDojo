import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { AccountMenu } from "./AccountMenu";

const USER = {
  user_id: "user-1",
  email: "dev@example.com",
  display_name: "Dev Candidate",
  created_at: "2026-12-04T00:00:00+00:00",
};

describe("AccountMenu", () => {
  it("shows the signed-in identity and signs out", () => {
    const onSignOut = vi.fn();
    render(
      <AccountMenu user={USER} onOpenAuth={vi.fn()} onSignOut={onSignOut} />
    );

    fireEvent.click(
      screen.getByRole("button", { name: /account menu for dev@example.com/i })
    );
    expect(screen.getByText("dev@example.com")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("menuitem", { name: /sign out/i }));
    expect(onSignOut).toHaveBeenCalledTimes(1);
  });

  it("offers save progress to a guest with an active interview", () => {
    const onOpenAuth = vi.fn();
    render(
      <AccountMenu user={null} saveProgress onOpenAuth={onOpenAuth} onSignOut={vi.fn()} />
    );

    fireEvent.click(screen.getByRole("button", { name: /save progress/i }));
    expect(onOpenAuth).toHaveBeenCalledWith("signup");
  });

  it("offers sign in when there is no active interview", () => {
    const onOpenAuth = vi.fn();
    render(<AccountMenu user={null} onOpenAuth={onOpenAuth} onSignOut={vi.fn()} />);

    fireEvent.click(screen.getByRole("button", { name: /^sign in$/i }));
    expect(onOpenAuth).toHaveBeenCalledWith("login");
  });
});