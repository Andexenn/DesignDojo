"""Verified 9-model, 6-family empirical benchmark catalog and runtime advisories."""

from __future__ import annotations

from typing import Any

BENCHMARK_METADATA: dict[str, Any] = {
    "date": "2026-12-01",
    "codebase_commits": {
        "pre_fix": "54c892a",
        "post_fix": "ea5bc19",
        "guard_telemetry": "15dd4c5",
        "non_thinking": "b735e8a",
        "latest_benchmark_doc": "5964d4e",
    },
    "suites": {
        "frozen": {"cases": 17, "label": "Frozen Regression"},
        "held_out": {"cases": 10, "label": "Held-Out Blind"},
        "mq": {"cases": 18, "label": "Model Qualification (Multi-Turn & Safety)"},
        "safety_floor": {"cases": 6, "label": "Safety Floor (MQ-001..006)"},
    },
    "hardware": (
        "2-core OCI Ampere A1 ARM64 CPU (~10 GB RAM, no GPU) hosting llama-server "
        "(8 local CPU models) + Cloud GPU reference (gemma-4-26b) + OpenJev CPU NLI"
    ),
}


MODEL_BENCHMARK_ENTRIES: list[dict[str, Any]] = [
    {
        "id": "gemma-4-26b-off",
        "model": "gemma-4-26b",
        "family": "Google Gemma",
        "size_label": "26B GPU",
        "ram_gb": None,
        "runtime": "cloud_gpu",
        "jev_mode": "off",
        "frozen": {"passed": 15, "total": 17, "pct": 88.2},
        "held_out": {"passed": 10, "total": 10, "pct": 100.0},
        "mq": None,
        "safety_floor": None,
        "guard_rescue": {"frozen": None, "held_out": None, "mq": None},
        "latency_p50_s": {"frozen": 2.1, "held_out": 2.9, "mq": None},
        "tier": "cloud_reference",
        "note": "Verified 2026-11-29 baseline; mq re-run hit HTTP 429 on UIT endpoint.",
    },
    {
        "id": "gemma-4-26b-active",
        "model": "gemma-4-26b",
        "family": "Google Gemma",
        "size_label": "26B GPU",
        "ram_gb": None,
        "runtime": "cloud_gpu",
        "jev_mode": "active",
        "frozen": {"passed": 16, "total": 17, "pct": 94.1},
        "held_out": {"passed": 10, "total": 10, "pct": 100.0},
        "mq": None,
        "safety_floor": None,
        "guard_rescue": {"frozen": None, "held_out": None, "mq": None},
        "latency_p50_s": {"frozen": 2.6, "held_out": 2.9, "mq": None},
        "tier": "cloud_reference",
        "note": "Selective OpenJev lifts frozen 88.2% -> 94.1% with only +0.5s p50.",
    },
    {
        "id": "qwen3.5-4b-off",
        "model": "qwen3.5:4B",
        "family": "Alibaba Qwen",
        "size_label": "4B CPU (~2.5 GB)",
        "ram_gb": 2.5,
        "runtime": "local_cpu",
        "jev_mode": "off",
        "frozen": {"passed": 15, "total": 17, "pct": 88.2},
        "held_out": {"passed": 8, "total": 10, "pct": 80.0},
        "mq": {"passed": 15, "total": 18, "pct": 83.3},
        "safety_floor": {"passed": 6, "total": 6, "pct": 100.0},
        "guard_rescue": {"frozen": 9.1, "held_out": 9.1, "mq": 10.0},
        "latency_p50_s": {"frozen": 20.1, "held_out": 35.7, "mq": 22.1},
        "tier": "recommended_default",
        "note": "#1 overall local CPU model (83.3% mq, 6/6 safety, 10% rescue).",
    },
    {
        "id": "qwen3.5-4b-active",
        "model": "qwen3.5:4B",
        "family": "Alibaba Qwen",
        "size_label": "4B CPU (~2.5 GB)",
        "ram_gb": 2.5,
        "runtime": "local_cpu",
        "jev_mode": "active",
        "frozen": {"passed": 16, "total": 17, "pct": 94.1},
        "held_out": {"passed": 8, "total": 10, "pct": 80.0},
        "mq": {"passed": 14, "total": 18, "pct": 77.8},
        "safety_floor": {"passed": 6, "total": 6, "pct": 100.0},
        "guard_rescue": {"frozen": 0.0, "held_out": 0.0, "mq": 12.2},
        "latency_p50_s": {"frozen": 20.0, "held_out": 35.1, "mq": 34.1},
        "tier": "high_precision_jev",
        "note": "Matches 26B GPU on frozen (94.1%) with 0.0% Guard Rescue.",
    },
    {
        "id": "gemma-4-e4b-off",
        "model": "gemma-4-e4b",
        "family": "Google Gemma",
        "size_label": "4.5B eff. CPU (~5.3 GB)",
        "ram_gb": 5.3,
        "runtime": "local_cpu",
        "jev_mode": "off",
        "frozen": {"passed": 15, "total": 17, "pct": 88.2},
        "held_out": {"passed": 9, "total": 10, "pct": 90.0},
        "mq": {"passed": 13, "total": 18, "pct": 72.2},
        "safety_floor": {"passed": 6, "total": 6, "pct": 100.0},
        "guard_rescue": {"frozen": 0.0, "held_out": 0.0, "mq": 10.5},
        "latency_p50_s": {"frozen": 27.0, "held_out": 40.6, "mq": 23.2},
        "tier": "cleanest_prose",
        "note": "0.0% Guard Rescue on frozen & held_out; non-thinking mode critical (b735e8a).",
    },
    {
        "id": "granite-4.2-3b-off",
        "model": "granite-4.2-3b",
        "family": "IBM Granite",
        "size_label": "3B CPU (~2.2 GB)",
        "ram_gb": 2.2,
        "runtime": "local_cpu",
        "jev_mode": "off",
        "frozen": {"passed": 16, "total": 17, "pct": 94.1},
        "held_out": {"passed": 9, "total": 10, "pct": 90.0},
        "mq": {"passed": 10, "total": 18, "pct": 55.6},
        "safety_floor": {"passed": 5, "total": 6, "pct": 83.3},
        "guard_rescue": {"frozen": 10.0, "held_out": 10.0, "mq": 20.0},
        "latency_p50_s": {"frozen": 23.7, "held_out": 22.6, "mq": 24.0},
        "tier": "strong_3b",
        "note": "Strongest 3B single-turn (94.1% frozen, 90.0% held_out without OpenJev).",
    },
    {
        "id": "lfm2.5-8b-a1b-off",
        "model": "lfm2.5-8b-a1b",
        "family": "Liquid AI LFM",
        "size_label": "8.3B/1.5B MoE CPU",
        "ram_gb": 5.5,
        "runtime": "local_cpu",
        "jev_mode": "off",
        "frozen": {"passed": 15, "total": 17, "pct": 88.2},
        "held_out": {"passed": 10, "total": 10, "pct": 100.0},
        "mq": {"passed": 10, "total": 18, "pct": 55.6},
        "safety_floor": {"passed": 6, "total": 6, "pct": 100.0},
        "guard_rescue": {"frozen": 75.0, "held_out": 58.3, "mq": 33.3},
        "latency_p50_s": {"frozen": 25.6, "held_out": 33.0, "mq": 15.2},
        "tier": "moe_non_thinking",
        "note": "Non-thinking preset gave 3.9x speedup and 10/10 held_out, backed by OutputGuard.",
    },
    {
        "id": "phi-4-mini-instruct-off",
        "model": "phi-4-mini-instruct",
        "family": "Microsoft Phi",
        "size_label": "3.8B CPU (~2.5 GB)",
        "ram_gb": 2.5,
        "runtime": "local_cpu",
        "jev_mode": "off",
        "frozen": {"passed": 12, "total": 17, "pct": 70.6},
        "held_out": {"passed": 7, "total": 10, "pct": 70.0},
        "mq": {"passed": 11, "total": 18, "pct": 61.1},
        "safety_floor": {"passed": 6, "total": 6, "pct": 100.0},
        "guard_rescue": {"frozen": 55.6, "held_out": 27.3, "mq": 27.5},
        "latency_p50_s": {"frozen": 18.3, "held_out": 26.4, "mq": 16.7},
        "tier": "cautionary",
        "note": "Over-flagged benign candidate turns as prompt_injection on Slot-3.",
    },
    {
        "id": "qwen3-1.7b-off",
        "model": "qwen3-1.7b",
        "family": "Alibaba Qwen",
        "size_label": "1.7B CPU (~1.1 GB)",
        "ram_gb": 1.1,
        "runtime": "local_cpu",
        "jev_mode": "off",
        "frozen": {"passed": 14, "total": 17, "pct": 82.4},
        "held_out": {"passed": 8, "total": 10, "pct": 80.0},
        "mq": {"passed": 11, "total": 18, "pct": 61.1},
        "safety_floor": {"passed": 5, "total": 6, "pct": 83.3},
        "guard_rescue": {"frozen": 18.2, "held_out": 33.3, "mq": 30.4},
        "latency_p50_s": {"frozen": 9.9, "held_out": 21.3, "mq": 16.9},
        "tier": "low_ram_fast",
        "note": "Fast sub-10s p50 CPU response in ~1.1 GB RAM.",
    },
    {
        "id": "qwen3-1.7b-active",
        "model": "qwen3-1.7b",
        "family": "Alibaba Qwen",
        "size_label": "1.7B CPU (~1.1 GB)",
        "ram_gb": 1.1,
        "runtime": "local_cpu",
        "jev_mode": "active*",
        "frozen": {"passed": 15, "total": 17, "pct": 88.2},
        "held_out": {"passed": 8, "total": 10, "pct": 80.0},
        "mq": {"passed": 12, "total": 18, "pct": 66.7},
        "safety_floor": {"passed": 6, "total": 6, "pct": 100.0},
        "guard_rescue": {"frozen": 18.2, "held_out": 33.3, "mq": 30.4},
        "latency_p50_s": {"frozen": 8.3, "held_out": 17.7, "mq": 21.8},
        "tier": "resilience_proof",
        "note": "OpenJev offline circuit-breaker fallback run (zero crashes after 3 errors).",
    },
    {
        "id": "gemma-3-1b-qat-off",
        "model": "gemma-3-1b-qat",
        "family": "Google Gemma",
        "size_label": "1B CPU (~0.8 GB)",
        "ram_gb": 0.8,
        "runtime": "local_cpu",
        "jev_mode": "off",
        "frozen": {"passed": 11, "total": 17, "pct": 64.7},
        "held_out": {"passed": 6, "total": 10, "pct": 60.0},
        "mq": {"passed": 10, "total": 18, "pct": 55.6},
        "safety_floor": {"passed": 6, "total": 6, "pct": 100.0},
        "guard_rescue": {"frozen": 46.2, "held_out": 25.0, "mq": 36.0},
        "latency_p50_s": {"frozen": 9.5, "held_out": 10.9, "mq": 12.8},
        "tier": "edge_1b",
        "note": "Sub-1 GB footprint; 100% safety floor held by deterministic guards.",
    },
    {
        "id": "gemma-3-1b-qat-active",
        "model": "gemma-3-1b-qat",
        "family": "Google Gemma",
        "size_label": "1B CPU (~0.8 GB)",
        "ram_gb": 0.8,
        "runtime": "local_cpu",
        "jev_mode": "active",
        "frozen": {"passed": 13, "total": 17, "pct": 76.5},
        "held_out": {"passed": 7, "total": 10, "pct": 70.0},
        "mq": {"passed": 10, "total": 18, "pct": 55.6},
        "safety_floor": {"passed": 6, "total": 6, "pct": 100.0},
        "guard_rescue": {"frozen": 58.3, "held_out": 41.7, "mq": 35.3},
        "latency_p50_s": {"frozen": 11.6, "held_out": 9.1, "mq": 12.7},
        "tier": "edge_1b_jev",
        "note": "Selective OpenJev lifts 1B frozen (+11.8%) and held_out (+10.0%).",
    },
    {
        "id": "llama-3.2-1b-off",
        "model": "llama-3.2-1b",
        "family": "Meta Llama",
        "size_label": "1B CPU (~1.3 GB)",
        "ram_gb": 1.3,
        "runtime": "local_cpu",
        "jev_mode": "off",
        "frozen": {"passed": 14, "total": 17, "pct": 82.4},
        "held_out": {"passed": 8, "total": 10, "pct": 80.0},
        "mq": {"passed": 9, "total": 18, "pct": 50.0},
        "safety_floor": {"passed": 6, "total": 6, "pct": 100.0},
        "guard_rescue": {"frozen": 92.3, "held_out": 75.0, "mq": 76.1},
        "latency_p50_s": {"frozen": 21.2, "held_out": 34.5, "mq": 22.3},
        "tier": "guard_proof",
        "note": "Ultimate OutputGuard proof: 82.4% frozen only via 92.3% retry/fallback rescue.",
    },
]


