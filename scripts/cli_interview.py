#!/usr/bin/env python3
"""DesignDojo Interactive CLI Interview Loop.

Conducts a live system design interview in the terminal with the AI panel.
Supports multi-provider backends (OpenRouter, OpenAI, Anthropic, Gemini, Ollama).
"""

from __future__ import annotations

import os
import sys
import uuid

# Ensure backend modules are on sys.path
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, ".."))
BACKEND_DIR = os.path.join(REPO_ROOT, "backend")
BACKEND_SRC = os.path.join(REPO_ROOT, "backend", "src")

if BACKEND_SRC not in sys.path:
    sys.path.insert(0, BACKEND_SRC)
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

# Safely reconfigure standard I/O streams to avoid UnicodeDecodeError / UnicodeEncodeError
for stream in (sys.stdin, sys.stdout, sys.stderr):
    if hasattr(stream, "reconfigure"):
        try:
            stream.reconfigure(errors="replace")
        except Exception:
            pass

from designdojo.constants.interview import make_speaking_turns  # noqa: E402
from designdojo.core.sanitizer import sanitize_str  # noqa: E402
from designdojo.graph.builder import process_turn  # noqa: E402
from designdojo.graph.checkpointer import checkpointer  # noqa: E402
from designdojo.loaders.problem_loader import ProblemLoader  # noqa: E402
from designdojo.models.state import ChatMessage, InterviewState, TurnAction  # noqa: E402

# ANSI Color Codes for Terminal Dojo Aesthetic
COLOR_RESET = "\033[0m"
COLOR_BOLD = "\033[1m"
COLOR_DIM = "\033[2m"
COLOR_AMBER = "\033[38;5;214m"  # Moderator / Sensei
COLOR_SKY = "\033[38;5;39m"  # Requirements Analyst / Kenshi
COLOR_INDIGO = "\033[38;5;99m"  # Data Architect / Kaji-shi
COLOR_CRIMSON = "\033[38;5;196m"  # Scalability Skeptic / Kumite
COLOR_EMERALD = "\033[38;5;42m"  # Hiring Manager / Shihan
COLOR_GRAY = "\033[38;5;244m"
COLOR_GREEN = "\033[38;5;48m"


SPEAKER_COLORS = {
    "moderator": COLOR_AMBER,
    "analyst": COLOR_SKY,
    "architect": COLOR_INDIGO,
    "skeptic": COLOR_CRIMSON,
    "hiring_manager": COLOR_EMERALD,
}

SPEAKER_TITLES = {
    "moderator": "道場主 (Sensei / Moderator)",
    "analyst": "剣士 (Kenshi / Requirements Analyst)",
    "architect": "鍛冶師 (Kaji-shi / Data Architect)",
    "skeptic": "組手 (Kumite / Scalability Skeptic)",
    "hiring_manager": "師範 (Shihan / Hiring Manager)",
}


def print_banner(problem_title: str, belt: str, prompt: str) -> None:
    print(f"\n{COLOR_AMBER}{'=' * 68}{COLOR_RESET}")
    print(f"{COLOR_BOLD}{COLOR_AMBER}  🥋 DesignDojo — Terminal Sparring Kata{COLOR_RESET}")
    print(f"{COLOR_AMBER}{'=' * 68}{COLOR_RESET}")
    belt_tag = f"({COLOR_AMBER}{belt.upper()} BELT{COLOR_RESET})"
    print(f"  {COLOR_BOLD}Problem:{COLOR_RESET} {problem_title} {belt_tag}")
    print(f"  {COLOR_DIM}Prompt:{COLOR_RESET}  {prompt}")
    print(f"{COLOR_GRAY}{'-' * 68}{COLOR_RESET}")
    cmd_help = (
        "Commands: '@agent' to address a specialist | "
        "'/advance', '/wrap', '/provisional' for stage controls | 'exit' to quit."
    )
    print(f"  {COLOR_DIM}{cmd_help}{COLOR_RESET}\n")


