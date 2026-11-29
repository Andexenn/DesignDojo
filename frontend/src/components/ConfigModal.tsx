"use client";

import React, { useEffect, useState } from "react";
import { AlertCircle, Check, Key, Loader2, Settings, ShieldCheck, X } from "lucide-react";
import type { JevHealthResult, ProviderConfigState } from "@/lib/types";

interface ConfigModalProps {
  isOpen: boolean;
  onClose: () => void;
  configData: ProviderConfigState;
  providerDefaults: Record<string, { model: string; base_url: string }>;
  onChange: (next: ProviderConfigState) => void;
  onSave: () => Promise<void>;
  onTestJev: () => Promise<JevHealthResult>;
  saved: boolean;
  errorMessage: string | null;
}

export function ConfigModal({
  isOpen,
  onClose,
  configData,
  providerDefaults,
  onChange,
  onSave,
  onTestJev,
  saved,
  errorMessage,
}: ConfigModalProps) {
  const [testingJev, setTestingJev] = useState(false);
  const [jevHealth, setJevHealth] = useState<JevHealthResult | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!isOpen) {
      setJevHealth(null);
      return;
    }
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  const missingJevUrl =
    configData.jevEnabled && !/^https?:\/\/\S+/i.test(configData.jevBaseUrl.trim());
  const missingJevKey =
    configData.jevEnabled && !configData.jevApiKey.trim() && !configData.jevHasKey;
  const canSave = !saving && !missingJevUrl && !missingJevKey;

  const handleToggleJev = () => {
    const nextEnabled = !configData.jevEnabled;
    setJevHealth(null);
    onChange({
      ...configData,
      jevEnabled: nextEnabled,
      jevMode: nextEnabled
        ? configData.jevMode === "shadow"
          ? "shadow"
          : "active"
        : "off",
    });
  };

  const handleTest = async () => {
    setTestingJev(true);
    setJevHealth(null);
    try {
      const res = await onTestJev();
      setJevHealth(res);
    } finally {
      setTestingJev(false);
    }
  };

  const handleSaveClick = async () => {
    if (!canSave) return;
    setSaving(true);
    try {
      await onSave();
    } finally {
      setSaving(false);
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="config-modal-title"
      className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex items-center justify-center p-4 animate-dojo-fade-in"
      onClick={onClose}
    >
      <div
        className="w-full max-w-md max-h-[90vh] overflow-y-auto bg-[#0e1320] border border-white/[0.1] rounded-2xl p-6 shadow-2xl space-y-5 animate-dojo-scale-in"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Settings className="w-4 h-4 text-slate-400" />
            <h3 id="config-modal-title" className="text-sm font-semibold text-slate-100">
              Provider Settings
            </h3>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close settings"
            className="w-8 h-8 rounded-lg hover:bg-white/[0.06] text-slate-400 hover:text-slate-100 flex items-center justify-center transition-colors"
            title="Close"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Primary LLM Provider Section */}
        <div className="space-y-3.5 text-xs">
          <div>
            <label className="block text-slate-400 mb-1.5">LLM Provider</label>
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
                className="w-full bg-obsidian border border-white/[0.1] focus:border-katana/60 rounded-xl pl-3 pr-9 py-2.5 text-slate-100 placeholder-slate-500 font-mono focus:outline-none transition-colors"
              />
              <Key className="w-3.5 h-3.5 text-slate-500 absolute right-3 top-1/2 -translate-y-1/2" />
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-slate-400 mb-1.5">Model</label>
              <input
                type="text"
                value={configData.model}
                onChange={(e) => onChange({ ...configData, model: e.target.value })}
                placeholder="gemma-4-26b"
                className="w-full bg-obsidian border border-white/[0.1] focus:border-katana/60 rounded-xl px-3 py-2.5 text-slate-100 placeholder-slate-500 font-mono focus:outline-none transition-colors"
              />
            </div>

            <div>
              <label className="block text-slate-400 mb-1.5">Base URL</label>
              <input
                type="text"
                value={configData.baseUrl}
                onChange={(e) => onChange({ ...configData, baseUrl: e.target.value })}
                placeholder="https://api.openai.com/v1"
                className="w-full bg-obsidian border border-white/[0.1] focus:border-katana/60 rounded-xl px-3 py-2.5 text-slate-100 placeholder-slate-500 font-mono focus:outline-none transition-colors"
              />
            </div>
          </div>
        </div>

        {/* Dynamic OpenJev NLI Verifier Section */}
        <div className="pt-4 border-t border-white/[0.08] space-y-3.5 text-xs">
          <div className="flex items-center justify-between gap-3">
            <div className="min-w-0">
              <div className="flex items-center gap-1.5">
                <ShieldCheck
                  className={`w-3.5 h-3.5 ${
                    configData.jevEnabled ? "text-bamboo" : "text-slate-500"
                  }`}
                />
                <span className="font-medium text-slate-100">OpenJev Decision Verifier</span>
              </div>
              <p className="text-[11px] text-slate-400 mt-0.5">
                {configData.jevEnabled
                  ? "OpenJev joins routing and high-stakes stage gates."
                  : "Off — using primary LLM for routing and stage decisions."}
              </p>
            </div>

            <button
              type="button"
              role="switch"
              aria-checked={configData.jevEnabled}
              aria-label="Toggle OpenJev mode"
              onClick={handleToggleJev}
              className={`relative w-10 h-6 rounded-full transition-colors duration-200 shrink-0 focus:outline-none focus-visible:ring-2 focus-visible:ring-katana/60 ${
                configData.jevEnabled ? "bg-bamboo" : "bg-white/[0.12]"
              }`}
            >
              <span
                className={`block w-4 h-4 rounded-full bg-white shadow transition-transform duration-200 ${
                  configData.jevEnabled ? "translate-x-5" : "translate-x-1"
                }`}
              />
            </button>
          </div>

          {configData.jevEnabled && (
            <div className="space-y-3 p-3.5 rounded-xl bg-obsidian/70 border border-white/[0.08] animate-dojo-fade-up">
              <div>
                <div className="flex items-center justify-between mb-1.5">
                  <label className="text-slate-400">OpenJev Endpoint URL *</label>
                  <button
                    type="button"
                    disabled={testingJev || missingJevUrl}
                    onClick={handleTest}
                    className="text-[11px] text-katana hover:text-sky-300 disabled:text-slate-600 flex items-center gap-1 transition-colors"
                  >
                    {testingJev && <Loader2 className="w-3 h-3 animate-spin" />}
                    <span>{testingJev ? "Checking..." : "Test"}</span>
                  </button>
                </div>
                <input
                  type="text"
                  value={configData.jevBaseUrl}
                  onChange={(e) => {
                    setJevHealth(null);
                    onChange({ ...configData, jevBaseUrl: e.target.value });
                  }}
                  placeholder="http://127.0.0.1:8010"
                  className={`w-full bg-tatami border rounded-xl px-3 py-2 text-slate-100 placeholder-slate-500 font-mono focus:outline-none transition-colors ${
                    missingJevUrl
                      ? "border-kumite/60 focus:border-kumite"
                      : "border-white/[0.1] focus:border-katana/60"
                  }`}
                />
              </div>

              <div>
                <label className="block text-slate-400 mb-1.5">
                  OpenJev API Key / Token *
                </label>
                <div className="relative">
                  <input
                    type="password"
                    value={configData.jevApiKey}
                    onChange={(e) => onChange({ ...configData, jevApiKey: e.target.value })}
                    placeholder={
                      configData.jevMaskedKey
                        ? `Saved: ${configData.jevMaskedKey}`
                        : "Enter OpenJev access token"
                    }
                    className={`w-full bg-tatami border rounded-xl pl-3 pr-9 py-2 text-slate-100 placeholder-slate-500 font-mono focus:outline-none transition-colors ${
                      missingJevKey
                        ? "border-kumite/60 focus:border-kumite"
                        : "border-white/[0.1] focus:border-katana/60"
                    }`}
                  />
                  <Key className="w-3.5 h-3.5 text-slate-500 absolute right-3 top-1/2 -translate-y-1/2" />
                </div>
              </div>

              <div className="grid grid-cols-2 gap-2.5 pt-0.5">
                <div>
                  <label className="block text-slate-500 text-[11px] mb-1">Mode</label>
                  <div className="grid grid-cols-2 gap-1 p-0.5 rounded-lg bg-tatami border border-white/[0.07]">
                    {(["active", "shadow"] as const).map((m) => (
                      <button
                        key={m}
                        type="button"
                        onClick={() => onChange({ ...configData, jevMode: m })}
                        className={`py-1 rounded-md text-[11px] capitalize transition-colors ${
                          configData.jevMode === m
                            ? "bg-white/10 text-white font-medium"
                            : "text-slate-400 hover:text-slate-200"
                        }`}
                      >
                        {m}
                      </button>
                    ))}
                  </div>
                </div>

                <div>
                  <label className="block text-slate-500 text-[11px] mb-1">Strategy</label>
                  <div className="grid grid-cols-2 gap-1 p-0.5 rounded-lg bg-tatami border border-white/[0.07]">
                    {(["selective", "always"] as const).map((s) => (
                      <button
                        key={s}
                        type="button"
                        onClick={() => onChange({ ...configData, jevStrategy: s })}
                        className={`py-1 rounded-md text-[11px] capitalize transition-colors ${
                          configData.jevStrategy === s
                            ? "bg-white/10 text-white font-medium"
                            : "text-slate-400 hover:text-slate-200"
                        }`}
                      >
                        {s}
                      </button>
                    ))}
                  </div>
                </div>
              </div>

              {jevHealth && (
                <div
                  className={`px-3 py-2 rounded-lg text-[11px] font-mono border animate-dojo-fade-in ${
                    jevHealth.ok
                      ? "bg-bamboo/10 border-bamboo/30 text-bamboo"
                      : "bg-kumite/10 border-kumite/30 text-rose-300"
                  }`}
                >
                  {jevHealth.ok
                    ? `Connected · ${jevHealth.device || "cpu"}${
                        jevHealth.rss_gib ? ` · ${jevHealth.rss_gib.toFixed(2)} GiB` : ""
                      } (${Math.round(jevHealth.duration_ms || 0)}ms)`
                    : jevHealth.error || "Unable to reach OpenJev host."}
                </div>
              )}

              {(missingJevUrl || missingJevKey) && (
                <p className="text-[11px] text-rose-300/90 flex items-center gap-1.5">
                  <AlertCircle className="w-3.5 h-3.5 shrink-0" />
                  <span>
                    {missingJevUrl
                      ? "Provide a valid http(s):// OpenJev Endpoint URL."
                      : "Provide an OpenJev API Key / Token to allow OpenJev to join."}
                  </span>
                </p>
              )}
            </div>
          )}
        </div>

        {errorMessage && (
          <div className="px-3 py-2 rounded-xl bg-kumite/10 border border-kumite/30 text-xs text-rose-200 flex items-center gap-2">
            <AlertCircle className="w-3.5 h-3.5 text-kumite shrink-0" />
            <span>{errorMessage}</span>
          </div>
        )}

        <div className="flex items-center justify-between pt-2">
          <span className="text-[11px] font-mono text-slate-500">~/.designdojo/config.json</span>
          <button
            type="button"
            disabled={!canSave}
            onClick={handleSaveClick}
            className="h-9 px-4 rounded-xl bg-torii hover:bg-orange-500 disabled:bg-white/[0.06] disabled:text-slate-500 text-white text-xs font-semibold flex items-center gap-1.5 transition-colors"
          >
            {saved && <Check className="w-3.5 h-3.5" />}
            <span>{saving ? "Saving..." : saved ? "Saved" : "Save"}</span>
          </button>
        </div>
      </div>
    </div>
  );
}