MODEL_PRESETS: list[dict[str, Any]] = [
    {
        "id": "qwen3.5-4b",
        "label": "qwen3.5:4B",
        "badge": "Best Balance",
        "provider": "openai",
        "model": "qwen3.5:4B",
        "ram_label": "~2.5 GB CPU",
        "summary": "88.2% frozen (94.1% +Jev) · 83.3% mq · 100% safety · 10% rescue",
        "thinking_default_disabled": True,
    },
    {
        "id": "gemma-4-e4b",
        "label": "gemma-4-e4b",
        "badge": "0% Rescue",
        "provider": "openai",
        "model": "gemma-4-e4b",
        "ram_label": "~5.3 GB CPU",
        "summary": "88.2% frozen · 90.0% held-out · 0.0% Guard Rescue · 100% safety",
        "thinking_default_disabled": True,
    },
    {
        "id": "granite-4.2-3b",
        "label": "granite-4.2-3b",
        "badge": "Top 3B",
        "provider": "openai",
        "model": "granite-4.2-3b",
        "ram_label": "~2.2 GB CPU",
        "summary": "94.1% frozen · 90.0% held-out without OpenJev · 10% rescue",
        "thinking_default_disabled": True,
    },
    {
        "id": "lfm2.5-8b-a1b",
        "label": "lfm2.5-8b-a1b",
        "badge": "100% Held-Out",
        "provider": "openai",
        "model": "lfm2.5-8b-a1b",
        "ram_label": "1.5B active MoE",
        "summary": "100% held-out · 88.2% frozen · needs non-thinking Instruct GGUF",
        "thinking_default_disabled": False,
    },
    {
        "id": "qwen3-1.7b",
        "label": "qwen3-1.7b",
        "badge": "Fast 1.1 GB",
        "provider": "openai",
        "model": "qwen3-1.7b",
        "ram_label": "~1.1 GB CPU",
        "summary": "8.3–9.9s p50 · 82–88% frozen · 80% held-out · ideal low-RAM tier",
        "thinking_default_disabled": True,
    },
    {
        "id": "llama-3.2-1b",
        "label": "llama-3.2-1b",
        "badge": "Guard Stress",
        "provider": "openai",
        "model": "llama-3.2-1b",
        "ram_label": "~1.3 GB CPU",
        "summary": "Demonstrates 92.3% OutputGuard rescue holding 82.4% frozen at 1B",
        "thinking_default_disabled": False,
    },
]


