"use client";

import React, { useEffect, useRef, useState } from "react";
import { Bookmark, ChevronDown, LogIn, LogOut } from "lucide-react";

import type { AuthUser } from "@/lib/auth-session";

interface AccountMenuProps {
  user: AuthUser | null;
  /** Signed-out guest with an active interview: turn the trigger into "Save progress". */
  saveProgress?: boolean;
  size?: "sm" | "md";
  onOpenAuth: (mode: "login" | "signup") => void;
  onSignOut: () => void;
}

function initialsOf(user: AuthUser): string {
  const source = (user.display_name || user.email || "?").trim();
  const parts = source.split(/[\s@._-]+/).filter(Boolean);
  if (parts.length >= 2) {
    return (parts[0][0] + parts[1][0]).toUpperCase();
  }
  return source.slice(0, 2).toUpperCase();
}

export function AccountMenu({
  user,
  saveProgress = false,
  size = "sm",
  onOpenAuth,
  onSignOut,
}: AccountMenuProps) {
  const [isOpen, setIsOpen] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);
  const heightClass = size === "md" ? "h-9" : "h-8";

  useEffect(() => {
    if (!isOpen) return;
    const onPointerDown = (event: PointerEvent) => {
      if (!containerRef.current?.contains(event.target as Node)) {
        setIsOpen(false);
      }
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setIsOpen(false);
    };
    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [isOpen]);

  if (!user) {
    const handleClick = () => onOpenAuth(saveProgress ? "signup" : "login");
    const Icon = saveProgress ? Bookmark : LogIn;
    return (
      <button
        type="button"
        onClick={handleClick}
        title={
          saveProgress
            ? "Create an account to keep this interview"
            : "Sign in to your account"
        }
        aria-label={saveProgress ? "Save progress" : "Sign in"}
        className={`${heightClass} px-2.5 rounded-lg border text-xs flex items-center gap-1.5 transition-colors duration-150 ${
          saveProgress
            ? "border-amber-500/30 bg-amber-500/[0.07] text-amber-200 hover:bg-amber-500/[0.14] font-medium"
            : "border-white/[0.07] bg-white/[0.03] text-slate-400 hover:bg-white/[0.07] hover:text-slate-200"
        }`}
      >
        <Icon className="w-3.5 h-3.5" />
        {saveProgress ? (
          <>
            <span className="hidden sm:inline">Save progress</span>
            <span className="sm:hidden">Save</span>
          </>
        ) : (
          <span>Sign in</span>
        )}
      </button>
    );
  }

  return (
    <div ref={containerRef} className="relative">
      <button
        type="button"
        onClick={() => setIsOpen((prev) => !prev)}
        aria-haspopup="menu"
        aria-expanded={isOpen}
        aria-label={`Account menu for ${user.email}`}
        title={`Signed in as ${user.email}`}
        className={`${heightClass} pl-1 pr-1.5 sm:pr-2 rounded-lg border border-white/[0.07] bg-white/[0.03] hover:bg-white/[0.07] text-slate-300 flex items-center gap-1.5 transition-colors duration-150`}
      >
        <span className="w-6 h-6 rounded-md bg-torii/15 border border-torii/35 text-torii text-[10px] font-semibold flex items-center justify-center">
          {initialsOf(user)}
        </span>
        <span className="hidden md:inline max-w-[140px] truncate text-xs">
          {user.display_name || user.email}
        </span>
        <ChevronDown
          className={`w-3 h-3 text-slate-500 transition-transform duration-150 ${
            isOpen ? "rotate-180" : ""
          }`}
        />
      </button>

      {isOpen && (
        <div
          role="menu"
          aria-label="Account"
          className="absolute right-0 top-[calc(100%+8px)] w-64 rounded-xl border border-white/[0.1] bg-[#0d111a] shadow-[0_18px_50px_rgba(0,0,0,0.55)] p-1.5 z-50 animate-dojo-scale-in"
        >
          <div className="px-2.5 py-2.5">
            <div className="flex items-center gap-2.5 min-w-0">
              <span className="w-8 h-8 rounded-lg bg-torii/15 border border-torii/35 text-torii text-[11px] font-semibold flex items-center justify-center shrink-0">
                {initialsOf(user)}
              </span>
              <div className="min-w-0">
                <p className="text-xs font-semibold text-slate-100 truncate">
                  {user.display_name || user.email}
                </p>
                <p className="text-[11px] text-slate-500 truncate">{user.email}</p>
              </div>
            </div>
            <p className="mt-2 font-mono text-[10px] uppercase tracking-[0.14em] text-slate-600">
              Signed in
            </p>
          </div>
          <div className="h-px bg-white/[0.07] my-1" />
          <button
            type="button"
            role="menuitem"
            onClick={() => {
              setIsOpen(false);
              onSignOut();
            }}
            className="w-full h-9 px-2.5 rounded-lg text-xs text-rose-300 hover:bg-rose-500/10 flex items-center gap-2 transition-colors"
          >
            <LogOut className="w-3.5 h-3.5" />
            <span>Sign out</span>
          </button>
        </div>
      )}
    </div>
  );
}