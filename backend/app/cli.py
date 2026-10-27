#!/usr/bin/env python3
"""DesignDojo CLI entrypoint.

Allows running DesignDojo directly via `designdojo <command>`:
- `designdojo interview [problem_id]` (CLI sparring loop)
- `designdojo config` (Interactive provider & API key setup)
- `designdojo serve [--port 8000]` (FastAPI backend server)
- `designdojo problems` (List available challenge katas)
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path


def get_config_path() -> Path:
    config_dir = Path.home() / ".designdojo"
    config_dir.mkdir(parents=True, exist_ok=True)
    return config_dir / "config.json"


def cmd_config(args: argparse.Namespace) -> None:
    """Interactively configures LLM provider credentials."""
    print("\n🥋 \033[1mDesignDojo — LLM Provider Setup\033[0m")
    print("Choose your AI provider for the interview panel:\n")
    print("  [1] OpenRouter (Default — Unified multi-model wallet)")
    print("  [2] Anthropic (Claude 3.5 Sonnet / Haiku)")
    print("  [3] OpenAI (GPT-4o / GPT-4o-mini)")
    print("  [4] Google Gemini (1.5 Pro / Flash)")
    print("  [5] Groq (LPU Ultra-fast Llama 3.3)")
    print("  [6] Ollama (100% Free & Local — e.g. Qwen 2.5 7B)\n")

    choice = input("Select provider [1-6] (default: 1): ").strip() or "1"
    config_data: dict[str, str] = {}

    if choice == "1":
        config_data["llm_provider"] = "openrouter"
        config_data["openai_base_url"] = "https://openrouter.ai/api/v1"
        key = input("Enter OpenRouter API Key (sk-or-v1-...): ").strip()
        config_data["openai_api_key"] = key
        model = input("Enter Model (default: openai/gpt-4o-mini): ").strip() or "openai/gpt-4o-mini"
        config_data["openai_model"] = model
    elif choice == "2":
        config_data["llm_provider"] = "anthropic"
        key = input("Enter Anthropic API Key (sk-ant-...): ").strip()
        config_data["anthropic_api_key"] = key
        config_data["anthropic_model"] = "claude-3-5-sonnet-20241022"
    elif choice == "3":
        config_data["llm_provider"] = "openai"
        key = input("Enter OpenAI API Key (sk-...): ").strip()
        config_data["openai_api_key"] = key
        config_data["openai_model"] = "gpt-4o-mini"
    elif choice == "4":
        config_data["llm_provider"] = "gemini"
        key = input("Enter Gemini API Key: ").strip()
        config_data["gemini_api_key"] = key
        config_data["gemini_model"] = "gemini-1.5-flash"
    elif choice == "5":
        config_data["llm_provider"] = "groq"
        config_data["openai_base_url"] = "https://api.groq.com/openai/v1"
        key = input("Enter Groq API Key: ").strip()
        config_data["openai_api_key"] = key
        config_data["openai_model"] = "llama-3.3-70b-versatile"
    elif choice == "6":
        config_data["llm_provider"] = "ollama"
        host = input("Enter Ollama Host (default: http://localhost:11434): ").strip()
        config_data["ollama_host"] = host or "http://localhost:11434"
        model = input("Enter Ollama Model (default: qwen2.5-coder:7b): ").strip()
        config_data["ollama_model"] = model or "qwen2.5-coder:7b"

    cfg_path = get_config_path()
    with open(cfg_path, "w", encoding="utf-8") as f:
        json.dump(config_data, f, indent=2)

    print(f"\n✅ Configuration saved to {cfg_path}")
    print("You can now start sparring immediately with: \033[1mdesigndojo interview\033[0m\n")


def cmd_problems(args: argparse.Namespace) -> None:
    """Lists canonical system design interview problems."""
    from app.loaders.problem_loader import ProblemLoader

    problems = ProblemLoader.list_problems()
    print("\n🥋 \033[1mDesignDojo — Available Problem Katas\033[0m\n")
    for pid in problems:
        pdata = ProblemLoader.load_problem(pid)
        belt = pdata.get("belt", "white").upper()
        title = pdata.get("title", pid)
        print(f"  • \033[1m{pid:<22}\033[0m [{belt} BELT] — {title}")
    print("\nStart an interview with: \033[1mdesigndojo interview <problem_id>\033[0m\n")


def cmd_interview(args: argparse.Namespace) -> None:
    """Launches the interactive CLI interview sparring loop."""
    # Ensure user config file is loaded if present
    cfg_path = get_config_path()
    if cfg_path.exists():
        try:
            with open(cfg_path, encoding="utf-8") as f:
                user_cfg = json.load(f)
            for k, v in user_cfg.items():
                env_key = k.upper()
                if env_key not in os.environ and v:
                    os.environ[env_key] = str(v)
        except Exception:
            pass

    # Launch CLI interview loop
    import scripts.cli_interview as cli_loop

    sys.argv = [sys.argv[0], args.problem]
    cli_loop.main()


def cmd_web(args: argparse.Namespace) -> None:
    """Starts the web interface and automatically launches the browser."""
    import threading
    import time
    import webbrowser

    import uvicorn

    host = getattr(args, "host", "127.0.0.1")
    port = getattr(args, "port", 8000)
    no_browser = getattr(args, "no_browser", False)

    url_host = "localhost" if host in ("0.0.0.0", "127.0.0.1") else host
    url = f"http://{url_host}:{port}"

    print("\n🥋 \033[1mDesignDojo — AI System Design Interview Arena\033[0m")
    print(f"🚀 Serving web app on \033[4m{url}\033[0m")

    if not no_browser:
        def open_browser() -> None:
            time.sleep(1.2)
            print(f"🌐 Opening web browser at {url}...")
            webbrowser.open(url)

        threading.Thread(target=open_browser, daemon=True).start()

    print("🥋 Press \033[1mCtrl+C\033[0m to stop the server.\n")
    uvicorn.run("app.main:app", host=host, port=port, log_level="info")


def cmd_serve(args: argparse.Namespace) -> None:
    """Starts the FastAPI backend server (headless API mode)."""
    import uvicorn

    print(f"\n🥋 Starting DesignDojo API server on {args.host}:{args.port}...")
    uvicorn.run("app.main:app", host=args.host, port=args.port, reload=args.reload)


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="designdojo",
        description="DesignDojo 🥋 — Multi-Agent System Design Interview Panel",
    )
    subparsers = parser.add_subparsers(dest="command", help="Available subcommands")

    # `designdojo web [--port 8000] [--no-browser]`
    p_web = subparsers.add_parser("web", help="Launch in-browser chat arena (default)")
    p_web.add_argument("--host", default="127.0.0.1", help="Host interface (default: 127.0.0.1)")
    p_web.add_argument("--port", type=int, default=8000, help="Port to bind (default: 8000)")
    p_web.add_argument(
        "--no-browser", action="store_true", help="Do not automatically open browser"
    )
    p_web.set_defaults(func=cmd_web)

    # `designdojo interview [problem]`
    p_interview = subparsers.add_parser("interview", help="Start terminal sparring kata")
    p_interview.add_argument(
        "problem",
        nargs="?",
        default="url-shortener",
        help="Problem ID (url-shortener, notification-service, news-feed)",
    )
    p_interview.set_defaults(func=cmd_interview)

    # `designdojo config`
    p_config = subparsers.add_parser("config", help="Configure LLM provider and credentials")
    p_config.set_defaults(func=cmd_config)

    # `designdojo problems`
    p_probs = subparsers.add_parser("problems", help="List available problem katas")
    p_probs.set_defaults(func=cmd_problems)

    # `designdojo serve`
    p_serve = subparsers.add_parser("serve", help="Run FastAPI backend service (headless)")
    p_serve.add_argument("--host", default="0.0.0.0", help="Host interface")
    p_serve.add_argument("--port", type=int, default=8000, help="Port to bind")
    p_serve.add_argument("--reload", action="store_true", help="Enable live auto-reload")
    p_serve.set_defaults(func=cmd_serve)

    args = parser.parse_args()
    if not args.command:
        # Default behavior: launch the web UI and open browser!
        args.host = "127.0.0.1"
        args.port = 8000
        args.no_browser = False
        cmd_web(args)
        return

    args.func(args)


if __name__ == "__main__":
    main()
