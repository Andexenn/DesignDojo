"use client";

import React, { useEffect } from "react";
import { Check, Key, Settings, X } from "lucide-react";
import type { ProviderConfigState } from "@/lib/types";

interface ConfigModalProps {
  isOpen: boolean;
  onClose: () => void;
  configData: ProviderConfigState;
  providerDefaults: Record<string, { model: string; base_url: string }>;
  onChange: (next: ProviderConfigState) => void;
  onSave: () => void;
  saved: boolean;
}

export function ConfigModal({
  isOpen,
  onClose,
  configData,
  providerDefaults,
  onChange,
  onSave,
  saved,
}: ConfigModalProps) {
  useEffect(() => {
    if (!isOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  return (
    <div
      className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex items-center justify-center p-4 animate-dojo-fade-in"
      onClick={onClose}
    >
      <div
        className="w-full max-w-md bg-[#0e1320] border border-white/[0.1] rounded-2xl p-6 shadow-2xl space-y-5 animate-dojo-scale-in"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Settings className="w-4 h-4 text-slate-400" />
            <h3 className="text-sm font-semibold text-slate-100">Provider Settings</h3>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="w-8 h-8 rounded-lg hover:bg-white/[0.06] text-slate-400 hover:text-slate-100 flex items-center justify-center transition-colors"
            title="Close"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="space-y-3.5 text-xs">
          <div>
            <label className="block text-slate-400 mb-1.5">Provider</label>
            <select
              value={configData.provider}
              onChange={(e) => {
                const prov = e.target.value;
                const def = providerDefaults[prov];
                onChange({
                  ...configData,
                  provider: prov,
                  baseUrl: def?.base_url ?? configData.baseUrl,
                  model: def?.model ?? configData.model,
                });
              }}
              className="w-full bg-obsidian border border-white/[0.1] focus:border-katana/60 rounded-xl px-3 py-2.5 text-slate-100 focus:outline-none transition-colors"
            >
              <option value="openrouter">OpenRouter</option>
              <option value="openai">OpenAI / Compatible</option>
              <option value="anthropic">Anthropic</option>
              <option value="gemini">Google Gemini</option>
              <option value="groq">Groq</option>
              <option value="ollama">Ollama (Local)</option>
            </select>
          </div>

          <div>
            <label className="block text-slate-400 mb-1.5">
              API Key {configData.provider === "ollama" && "(Optional)"}
            </label>
            <div className="relative">
              <input
                type="password"
                value={configData.apiKey}
                onChange={(e) => onChange({ ...configData, apiKey: e.target.value })}
                placeholder={
                  configData.maskedKey ? `Saved: ${configData.maskedKey}` : "sk-..."
                }
                className="w-full bg-obsidian border border-white/[0.1] focus:border-katana/60 rounded-xl pl-3 pr-9 py-2.5 text-slate-100 placeholder-slate-600 font-mono focus:outline-none transition-colors"
              />
              <Key className="w-3.5 h-3.5 text-slate-600 absolute right-3 top-1/2 -translate-y-1/2" />
            </div>
          </div>

          <div>
            <label className="block text-slate-400 mb-1.5">Model</label>
            <input
              type="text"
              value={configData.model}
              onChange={(e) => onChange({ ...configData, model: e.target.value })}
              placeholder="e.g. gemma-4-26b or gpt-4o-mini"
              className="w-full bg-obsidian border border-white/[0.1] focus:border-katana/60 rounded-xl px-3 py-2.5 text-slate-100 placeholder-slate-600 font-mono focus:outline-none transition-colors"
            />
          </div>

          <div>
            <label className="block text-slate-400 mb-1.5">Base URL</label>
            <input
              type="text"
              value={configData.baseUrl}
              onChange={(e) => onChange({ ...configData, baseUrl: e.target.value })}
              placeholder="https://api.openai.com/v1"
              className="w-full bg-obsidian border border-white/[0.1] focus:border-katana/60 rounded-xl px-3 py-2.5 text-slate-100 placeholder-slate-600 font-mono focus:outline-none transition-colors"
            />
          </div>
        </div>

        <div className="flex items-center justify-between pt-2">
          <span className="text-[11px] font-mono text-slate-500">~/.designdojo/config.json</span>
          <button
            type="button"
            onClick={onSave}
            className="h-9 px-4 rounded-xl bg-torii hover:bg-orange-500 text-white text-xs font-semibold flex items-center gap-1.5 transition-colors"
          >
            {saved && <Check className="w-3.5 h-3.5" />}
            <span>{saved ? "Saved" : "Save"}</span>
          </button>
        </div>
      </div>
    </div>
  );
}