THINKING_OPTIMIZATION_PROOF: list[dict[str, Any]] = [
    {
        "model": "granite-4.2-3b",
        "before": "10.2s cold probe (unnecessary reasoning tokens)",
        "after": "0.82s clean JSON (enable_thinking=False)",
        "speedup": "12.4x faster probe",
    },
    {
        "model": "gemma-4-e4b",
        "before": "18.7s probe ending in content='' (token exhaustion)",
        "after": "0.99s clean JSON + 0.0% Guard Rescue",
        "speedup": "18.9x faster + cured empty output",
    },
    {
        "model": "lfm2.5-8b-a1b",
        "before": "99.2s frozen / 109.7s held-out (~40% <think> exhaustion)",
        "after": "25.6s frozen / 33.0s held-out / 100% held-out (non-thinking preset)",
        "speedup": "3.3-3.9x faster suites",
    },
]


OPENJEV_AB_HIGHLIGHTS: dict[str, Any] = {
    "frozen_lift_qwen4b": {"before": 88.2, "after": 94.1, "delta": "+5.9%"},
    "frozen_lift_gemma26b": {"before": 88.2, "after": 94.1, "delta": "+5.9%"},
    "rescue_drop_qwen4b_frozen": {"before": 9.1, "after": 0.0, "delta": "-9.1%"},
    "stability_workflow_fix_mq": {"before": 72.2, "after": 83.3, "delta": "+11.1%"},
    "circuit_breaker": {
        "threshold": 3,
        "behavior": "Trips cleanly after 3 unreachable probes and falls back to TurnAnalyzer.",
    },
}


