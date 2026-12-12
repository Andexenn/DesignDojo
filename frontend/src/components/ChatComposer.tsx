"use client";

import React, { useEffect, useRef, useState } from "react";
import {
  ArrowRightCircle,
  AtSign,
  Clock,
  Flag,
  ImagePlus,
  Mic,
  MicOff,
  MoreHorizontal,
  Send,
  Sparkles,
  X,
} from "lucide-react";
import { formatFileSize } from "@/components/AttachmentLightbox";
import { useDictation } from "@/hooks/useDictation";
import { AGENTS, MENTIONABLE_AGENTS } from "@/lib/dojo-constants";
import { formatCompactTokens } from "@/lib/format";
import type { ImageAttachment, PreviewableImage, StageKey, TurnAction } from "@/lib/types";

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
  /** Engine-derived quick replies; clicking one sends it as the candidate turn. */
  suggestions?: string[];
  attachment?: ImageAttachment | null;
  onAttachmentChange?: (attachment: ImageAttachment | null) => void;
  onPreviewAttachment?: (image: PreviewableImage) => void;
  contextTokens?: number;
  sessionTokensUsed?: number;
  maxSessionTokens?: number;
  /** Messages currently inside the active context window (tooltip detail). */
  contextMessages?: number;
  /** Rolling compaction count for this session (tooltip detail). */
  compactionCount?: number;
  /** BCP-47 language for browser dictation. Defaults to the browser locale. */
  dictationLang?: string;
}

interface SlashCommand {
  id: string;
  label: string;
  hint: string;
  compose?: string;
  action?: TurnAction;
}

const SLASH_COMMANDS: SlashCommand[] = [
  {
    id: "estimate",
    label: "/estimate",
    hint: "Compose a capacity estimate request",
    compose: "Estimate peak QPS, storage and bandwidth for this design: ",
  },
  {
    id: "diagram",
    label: "/diagram",
    hint: "Compose a component and data-flow walkthrough",
    compose: "Walk through the core components and data flow for this design: ",
  },
  {
    id: "hint",
    label: "/hint",
    hint: "Ask for a nudge without the answer",
    compose: "Give me a hint about what I'm missing, without revealing the architecture: ",
  },
  {
    id: "wrap-up",
    label: "/wrap-up",
    hint: "Request the final scorecard",
    action: "request_wrap_up",
  },
];

const ACCEPTED_IMAGE_TYPES = new Set(["image/png", "image/jpeg", "image/webp"]);
const MAX_IMAGE_BYTES = 4 * 1024 * 1024;

