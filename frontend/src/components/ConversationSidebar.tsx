"use client";

import React, { useEffect, useState } from "react";
import {
  Check,
  Loader2,
  MessageSquare,
  Plus,
  Search,
  Trash2,
  X,
} from "lucide-react";
import { BELTS, STAGES } from "@/lib/dojo-constants";
import type { ProblemMeta, SessionSummaryItem } from "@/lib/types";

interface ConversationSidebarProps {
  isOpen: boolean;
  onClose: () => void;
  sessions: SessionSummaryItem[];
  activeSessionId: string | null;
  problems: ProblemMeta[];
  loadingSessionId: string | null;
  isRefreshing: boolean;
  fullHeight?: boolean;
  onSelectSession: (sessionId: string) => void;
  onDeleteSession: (sessionId: string) => Promise<void>;
  onNewConversation: () => void;
}

function formatProblemTitle(problemId: string, problems: ProblemMeta[]): string {
  const match = problems.find((p) => p.id === problemId);
  if (match) return match.title;
  return problemId
    .split(/[-_]+/)
    .filter(Boolean)
    .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
    .join(" ");
}

function sessionTitle(session: SessionSummaryItem, problems: ProblemMeta[]): string {
  return session.title || formatProblemTitle(session.problem_id, problems);
}

function formatStageLabel(stage: string): string {
  const found = STAGES.find((s) => s.key === stage);
  return found ? found.label : stage.replace(/_/g, " ");
}