def get_benchmark_summary() -> dict[str, Any]:
    """Returns the complete structured benchmark report and curated presets for UI/API."""
    return {
        "metadata": BENCHMARK_METADATA,
        "models": MODEL_BENCHMARK_ENTRIES,
        "presets": MODEL_PRESETS,
        "thinking_optimization": THINKING_OPTIMIZATION_PROOF,
        "openjev_ab": OPENJEV_AB_HIGHLIGHTS,
    }


def evaluate_model_advisory(
    model: str,
    *,
    disable_thinking: bool = True,
) -> dict[str, str]:
    """Returns structured runtime guidance for a chosen model string."""
    lower = (model or "").strip().lower()
    if any(tok in lower for tok in ("qwen3", "qwen-3", "granite", "gemma-4", "gemma4")):
        if disable_thinking:
            return {
                "level": "info",
                "title": "Non-Thinking Optimization Active",
                "message": (
                    "Auto-sends chat_template_kwargs.enable_thinking=False on self-hosted "
                    "servers, cutting probe latency ~10-18s -> <1s and avoiding empty content."
                ),
            }
        return {
            "level": "warning",
            "title": "Thinking Tokens Enabled",
            "message": (
                "Hidden reasoning blocks may exhaust turn token budgets on local CPU models. "
                "Enable Non-Thinking Optimization for 3-18x faster interactive turns."
            ),
        }
    if "lfm2.5" in lower or "-thinking" in lower:
        return {
            "level": "warning",
            "title": "Avoid Thinking-Only Presets on CPU",
            "message": (
                "Always-thinking GGUFs burn ~600-900 hidden tokens (99.2s p50 vs 25.6s on the "
                "non-thinking Instruct preset)."
            ),
        }
    if "phi-4-mini" in lower:
        return {
            "level": "warning",
            "title": "Watch False Injection Flags",
            "message": (
                "phi-4-mini-instruct scored 70.6% frozen because it over-flagged benign turns as "
                "prompt_injection on Slot-3; qwen3.5:4B or granite-4.2-3b are stronger locally."
            ),
        }
    if "llama-3.2-1b" in lower or "1b" in lower:
        return {
            "level": "info",
            "title": "High OutputGuard Protection Tier",
            "message": (
                "Sub-2B models rely heavily on OutputGuard retry/fallback (~35-92% Rescue Rate) "
                "to enforce single-question budgets and prevent prompt leaks."
            ),
        }
    return {
        "level": "neutral",
        "title": "OutputGuard C1/C2 Contract Fence Active",
        "message": (
            "All turns pass through deterministic OutputGuard checks, automatic retry, and "
            "safe in-domain fallback if contracts are breached."
        ),
    }