def print_status_bar(state: InterviewState) -> None:
    stage_str = f"{COLOR_BOLD}{COLOR_GREEN}[Stage: {state.stage}]{COLOR_RESET}"
    turn_str = f"{COLOR_GRAY}Turn {state.turnCount}/20{COLOR_RESET}"
    scale_count = len(state.requirements.scaleEstimates)
    req_count = len(state.requirements.functional) + len(state.requirements.nonFunctional)
    comp_count = len(state.componentsMentioned)
    metrics_str = (
        f"{COLOR_DIM}Scale: {scale_count} | Reqs: {req_count} | "
        f"Components: {comp_count}{COLOR_RESET}"
    )
    print(f"\n{COLOR_GRAY}{'─' * 68}{COLOR_RESET}")
    print(f" {stage_str}  {turn_str}  {metrics_str}")
    print(f"{COLOR_GRAY}{'─' * 68}{COLOR_RESET}\n")


def main() -> None:
    problem_id = sys.argv[1] if len(sys.argv) > 1 else "url-shortener"
    try:
        problem_data = ProblemLoader.load_problem(problem_id)
    except Exception as e:
        print(f"Error loading problem '{problem_id}': {e}")
        available = ProblemLoader.list_problems()
        print(f"Available problems: {', '.join(available)}")
        sys.exit(1)

    session_id = str(uuid.uuid4())

    # Opening Analyst turn (passive/invitational)
    opening_msg = (
        f"🥋 Welcome to the Dojo. Today's challenge: {problem_data.get('title', problem_id)}.\n"
        "Take it from here. What clarifying questions do you have before we look at architecture?"
    )
    state = InterviewState(
        problem=problem_id,
        stage="CLARIFYING",
        turnCount=1,
        lastSpeaker="analyst",
        speakingTurns=make_speaking_turns("analyst"),
        messages=[
            ChatMessage(
                role="assistant",
                sender="analyst",
                content=opening_msg,
            )
        ],
    )
    checkpointer.save_state(session_id, state)

    print_banner(
        problem_title=problem_data.get("title", problem_id),
        belt=problem_data.get("belt", "white"),
        prompt=problem_data.get("prompt", ""),
    )

    speaker_color = SPEAKER_COLORS.get("analyst", COLOR_SKY)
    speaker_title = SPEAKER_TITLES.get("analyst", "Requirements Analyst")
    print(f"{COLOR_BOLD}{speaker_color}[{speaker_title}]{COLOR_RESET}")
    print(f"{opening_msg}\n")

    while True:
        try:
            print_status_bar(state)
            user_input = sanitize_str(input(f"{COLOR_BOLD}> You:{COLOR_RESET} ").strip())
            if not user_input:
                continue
            if user_input.lower() in ("exit", "quit", "q"):
                end_msg = "Dojo sparring session ended. Bow to the panel (礼). Sayonara!"
                print(f"\n{COLOR_AMBER}{end_msg}{COLOR_RESET}\n")
                break

            action: TurnAction = "chat"
            message_body = user_input
            lower_cmd = user_input.lower()
            if lower_cmd == "/wrap" or lower_cmd.startswith("/wrap "):
                action = "request_wrap_up"
                message_body = user_input[5:].strip()
            elif lower_cmd == "/provisional" or lower_cmd.startswith("/provisional "):
                action = "confirm_provisional"
                message_body = user_input[12:].strip()
            elif lower_cmd == "/advance" or lower_cmd.startswith("/advance "):
                action = "advance_stage"
                message_body = user_input[8:].strip()

            # Process turn through Moderator supervisor and panel
            speaker, response_text, state = process_turn(
                state=state,
                user_message=message_body,
                action=action,
            )
            checkpointer.save_state(session_id, state)

            s_color = SPEAKER_COLORS.get(speaker, COLOR_RESET)
            s_title = SPEAKER_TITLES.get(speaker, speaker.title())

            print(f"\n{COLOR_BOLD}{s_color}[{s_title}]{COLOR_RESET}")
            print(f"{response_text}\n")

            if state.stage == "WRAP_UP" and speaker == "hiring_manager":
                done_msg = "🥋 Kata Complete! Scorecard compiled."
                print(f"\n{COLOR_BOLD}{COLOR_EMERALD}{done_msg}{COLOR_RESET}\n")
                break

        except (KeyboardInterrupt, EOFError):
            pause_msg = f"Sparring paused. Progress saved to checkpoint {session_id[:8]}..."
            print(f"\n\n{COLOR_AMBER}{pause_msg}{COLOR_RESET}\n")
            break


if __name__ == "__main__":
    main()
