"use client";

import React, { useEffect, useState } from "react";
import {
  AlertCircle,
  Eye,
  EyeOff,
  Loader2,
  LogIn,
  ShieldCheck,
  UserPlus,
  X,
} from "lucide-react";

import {
  authenticate,
  type AuthMode,
  type AuthSession,
} from "@/lib/auth-session";

interface AuthModalProps {
  isOpen: boolean;
  initialMode?: AuthMode;
  onClose: () => void;
  /** May throw to keep the modal open (for example when adopting a guest session fails). */
  onAuthenticated: (session: AuthSession) => Promise<void> | void;
}

const COPY: Record<AuthMode, { title: string; subtitle: string; submit: string }> = {
  login: {
    title: "Welcome back",
    subtitle: "Sign in to keep your interviews, transcripts and scorecards.",
    submit: "Sign in",
  },
  signup: {
    title: "Save your progress",
    subtitle:
      "Create a free account to keep this interview and resume it on any device.",
    submit: "Create account",
  },
};

export function AuthModal({
  isOpen,
  initialMode = "login",
  onClose,
  onAuthenticated,
}: AuthModalProps) {
  const [mode, setMode] = useState<AuthMode>(initialMode);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  useEffect(() => {
    if (!isOpen) return;
    setMode(initialMode);
    setPassword("");
    setError(null);
    setShowPassword(false);
  }, [isOpen, initialMode]);

  useEffect(() => {
    if (!isOpen) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !isSubmitting) onClose();
    };
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [isOpen, isSubmitting, onClose]);

  if (!isOpen) return null;

  const copy = COPY[mode];

  const switchMode = (next: AuthMode) => {
    if (isSubmitting) return;
    setMode(next);
    setError(null);
  };

  const handleSubmit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (isSubmitting) return;
    setError(null);

    const cleanEmail = email.trim();
    if (!cleanEmail || !cleanEmail.includes("@")) {
      setError("Enter a valid email address.");
      return;
    }
    if (!password) {
      setError("Enter your password.");
      return;
    }
    if (mode === "signup" && password.length < 8) {
      setError("Use at least 8 characters for your password.");
      return;
    }

    setIsSubmitting(true);
    try {
      const session = await authenticate(mode, cleanEmail, password, displayName.trim());
      await onAuthenticated(session);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong. Try again.");
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-[80] bg-black/70 backdrop-blur-sm p-4 flex items-center justify-center"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget && !isSubmitting) onClose();
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="auth-modal-title"
        className="w-full max-w-md max-h-[92vh] overflow-y-auto rounded-2xl border border-white/[0.1] bg-[#0d111a] shadow-[0_28px_90px_rgba(0,0,0,0.65)] animate-dojo-scale-in"
      >
        <div className="p-5 sm:p-6">
          <div className="flex items-start justify-between gap-4">
            <div className="flex items-start gap-3 min-w-0">
              <div className="w-9 h-9 rounded-xl bg-torii/15 border border-torii/35 text-torii flex items-center justify-center shrink-0">
                {mode === "signup" ? (
                  <UserPlus className="w-4 h-4" />
                ) : (
                  <LogIn className="w-4 h-4" />
                )}
              </div>
              <div className="min-w-0">
                <h2
                  id="auth-modal-title"
                  className="text-base font-semibold text-slate-100 tracking-tight"
                >
                  {copy.title}
                </h2>
                <p className="text-xs text-slate-400 mt-1 leading-relaxed">{copy.subtitle}</p>
              </div>
            </div>
            <button
              type="button"
              onClick={onClose}
              disabled={isSubmitting}
              aria-label="Close"
              className="w-8 h-8 rounded-lg text-slate-500 hover:text-slate-200 hover:bg-white/[0.06] disabled:opacity-40 flex items-center justify-center shrink-0 transition-colors"
            >
              <X className="w-4 h-4" />
            </button>
          </div>

          <div className="mt-5 grid grid-cols-2 gap-1 p-1 rounded-xl bg-tatami border border-white/[0.07]">
            {(["login", "signup"] as const).map((option) => {
              const active = mode === option;
              return (
                <button
                  key={option}
                  type="button"
                  onClick={() => switchMode(option)}
                  aria-pressed={active}
                  className={`h-8 rounded-lg text-xs font-medium transition-colors ${
                    active
                      ? "bg-white/[0.09] text-white shadow-sm"
                      : "text-slate-400 hover:text-slate-200"
                  }`}
                >
                  {option === "login" ? "Sign in" : "Create account"}
                </button>
              );
            })}
          </div>

          <form onSubmit={handleSubmit} className="mt-4 space-y-3.5">
            {mode === "signup" && (
              <label className="block">
                <span className="block text-[11px] font-medium text-slate-400 mb-1.5">
                  Display name <span className="text-slate-600">(optional)</span>
                </span>
                <input
                  type="text"
                  value={displayName}
                  onChange={(event) => setDisplayName(event.target.value)}
                  maxLength={120}
                  autoComplete="nickname"
                  placeholder="How should the panel address you?"
                  className="w-full h-10 px-3 rounded-lg bg-obsidian/80 border border-white/[0.09] focus:border-torii/50 focus:ring-1 focus:ring-torii/30 text-sm text-slate-100 placeholder:text-slate-600 outline-none transition-colors"
                />
              </label>
            )}

            <label className="block">
              <span className="block text-[11px] font-medium text-slate-400 mb-1.5">Email</span>
              <input
                type="email"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                required
                autoFocus
                autoComplete="email"
                inputMode="email"
                placeholder="you@example.com"
                className="w-full h-10 px-3 rounded-lg bg-obsidian/80 border border-white/[0.09] focus:border-torii/50 focus:ring-1 focus:ring-torii/30 text-sm text-slate-100 placeholder:text-slate-600 outline-none transition-colors"
              />
            </label>

            <label className="block">
              <span className="block text-[11px] font-medium text-slate-400 mb-1.5">
                Password
              </span>
              <div className="relative">
                <input
                  type={showPassword ? "text" : "password"}
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  required
                  minLength={mode === "signup" ? 8 : 1}
                  autoComplete={mode === "signup" ? "new-password" : "current-password"}
                  placeholder={mode === "signup" ? "At least 8 characters" : "Your password"}
                  className="w-full h-10 pl-3 pr-10 rounded-lg bg-obsidian/80 border border-white/[0.09] focus:border-torii/50 focus:ring-1 focus:ring-torii/30 text-sm text-slate-100 placeholder:text-slate-600 outline-none transition-colors"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((prev) => !prev)}
                  aria-label={showPassword ? "Hide password" : "Show password"}
                  className="absolute right-1 top-1 w-8 h-8 rounded-md text-slate-500 hover:text-slate-200 flex items-center justify-center"
                >
                  {showPassword ? <EyeOff className="w-3.5 h-3.5" /> : <Eye className="w-3.5 h-3.5" />}
                </button>
              </div>
            </label>

            {error && (
              <div
                role="alert"
                className="flex items-start gap-2 px-3 py-2 rounded-lg bg-kumite/10 border border-kumite/30 text-[11px] text-rose-200"
              >
                <AlertCircle className="w-3.5 h-3.5 text-kumite shrink-0 mt-0.5" />
                <span>{error}</span>
              </div>
            )}

            <button
              type="submit"
              disabled={isSubmitting}
              className="w-full h-10 rounded-lg bg-torii hover:bg-orange-500 disabled:opacity-60 text-white text-sm font-semibold flex items-center justify-center gap-2 transition-colors shadow-[0_8px_24px_rgba(234,88,12,0.22)]"
            >
              {isSubmitting ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" />
                  <span>{mode === "signup" ? "Creating account..." : "Signing in..."}</span>
                </>
              ) : (
                <span>{copy.submit}</span>
              )}
            </button>
          </form>

          <div className="mt-4 flex items-center gap-2 text-[10px] text-slate-500 leading-relaxed">
            <ShieldCheck className="w-3.5 h-3.5 text-bamboo/80 shrink-0" />
            <span>
              Passwords are stored as salted scrypt hashes. Interviews stay linked to this
              account.
            </span>
          </div>

          <p className="mt-3 text-center text-[11px] text-slate-500">
            {mode === "login" ? (
              <>
                New to DesignDojo?{" "}
                <button
                  type="button"
                  onClick={() => switchMode("signup")}
                  className="text-torii hover:text-orange-400 font-medium"
                >
                  Create an account
                </button>
              </>
            ) : (
              <>
                Already have an account?{" "}
                <button
                  type="button"
                  onClick={() => switchMode("login")}
                  className="text-torii hover:text-orange-400 font-medium"
                >
                  Sign in
                </button>
              </>
            )}
          </p>
        </div>
      </div>
    </div>
  );
}