function formatRelativeTime(iso: string): string {
  const ts = Date.parse(iso);
  if (Number.isNaN(ts)) return "";
  const diffSec = Math.max(0, Math.floor((Date.now() - ts) / 1000));
  if (diffSec < 60) return "Just now";
  const diffMin = Math.floor(diffSec / 60);
  if (diffMin < 60) return `${diffMin}m ago`;
  const diffHr = Math.floor(diffMin / 60);
  if (diffHr < 24) return `${diffHr}h ago`;
  const diffDay = Math.floor(diffHr / 24);
  if (diffDay < 7) return `${diffDay}d ago`;
  return new Date(ts).toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

export function ConversationSidebar({
  isOpen,
  onClose,
  sessions,
  activeSessionId,
  problems,
  loadingSessionId,
  isRefreshing,
  fullHeight = false,
  onSelectSession,
  onDeleteSession,
  onNewConversation,
}: ConversationSidebarProps) {
  const [search, setSearch] = useState("");
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);

  useEffect(() => {
    if (!isOpen) {
      setSearch("");
      setConfirmDeleteId(null);
    }
  }, [isOpen]);

  const query = search.trim().toLowerCase();
  const filteredSessions = query
    ? sessions.filter((s) => {
        const title = sessionTitle(s, problems).toLowerCase();
        return (
          title.includes(query) ||
          s.preview.toLowerCase().includes(query) ||
          s.stage.toLowerCase().includes(query)
        );
      })
    : sessions;

  return (
    <>
      {/* Mobile-only dismiss backdrop (desktop stays completely non-blocking) */}
      <div
        aria-hidden="true"
        onClick={onClose}
        className={`md:hidden fixed inset-0 z-30 bg-black/55 backdrop-blur-[1px] transition-opacity duration-300 ${
          isOpen ? "opacity-100 pointer-events-auto" : "opacity-0 pointer-events-none"
        }`}
      />

      <div
        aria-hidden={!isOpen}
        className={`fixed inset-y-0 left-0 z-40 w-[300px] max-w-[85vw] md:static md:inset-auto md:z-auto md:max-w-none shrink-0 overflow-hidden transition-[width,transform,opacity,visibility] duration-300 ease-dojo ${
          fullHeight ? "md:sticky md:top-0 md:h-screen" : "h-full"
        } ${
          isOpen
            ? "translate-x-0 opacity-100 visible md:w-[300px] xl:w-[320px] border-r border-white/[0.08]"
            : "-translate-x-full md:translate-x-0 opacity-0 invisible pointer-events-none md:w-0 border-r-0"
        }`}
      >
        <aside
          aria-label="Conversations"
          className={`w-[300px] xl:w-[320px] max-w-[85vw] md:max-w-none h-full bg-[#0b0f18] flex flex-col transition-[transform,opacity] duration-300 ease-dojo ${
            isOpen ? "translate-x-0 opacity-100" : "-translate-x-4 opacity-0"
          }`}
        >
        {/* Pinned Sidebar Header */}
        <div className="h-14 px-4 border-b border-white/[0.07] flex items-center justify-between gap-2 shrink-0">
          <div className="flex items-center gap-2 min-w-0">
            <MessageSquare className="w-4 h-4 text-torii shrink-0" />
            <h3
              id="conversations-sidebar-title"
              className="text-sm font-semibold text-slate-100 truncate"
            >
              Conversations
            </h3>
            {sessions.length > 0 && (
              <span className="px-1.5 py-0.5 rounded-full text-[10px] font-mono bg-white/[0.05] text-slate-400 border border-white/[0.08]">
                {sessions.length}
              </span>
            )}
          </div>

          <div className="flex items-center gap-1 shrink-0">
            <button
              type="button"
              onClick={onNewConversation}
              className="h-8 px-2.5 rounded-lg bg-white/[0.05] hover:bg-white/[0.1] border border-white/[0.08] text-xs font-medium text-slate-200 flex items-center gap-1 transition-colors"
              title="Start a new session"
            >
              <Plus className="w-3.5 h-3.5" />
              <span>New</span>
            </button>
            <button
              type="button"
              onClick={onClose}
              aria-label="Close conversations"
              className="w-8 h-8 rounded-lg hover:bg-white/[0.06] text-slate-400 hover:text-slate-100 flex items-center justify-center transition-colors"
              title="Close"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Optional Search Filter */}
        {sessions.length >= 4 && (
          <div className="px-3.5 pt-3 pb-1 shrink-0">
            <div className="relative">
              <Search className="w-3.5 h-3.5 text-slate-500 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search conversations..."
                className="w-full bg-obsidian border border-white/[0.08] focus:border-katana/50 rounded-xl pl-8 pr-3 py-1.5 text-xs text-slate-200 placeholder-slate-500 focus:outline-none"
              />
            </div>
          </div>
        )}

        {/* Scrollable Session List */}
        <div className="flex-1 overflow-y-auto px-3 py-3 space-y-2">
          {isRefreshing && sessions.length === 0 ? (
            <div className="py-12 text-center text-xs text-slate-500 flex flex-col items-center gap-2">
              <Loader2 className="w-4 h-4 animate-spin text-slate-400" />
              <span>Loading conversations...</span>
            </div>
          ) : filteredSessions.length === 0 ? (
            <div className="py-12 px-4 text-center space-y-2">
              <MessageSquare className="w-6 h-6 text-slate-600 mx-auto" />
              <p className="text-xs font-medium text-slate-300">
                {query ? "No matching conversations" : "No saved conversations yet"}
              </p>
              <p className="text-[11px] text-slate-500 leading-relaxed">
                {query
                  ? "Try a different keyword or clear your search."
                  : "Start an interview challenge and your sessions will appear here so you can resume anytime."}
              </p>
            </div>
          ) : (
            filteredSessions.map((item) => {
              const isActive = item.session_id === activeSessionId;
              const isLoadingThis = loadingSessionId === item.session_id;
              const isConfirmingDelete = confirmDeleteId === item.session_id;
              const isDeletingThis = deletingId === item.session_id;
              const title = sessionTitle(item, problems);
              const beltMeta = item.belt ? BELTS[item.belt] : null;
              const relTime = formatRelativeTime(item.updated_at);

              return (
                <div
                  key={item.session_id}
                  className={`group rounded-xl border transition-colors ${
                    isActive
                      ? "bg-torii/10 border-torii/40"
                      : "bg-white/[0.025] border-white/[0.07] hover:bg-white/[0.05] hover:border-white/[0.14]"
                  }`}
                >
                  <div className="flex items-start gap-2 p-3">
                    <button
                      type="button"
                      disabled={Boolean(loadingSessionId)}
                      onClick={() => onSelectSession(item.session_id)}
                      className="flex-1 min-w-0 text-left space-y-1.5 focus:outline-none"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span
                          className={`text-xs font-semibold truncate ${
                            isActive ? "text-white" : "text-slate-200 group-hover:text-white"
                          }`}
                        >
                          {title}
                        </span>
                        {isLoadingThis ? (
                          <Loader2 className="w-3 h-3 animate-spin text-katana shrink-0" />
                        ) : (
                          relTime && (
                            <span className="text-[10px] font-mono text-slate-500 shrink-0">
                              {relTime}
                            </span>
                          )
                        )}
                      </div>

                      <p className="text-[11px] text-slate-400 truncate">
                        {item.preview || "Opening challenge prompt..."}
                      </p>

                      <div className="flex items-center gap-1.5 flex-wrap pt-0.5">
                        {item.completed ? (
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-mono bg-bamboo/10 text-bamboo border border-bamboo/25">
                            <Check className="w-2.5 h-2.5" />
                            <span>
                              {item.score !== null && item.score !== undefined
                                ? `${item.score}/100`
                                : "Scored"}
                              {beltMeta ? ` · ${beltMeta.label}` : ""}
                            </span>
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-mono bg-white/[0.05] text-slate-300 border border-white/[0.08]">
                            <span>{formatStageLabel(item.stage)}</span>
                            <span className="text-slate-500">· T{item.turn_count}</span>
                          </span>
                        )}
                      </div>
                    </button>

                    {/* 2-Step Safe Delete */}
                    <div className="shrink-0 pt-0.5">
                      {isConfirmingDelete ? (
                        <div className="flex items-center gap-1">
                          <button
                            type="button"
                            disabled={isDeletingThis}
                            onClick={async () => {
                              setDeletingId(item.session_id);
                              try {
                                await onDeleteSession(item.session_id);
                              } finally {
                                setDeletingId(null);
                                setConfirmDeleteId(null);
                              }
                            }}
                            className="px-2 py-1 rounded-md bg-kumite/20 hover:bg-kumite/30 border border-kumite/40 text-[10px] font-medium text-rose-200 transition-colors"
                          >
                            {isDeletingThis ? "..." : "Delete"}
                          </button>
                          <button
                            type="button"
                            onClick={() => setConfirmDeleteId(null)}
                            className="p-1 rounded-md text-slate-400 hover:text-slate-200"
                            aria-label="Cancel delete"
                          >
                            <X className="w-3 h-3" />
                          </button>
                        </div>
                      ) : (
                        <button
                          type="button"
                          onClick={() => setConfirmDeleteId(item.session_id)}
                          aria-label={`Delete ${title}`}
                          title="Delete conversation"
                          className="p-1.5 rounded-lg text-slate-500 opacity-70 group-hover:opacity-100 hover:text-rose-300 hover:bg-white/[0.06] transition-all"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      )}
                    </div>
                  </div>
                </div>
              );
            })
          )}
        </div>

        {/* Quiet Footer */}
        <div className="px-4 py-3 border-t border-white/[0.07] bg-obsidian/80 text-[11px] text-slate-500 leading-snug shrink-0">
          In-progress sessions resume where you left off. Scored sessions open in read-only review.
        </div>
        </aside>
      </div>
    </>
  );
}