function extensionFor(mediaType: string): string {
  if (mediaType === "image/jpeg") return "jpg";
  if (mediaType === "image/webp") return "webp";
  return "png";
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
  suggestions = [],
  attachment = null,
  onAttachmentChange,
  onPreviewAttachment,
  contextTokens,
  sessionTokensUsed,
  maxSessionTokens,
  contextMessages,
  compactionCount,
  dictationLang,
}: ChatComposerProps) {
  const [showMentions, setShowMentions] = useState(false);
  const [showActions, setShowActions] = useState(false);
  const [showCommands, setShowCommands] = useState(false);
  const [mentionIdx, setMentionIdx] = useState(0);
  const [commandIdx, setCommandIdx] = useState(0);
  const [attachError, setAttachError] = useState<string | null>(null);
  const [isDragging, setIsDragging] = useState(false);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const stageMenuRef = useRef<HTMLDivElement>(null);

  // Browser dictation: final phrases are appended to the controlled value so the
  // candidate can dictate, edit by hand, and dictate again.
  const dictation = useDictation({
    lang: dictationLang,
    disabled: disabled || busy,
    onTranscript: (phrase) => {
      const current = value.trimEnd();
      const separator = current.length > 0 ? " " : "";
      onChange(`${current}${separator}${phrase}`);
    },
  });

  // Dismiss the stage menu on outside click or Escape, like any real popover.
  useEffect(() => {
    if (!showActions) return;
    const onPointerDown = (event: MouseEvent | TouchEvent) => {
      if (!stageMenuRef.current?.contains(event.target as Node)) setShowActions(false);
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setShowActions(false);
    };
    document.addEventListener("mousedown", onPointerDown);
    document.addEventListener("touchstart", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onPointerDown);
      document.removeEventListener("touchstart", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [showActions]);

  // Auto-grow textarea smoothly
  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 140)}px`;
  }, [value]);

  // Open command menu when the input ends with a slash token; close it otherwise.
  useEffect(() => {
    if (/(?:^|\s)\/[a-z-]*$/i.test(value)) {
      setShowCommands(true);
      setShowMentions(false);
      setCommandIdx(0);
    } else {
      setShowCommands(false);
    }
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

  const commandQuery = (value.match(/(?:^|\s)\/([a-z-]*)$/i)?.[1] || "").toLowerCase();
  const filteredCommands = SLASH_COMMANDS.filter(
    (command) =>
      command.id.startsWith(commandQuery) ||
      command.label.toLowerCase().includes(commandQuery)
  );

  const insertMention = (mention: string) => {
    const replaced = value.replace(/(^|\s)@[a-z_]*$/i, `$1${mention} `);
    const next = replaced === value ? `${value}${value && !value.endsWith(" ") ? " " : ""}${mention} ` : replaced;
    onChange(next);
    setShowMentions(false);
    textareaRef.current?.focus();
  };

  const chooseCommand = (command: SlashCommand) => {
    setShowCommands(false);
    if (command.action) {
      if (!disabled && !busy) onSend("", command.action);
      return;
    }
    if (!command.compose) return;
    const replaced = value.replace(/(^|\s)\/[a-z-]*$/i, `$1${command.compose}`);
    const next = replaced === value ? `${value}${command.compose}` : replaced;
    onChange(next);
    textareaRef.current?.focus();
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (showCommands && filteredCommands.length > 0) {
      if (e.key === "ArrowDown") {
        e.preventDefault();
        setCommandIdx((i) => (i + 1) % filteredCommands.length);
        return;
      }
      if (e.key === "ArrowUp") {
        e.preventDefault();
        setCommandIdx((i) => (i - 1 + filteredCommands.length) % filteredCommands.length);
        return;
      }
      if (e.key === "Enter" || e.key === "Tab") {
        e.preventDefault();
        chooseCommand(filteredCommands[commandIdx]);
        return;
      }
      if (e.key === "Escape") {
        setShowCommands(false);
        return;
      }
    }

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
        dictation.stop();
        onSend();
      }
    }
  };

  const readImageFile = (file: File | null | undefined) => {
    if (!file || !onAttachmentChange) return;
    if (!ACCEPTED_IMAGE_TYPES.has(file.type)) {
      setAttachError("Use a PNG, JPEG or WebP image.");
      return;
    }
    if (file.size > MAX_IMAGE_BYTES) {
      setAttachError("Images must be 4 MB or smaller.");
      return;
    }
    const reader = new FileReader();
    reader.onload = () => {
      if (typeof reader.result !== "string") return;
      onAttachmentChange({
        name: file.name || `pasted-diagram.${extensionFor(file.type)}`,
        media_type: file.type,
        data_url: reader.result,
        file,
        size_bytes: file.size,
      });
      setAttachError(null);
    };
    reader.onerror = () => setAttachError("Could not read that image.");
    reader.readAsDataURL(file);
  };

  const handlePaste = (e: React.ClipboardEvent<HTMLTextAreaElement>) => {
    const image = Array.from(e.clipboardData?.files || []).find((file) =>
      file.type.startsWith("image/")
    );
    if (image) {
      e.preventDefault();
      readImageFile(image);
    }
  };

  const handleDrop = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setIsDragging(false);
    const image = Array.from(e.dataTransfer?.files || []).find((file) =>
      file.type.startsWith("image/")
    );
    readImageFile(image);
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

  const sessionUsed = sessionTokensUsed ?? 0;
  const sessionMax = maxSessionTokens ?? 0;
  const sessionPct =
    sessionMax > 0 ? Math.min(100, Math.round((sessionUsed / sessionMax) * 100)) : 0;
  const barColor =
    sessionPct >= 90 ? "bg-kumite" : sessionPct >= 75 ? "bg-amber-400" : "bg-slate-500";
  const sessionTitle =
    sessionMax > 0
      ? [
          `Session budget: ${sessionUsed.toLocaleString()} / ${sessionMax.toLocaleString()} tokens used (${sessionPct}%, ${100 - sessionPct}% left)`,
          `Latest prompt: ${(contextTokens ?? 0).toLocaleString()} tokens`,
          contextMessages ? `${contextMessages} messages in context` : null,
          compactionCount ? `compacted ×${compactionCount}` : null,
        ]
          .filter(Boolean)
          .join(" · ")
      : "";

  return (
    <div className="px-4 sm:px-6 pb-5 pt-2 shrink-0">
      <div
        className="max-w-3xl mx-auto relative"
        onDragOver={(event) => {
          if (Array.from(event.dataTransfer?.types || []).includes("Files")) {
            event.preventDefault();
            setIsDragging(true);
          }
        }}
        onDragLeave={() => setIsDragging(false)}
        onDrop={handleDrop}
      >
        {isDragging && (
          <div className="pointer-events-none absolute inset-0 z-20 rounded-2xl border-2 border-dashed border-katana/60 bg-katana/10 flex items-center justify-center">
            <span className="text-xs font-medium text-katana">
              Drop an image to attach it
            </span>
          </div>
        )}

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

        {/* Slash command Popover */}
        {showCommands && filteredCommands.length > 0 && (
          <div
            role="listbox"
            aria-label="Slash commands"
            className="absolute bottom-full left-0 mb-2 w-80 max-w-full rounded-xl bg-elevated border border-white/[0.1] shadow-2xl p-1.5 z-30 animate-dojo-scale-in"
          >
            {filteredCommands.map((command, idx) => (
              <button
                key={command.id}
                type="button"
                role="option"
                aria-selected={idx === commandIdx}
                onMouseDown={(e) => {
                  e.preventDefault();
                  chooseCommand(command);
                }}
                className={`w-full px-2.5 py-2 rounded-lg flex items-start gap-2.5 text-left transition-colors ${
                  idx === commandIdx ? "bg-white/[0.08]" : "hover:bg-white/[0.04]"
                }`}
              >
                <div className="w-6 h-6 rounded-md border border-white/[0.1] bg-white/[0.04] flex items-center justify-center shrink-0">
                  {command.action ? (
                    <Flag className="w-3.5 h-3.5 text-amber-400" />
                  ) : (
                    <Sparkles className="w-3.5 h-3.5 text-katana" />
                  )}
                </div>
                <div className="min-w-0">
                  <div className="text-xs font-medium text-slate-100 font-mono">
                    {command.label}
                  </div>
                  <p className="text-[11px] text-slate-500 truncate">{command.hint}</p>
                </div>
              </button>
            ))}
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

        {/* Engine-derived quick replies: click instead of typing the next move */}
        {suggestions.length > 0 &&
          !disabled &&
          !busy &&
          !needsProvisionalConfirm &&
          !value.trim() && (
            <div
              role="group"
              aria-label="Suggested replies"
              className="mb-2 flex flex-wrap items-center gap-1.5 animate-dojo-fade-in"
            >
              <span className="inline-flex items-center gap-1 text-[10px] font-mono uppercase tracking-wider text-slate-500">
                <Sparkles className="w-3 h-3" />
                Try
              </span>
              {suggestions.map((suggestion) => (
                <button
                  key={suggestion}
                  type="button"
                  onClick={() => onSend(suggestion)}
                  title={`Send: ${suggestion}`}
                  className="inline-flex max-w-full items-center rounded-full border border-white/[0.1] bg-white/[0.03] px-2.5 py-1 text-[11px] text-slate-300 transition-colors hover:border-torii/40 hover:bg-torii/10 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-torii/50"
                >
                  <span className="max-w-[220px] truncate">{suggestion}</span>
                </button>
              ))}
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

        {/* Attached image preview */}
        {attachment && (
          <div className="mb-2 flex items-center gap-2.5 rounded-xl border border-white/[0.1] bg-white/[0.03] p-2 animate-dojo-fade-in">
            <button
              type="button"
              aria-label={`Preview attached image ${attachment.name}`}
              title="Open the full-resolution preview"
              onClick={() =>
                onPreviewAttachment?.({
                  src: attachment.data_url,
                  name: attachment.name,
                  media_type: attachment.media_type,
                  size_bytes: attachment.size_bytes ?? null,
                })
              }
              className="shrink-0 rounded-lg transition-transform duration-150 hover:scale-105 focus:outline-none focus-visible:ring-2 focus-visible:ring-katana/60"
            >
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src={attachment.data_url}
                alt={attachment.name}
                className="h-10 w-10 rounded-lg object-cover border border-white/[0.1]"
              />
            </button>
            <div className="min-w-0 flex-1">
              <p className="truncate text-xs font-medium text-slate-200">
                {attachment.name}
              </p>
              <p className="text-[10px] text-slate-500">
                {attachment.media_type}
                {formatFileSize(attachment.size_bytes ?? null)
                  ? ` · ${formatFileSize(attachment.size_bytes ?? null)}`
                  : ""}{" "}
                · attached for analysis
              </p>
            </div>
            <button
              type="button"
              onClick={() => onAttachmentChange?.(null)}
              aria-label={`Remove attached image ${attachment.name}`}
              className="p-1 rounded-md text-slate-500 hover:text-rose-300 hover:bg-white/[0.06] transition-colors"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          </div>
        )}

        {attachError && (
          <p
            role="alert"
            className="mb-2 text-[11px] text-rose-300 bg-kumite/10 border border-kumite/35 rounded-lg px-2.5 py-1.5"
          >
            {attachError}
          </p>
        )}

        {(dictation.listening || dictation.error) && (
          <div className="mb-2 flex items-center gap-2 text-[11px]">
            {dictation.listening && (
              <span
                aria-live="polite"
                className="inline-flex items-center gap-1.5 rounded-full bg-kumite/10 border border-kumite/35 px-2.5 py-1 text-rose-200"
              >
                <span className="w-1.5 h-1.5 rounded-full bg-rose-400 animate-pulse" />
                <span className="text-rose-300">Listening</span>
                <span className="italic text-slate-300 truncate max-w-[22rem]">
                  {dictation.interim || "speak your answer…"}
                </span>
              </span>
            )}
            {dictation.error && (
              <button
                type="button"
                role="alert"
                onClick={dictation.clearError}
                className="truncate text-left text-rose-300 bg-kumite/10 border border-kumite/35 rounded-lg px-2.5 py-1 hover:bg-kumite/15 transition-colors"
                title="Dismiss"
              >
                {dictation.error}
              </button>
            )}
          </div>
        )}

        {/* Main Input Box */}
        <div className="flex items-end gap-2 bg-tatami/90 border border-white/[0.09] focus-within:border-white/[0.22] focus-within:bg-tatami rounded-2xl px-3 py-2.5 transition-all duration-150 shadow-[0_8px_32px_rgba(0,0,0,0.35)]">
          <button
            type="button"
            disabled={disabled || busy}
            onClick={() => {
              setShowActions(false);
              setShowCommands(false);
              setShowMentions((prev) => !prev);
              textareaRef.current?.focus();
            }}
            className="w-8 h-8 rounded-lg hover:bg-white/[0.06] text-slate-500 hover:text-katana flex items-center justify-center shrink-0 transition-colors disabled:opacity-40"
            title="Direct question with @mention"
          >
            <AtSign className="w-4 h-4" />
          </button>

          {dictation.supported && (
            <button
              type="button"
              disabled={disabled || busy}
              aria-pressed={dictation.listening}
              aria-label={dictation.listening ? "Stop dictation" : "Start dictation"}
              title={
                dictation.listening
                  ? "Listening — tap to stop"
                  : "Dictate your answer (browser speech-to-text)"
              }
              onClick={() => {
                setShowActions(false);
                setShowCommands(false);
                setShowMentions(false);
                dictation.toggle();
                textareaRef.current?.focus();
              }}
              className={`relative w-8 h-8 rounded-lg flex items-center justify-center shrink-0 transition-colors disabled:opacity-40 ${
                dictation.listening
                  ? "bg-kumite/15 text-rose-300"
                  : "hover:bg-white/[0.06] text-slate-500 hover:text-katana"
              }`}
            >
              {dictation.listening && (
                <span className="absolute inset-0 rounded-lg border border-rose-400/60 animate-ping" />
              )}
              {dictation.listening ? (
                <MicOff className="w-4 h-4" />
              ) : (
                <Mic className="w-4 h-4" />
              )}
            </button>
          )}

          {onAttachmentChange && (
            <label
              className="w-8 h-8 rounded-lg hover:bg-white/[0.06] text-slate-500 hover:text-katana flex items-center justify-center shrink-0 transition-colors cursor-pointer"
              title="Attach a diagram (or paste/drop it)"
            >
              <ImagePlus className="w-4 h-4" />
              <input
                type="file"
                accept="image/png,image/jpeg,image/webp"
                className="sr-only"
                aria-label="Attach a diagram image"
                onChange={(event) => {
                  readImageFile(event.target.files?.[0]);
                  event.target.value = "";
                }}
              />
            </label>
          )}

          <textarea
            ref={textareaRef}
            rows={1}
            value={value}
            onChange={(e) => onChange(e.target.value)}
            onKeyDown={handleKeyDown}
            onPaste={handlePaste}
            disabled={disabled}
            placeholder={placeholder}
            aria-label={busy ? "Queue a follow-up question" : "Message"}
            className="flex-1 bg-transparent text-sm text-slate-100 placeholder-slate-500 focus:outline-none resize-none py-1.5 leading-relaxed max-h-36"
          />

          {stage !== "WRAP_UP" && (
            <div className="relative shrink-0" ref={stageMenuRef}>
              <button
                type="button"
                disabled={disabled || busy}
                aria-haspopup="menu"
                aria-expanded={showActions}
                onClick={() => {
                  setShowMentions(false);
                  setShowCommands(false);
                  setShowActions((prev) => !prev);
                }}
                className={`w-8 h-8 rounded-lg flex items-center justify-center transition-colors disabled:opacity-40 ${
                  showActions
                    ? "bg-white/[0.08] text-slate-200"
                    : "hover:bg-white/[0.06] text-slate-500 hover:text-slate-300"
                }`}
                title="Stage controls"
              >
                <MoreHorizontal className="w-4 h-4" />
              </button>

              {/* Explicit Stage Actions Menu — anchored to this button, not the composer */}
              {showActions && (
                <div
                  role="menu"
                  aria-label="Stage controls"
                  className="absolute bottom-full right-0 mb-1.5 w-52 rounded-xl bg-elevated border border-white/[0.1] shadow-2xl p-1.5 z-40 animate-dojo-scale-in"
                >
                  <button
                    type="button"
                    role="menuitem"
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
                  <button
                    type="button"
                    role="menuitem"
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
                </div>
              )}
            </div>
          )}

          <button
            type="button"
            disabled={disabled || !value.trim()}
            onClick={() => {
              dictation.stop();
              onSend();
            }}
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

        {/* Keyboard hints + single consolidated telemetry strip */}
        <div className="mt-1.5 flex items-center justify-between gap-2 px-1 text-[10px] text-slate-500">
          <span className="truncate">
            Enter sends · Shift+Enter new line ·{" "}
            <span className="font-mono text-slate-400">/</span> commands · paste or
            drop a diagram
          </span>
          {sessionMax > 0 && (
            <span
              className="inline-flex items-center gap-2 shrink-0 font-mono tabular-nums"
              title={sessionTitle}
            >
              <span>
                Session {formatCompactTokens(sessionUsed)}/{formatCompactTokens(sessionMax)}
              </span>
              <span className="w-10 h-1 rounded-full bg-white/[0.08] overflow-hidden inline-block">
                <span
                  className={`block h-full rounded-full transition-all duration-500 ${barColor}`}
                  style={{ width: `${Math.max(sessionUsed > 0 ? 4 : 0, sessionPct)}%` }}
                />
              </span>
              {contextTokens !== undefined && (
                <span className="text-slate-600">
                  · {formatCompactTokens(contextTokens)} ctx
                </span>
              )}
            </span>
          )}
        </div>
      </div>
    </div>
  );
}
