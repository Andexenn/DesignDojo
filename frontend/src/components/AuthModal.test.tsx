import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { authenticate, type AuthSession } from "@/lib/auth-session";

import { AuthModal } from "./AuthModal";

vi.mock("@/lib/auth-session", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/auth-session")>();
  return { ...actual, authenticate: vi.fn() };
});

const SESSION: AuthSession = {
  access_token: "access-token",
  refresh_token: "refresh-token",
  token_type: "bearer",
  expires_in: 900,
  user: {
    user_id: "user-1",
    email: "new@example.com",
    display_name: "New Candidate",
    created_at: "2026-12-04T00:00:00+00:00",
  },
};

describe("AuthModal", () => {
  const mockedAuthenticate = vi.mocked(authenticate);

  beforeEach(() => {
    mockedAuthenticate.mockReset();
  });

  it("creates an account and hands the session back", async () => {
    mockedAuthenticate.mockResolvedValue(SESSION);
    const onAuthenticated = vi.fn();
    render(
      <AuthModal
        isOpen
        initialMode="signup"
        onClose={vi.fn()}
        onAuthenticated={onAuthenticated}
      />
    );

    fireEvent.change(screen.getByLabelText(/display name/i), {
      target: { value: "New Candidate" },
    });
    fireEvent.change(screen.getByLabelText(/email/i), {
      target: { value: "new@example.com" },
    });
    fireEvent.change(screen.getByLabelText(/^password$/i), {
      target: { value: "password123" },
    });
    fireEvent.submit(screen.getByLabelText(/email/i).closest("form") as HTMLFormElement);

    await waitFor(() => {
      expect(mockedAuthenticate).toHaveBeenCalledWith(
        "signup",
        "new@example.com",
        "password123",
        "New Candidate"
      );
    });
    expect(onAuthenticated).toHaveBeenCalledWith(SESSION);
  });

  it("validates the password locally before calling the API", async () => {
    const onAuthenticated = vi.fn();
    render(
      <AuthModal
        isOpen
        initialMode="signup"
        onClose={vi.fn()}
        onAuthenticated={onAuthenticated}
      />
    );

    fireEvent.change(screen.getByLabelText(/email/i), {
      target: { value: "new@example.com" },
    });
    fireEvent.change(screen.getByLabelText(/^password$/i), {
      target: { value: "short" },
    });
    fireEvent.submit(screen.getByLabelText(/email/i).closest("form") as HTMLFormElement);

    expect(await screen.findByRole("alert")).toHaveTextContent(/at least 8 characters/i);
    expect(mockedAuthenticate).not.toHaveBeenCalled();
    expect(onAuthenticated).not.toHaveBeenCalled();
  });

  it("drops the retired security note and trims the bottom padding", () => {
    render(<AuthModal isOpen onClose={vi.fn()} onAuthenticated={vi.fn()} />);

    expect(screen.queryByText(/salted scrypt/i)).not.toBeInTheDocument();
    expect(screen.getByText(/new to designdojo/i)).toBeInTheDocument();
    const dialog = screen.getByRole("dialog");
    expect(dialog.firstElementChild).toHaveClass("pt-6", "pb-4");
  });

  it("surfaces server errors and stays open", async () => {
    mockedAuthenticate.mockRejectedValue(new Error("An account with this email already exists."));
    const onAuthenticated = vi.fn();
    render(
      <AuthModal
        isOpen
        initialMode="signup"
        onClose={vi.fn()}
        onAuthenticated={onAuthenticated}
      />
    );

    fireEvent.change(screen.getByLabelText(/email/i), {
      target: { value: "new@example.com" },
    });
    fireEvent.change(screen.getByLabelText(/^password$/i), {
      target: { value: "password123" },
    });
    fireEvent.submit(screen.getByLabelText(/email/i).closest("form") as HTMLFormElement);

    expect(await screen.findByRole("alert")).toHaveTextContent(/already exists/i);
    expect(onAuthenticated).not.toHaveBeenCalled();
  });
});