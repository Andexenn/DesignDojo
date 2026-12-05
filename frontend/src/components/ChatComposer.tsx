"use client";

import React, { useEffect, useRef, useState } from "react";
import {
  ArrowRightCircle,
  AtSign,
  Clock,
  Flag,
  MoreHorizontal,
  Send,
  X,
} from "lucide-react";
import { AGENTS, MENTIONABLE_AGENTS } from "@/lib/dojo-constants";
import type { StageKey, TurnAction } from "@/lib/types";

interface ChatComposerProps {
  value: string;
  onChange: (val: string) => void;
  onSend: (customMessage?: string, action?: TurnAction) => void;
  disabled: boolean;
  busy: boolean;
  queued: string[];
  onRemoveQueued: (index: number) => void;
  stage: StageKey;
  needsProvisionalConfirm: boolean;
}

export function ChatComposer({
  value,
  onChange,
  onSend,
  disabled,
  busy,
  queued,
  onRemoveQueued,
  stage,
  needsProvisionalConfirm,
}: ChatComposerProps) {
  const [showMentions, setShowMentions] = useState(false);
  const [showActions, setShowActions] = useState(false);
  const [mentionIdx, setMentionIdx] = useState(0);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  // Auto-grow textarea smoothly
  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 140)}px`;
  }, [value]);

  // Open @mention menu automatically when user types "@" at end of input
  useEffect(() => {
    const match = value.match(/(?:^|\s)@([a-z_]*)$/i);
    if (match) {
      setShowMentions(true);
      setMentionIdx(0);
    } else {
      setShowMentions(false);
    }
  }, [value]);

  const mentionQuery = (value.match(/(?:^|\s)@([a-z_]*)$/i)?.[1] || "").toLowerCase();
  const filteredMentions = MENTIONABLE_AGENTS.filter((id) => {
    const a = AGENTS[id];
    return (
      id.includes(mentionQuery) ||
      a.shortName.toLowerCase().includes(mentionQuery) ||
      a.mention.toLowerCase().includes(mentionQuery)
    );
  });

  const insertMention = (mention: string) => {
    const replaced = value.replace(/(^|\s)@[a-z_]*$/i, `$1${mention} `);
    const next = replaced === value ? `${value}${value && !value.endsWith(" ") ? " " : ""}${mention} ` : replaced;
    onChange(next);
    setShowMentions(false);
    textareaRef.current?.focus();
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (showMentions && filteredMentions.length > 0) {
      if (e.key === "ArrowDown") {
        e.preventDefault();
        setMentionIdx((i) => (i + 1) % filteredMentions.length);
        return;
      }
      if (e.key === "ArrowUp") {
        e.preventDefault();
        setMentionIdx((i) => (i - 1 + filteredMentions.length) % filteredMentions.length);
        return;
      }
      if (e.key === "Enter" || e.key === "Tab") {
        e.preventDefault();
        insertMention(AGENTS[filteredMentions[mentionIdx]].mention);
        return;
      }
      if (e.key === "Escape") {
        setShowMentions(false);
        return;
      }
    }

    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      if (!disabled && value.trim()) {
        onSend();
      }
    }
  };

  const placeholderByStage: Record<StageKey, string> = {
    CLARIFYING: "Ask about scale, constraints, or scope...",
    HIGH_LEVEL: "Outline your core services and data flow...",
    DEEP_DIVE: "Defend storage, partitioning, or failure handling...",
    WRAP_UP: "Ask about your scorecard or final feedback...",
  };
  const placeholder = busy
    ? "Queue a follow-up; it sends when this answer finishes..."
    : placeholderByStage[stage];

  return (
    <div className="px-4 sm:px-6 pb-5 pt-2 shrink-0">
      <div className="max-w-3xl mx-auto relative">
        {/* Contextual Provisional Wrap-Up Confirmation Pill (Only shown when Moderator asks) */}
        {needsProvisionalConfirm && !disabled && !busy && (
          <div className="mb-2.5 flex items-center justify-end animate-dojo-fade-up">
            <button
              type="button"
              onClick={() => onSend("Confirm provisional wrap-up", "confirm_provisional")}
              className="px-3.5 py-1.5 rounded-full bg-amber-500/15 hover:bg-amber-500/25 border border-amber-500/40 text-xs font-medium text-amber-300 transition-colors"
            >
              Confirm Provisional Wrap-Up
            </button>
          </div>
        )}

        {/* @mention Popover */}
        {showMentions && filteredMentions.length > 0 && (
          <div className="absolute bottom-full left-0 mb-2 w-72 rounded-xl bg-elevated border border-white/[0.1] shadow-2xl p-1.5 z-30 animate-dojo-scale-in">
            {filteredMentions.map((id, idx) => {
              const a = AGENTS[id];
              const Icon = a.icon;
              return (
                <button
                  key={id}
                  type="button"
                  onMouseDown={(e) => {
                    e.preventDefault();
                    insertMention(a.mention);
                  }}
                  className={`w-full px-2.5 py-2 rounded-lg flex items-center gap-2.5 text-left transition-colors ${
                    idx === mentionIdx ? "bg-white/[0.08]" : "hover:bg-white/[0.04]"
                  }`}
                >
                  <div
                    className={`w-6 h-6 rounded-md border flex items-center justify-center shrink-0 ${a.crestClass}`}
                  >
                    <Icon className="w-3.5 h-3.5" />
                  </div>
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5">
                      <span className="text-xs font-medium text-slate-100">{a.mention}</span>
                      <span className={`text-[10px] ${a.accentText}`}>{a.shortName}</span>
                    </div>
                    <p className="text-[11px] text-slate-500 truncate">{a.focus}</p>
                  </div>
                </button>
              );
            })}
          </div>
        )}

        {/* Explicit Stage Actions Popover (Zero Clutter Until Clicked) */}
        {showActions && (
          <div className="absolute bottom-full right-0 mb-2 w-52 rounded-xl bg-elevated border border-white/[0.1] shadow-2xl p-1.5 z-30 animate-dojo-scale-in">
            {stage !== "WRAP_UP" && (
              <button
                type="button"
                disabled={disabled || busy}
                onClick={() => {
                  setShowActions(false);
                  onSend("", "advance_stage");
                }}
                className="w-full px-3 py-2 rounded-lg hover:bg-white/[0.06] text-xs text-slate-200 flex items-center gap-2 transition-colors disabled:opacity-50"
              >
                <ArrowRightCircle className="w-3.5 h-3.5 text-katana" />
                <span>Advance stage</span>
              </button>
            )}
            {stage !== "WRAP_UP" && (
              <button
                type="button"
                disabled={disabled || busy}
                onClick={() => {
                  setShowActions(false);
                  onSend("", "request_wrap_up");
                }}
                className="w-full px-3 py-2 rounded-lg hover:bg-white/[0.06] text-xs text-slate-200 flex items-center gap-2 transition-colors disabled:opacity-50"
              >
                <Flag className="w-3.5 h-3.5 text-amber-400" />
                <span>Request wrap-up</span>
              </button>
            )}
          </div>
        )}

        {/* Queued follow-ups (drained one at a time after the current answer) */}
        {queued.length > 0 && (
          <div className="mb-2 flex flex-wrap items-center gap-1.5 animate-dojo-fade-in">
            <span className="inline-flex items-center gap-1 text-[10px] font-mono uppercase tracking-wider text-slate-500">
              <Clock className="w-3 h-3" />
              Queued
            </span>
            {queued.map((question, index) => (
              <span
                key={`${index}-${question.slice(0, 12)}`}
                className="inline-flex max-w-full items-center gap-1 rounded-full border border-white/[0.1] bg-white/[0.05] py-1 pl-2.5 pr-1.5 text-[11px] text-slate-300"
              >
                <span className="max-w-[220px] truncate">{question}</span>
                <button
                  type="button"
                  aria-label={`Remove queued question: ${question}`}
                  onClick={() => onRemoveQueued(index)}
                  className="flex h-4 w-4 items-center justify-center rounded-full text-slate-500 transition-colors hover:bg-white/[0.1] hover:text-slate-200"
                >
                  <X className="w-2.5 h-2.5" />
                </button>
              </span>
            ))}
          </div>
        )}

        {/* Main Input Box */}
        <div className="flex items-end gap-2 bg-tatami/90 border border-white/[0.09] focus-within:border-white/[0.22] focus-within:bg-tatami rounded-2xl px-3 py-2.5 transition-all duration-150 shadow-[0_8px_32px_rgba(0,0,0,0.35)]">
          <button
            type="button"
            disabled={disabled || busy}
            onClick={() => {
              setShowActions(false);
              setShowMentions((prev) => !prev);
              textareaRef.current?.focus();
            }}
            className="w-8 h-8 rounded-lg hover:bg-white/[0.06] text-slate-500 hover:text-katana flex items-center justify-center shrink-0 transition-colors disabled:opacity-40"
            title="Direct question with @mention"
          >
            <AtSign className="w-4 h-4" />
          </button>

          <textarea
            ref={textareaRef}
            rows={1}
            value={value}
            onChange={(e) => onChange(e.target.value)}
            onKeyDown={handleKeyDown}
            disabled={disabled}
            placeholder={placeholder}
            aria-label={busy ? "Queue a follow-up question" : "Message"}
            className="flex-1 bg-transparent text-sm text-slate-100 placeholder-slate-500 focus:outline-none resize-none py-1.5 leading-relaxed max-h-36"
          />

          {stage !== "WRAP_UP" && (
            <button
              type="button"
              disabled={disabled || busy}
              onClick={() => {
                setShowMentions(false);
                setShowActions((prev) => !prev);
              }}
              className={`w-8 h-8 rounded-lg flex items-center justify-center shrink-0 transition-colors disabled:opacity-40 ${
                showActions
                  ? "bg-white/[0.08] text-slate-200"
                  : "hover:bg-white/[0.06] text-slate-500 hover:text-slate-300"
              }`}
              title="Stage controls"
            >
              <MoreHorizontal className="w-4 h-4" />
            </button>
          )}

          <button
            type="button"
            disabled={disabled || !value.trim()}
            onClick={() => onSend()}
            className={`w-9 h-9 rounded-xl flex items-center justify-center shrink-0 transition-all duration-150 active:scale-95 ${
              busy
                ? "bg-katana/20 hover:bg-katana/30 text-katana disabled:bg-white/[0.05] disabled:text-slate-600"
                : "bg-torii hover:bg-orange-500 text-white disabled:bg-white/[0.05] disabled:text-slate-600"
            }`}
            title={busy ? "Queue question (Enter)" : "Send (Enter)"}
            aria-label={busy ? "Queue question" : "Send message"}
          >
            {busy ? <Clock className="w-4 h-4" /> : <Send className="w-4 h-4" />}
          </button>
        </div>
      </div>
    </div>
  );
}
