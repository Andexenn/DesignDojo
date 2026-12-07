# DesignDojo — MCP Server

`designdojo mcp` runs a Model Context Protocol server over **STDIO**, so an MCP host — Claude
Desktop, Cursor, or any other MCP client — can drive the DesignDojo panel as native tools and
resources. The server speaks the protocol on standard input/output and shuts down with the host
process.

- Implementation: `backend/src/designdojo/mcp/server.py` (`run_stdio()`)
- CLI entry point: `backend/src/designdojo/cli.py` (`designdojo mcp`)
- Panel semantics: [System Architecture](./SYSTEM_ARCHITECTURE.md),
  [Agent Contracts](./AGENT_CONTRACTS.md)

As MCP requires, the process writes **nothing to stdout except protocol frames**. Do not
`print()` in the server or wrap it in a shell that does.

---

## 1. Client configuration

The server is a plain stdio command. Register it with the command used to install DesignDojo:

```json
{
  "mcpServers": {
    "designdojo": {
      "command": "designdojo",
      "args": ["mcp"]
    }
  }
}
```

Without a global install, run it from `uv`:

```json
{
  "mcpServers": {
    "designdojo": {
      "command": "uv",
      "args": ["tool", "run", "designdojo", "mcp"]
    }
  }
}
```

A local virtualenv works the same way:

```json
{
  "mcpServers": {
    "designdojo": {
      "command": "D:\\path\\to\\DesignDojo\\.venv\\Scripts\\python.exe",
      "args": ["-m", "designdojo.cli", "mcp"]
    }
  }
}
```

The server advertises the name `designdojo` and an instruction string that tells the host to
`list_problems`, `start_interview`, `candidate_turn`, `get_whiteboard`, and `get_scorecard`.

---

## 2. Tools

All seven tools are synchronous Python functions decorated with `@mcp_server.tool()`. They call
the same `InterviewService` and checkpointer as the HTTP API, so an MCP session is a real
DesignDojo session persisted in the configured database.

### 2.1 `list_problems()`

Lists every kata in `data/problems/`.

```json
[
  {
    "id": "url-shortener",
    "title": "Design a URL Shortener (TinyURL / Bitly)",
    "difficulty": "beginner",
    "belt": "white",
    "belt_range": { "floor": "white", "ceiling": "green" },
    "prompt": "Design a URL shortener service like TinyURL or Bitly. …"
  }
]
```

`belt` and `difficulty` are derived from the kata's `belt_range` — the shipped kata files define
neither field, so the derivation always applies: `white→green` ⇒ `white`/`beginner`,
`yellow→blue` ⇒ `green`/`intermediate`, `yellow→black` ⇒ `blue`/`advanced`; any other range
falls back to the floor belt and the ceiling's difficulty (`white`/`yellow`/`green` ⇒
`beginner`, `blue` ⇒ `intermediate`, `black` ⇒ `advanced`). No parameters.

### 2.2 `start_interview(problem_id="url-shortener", target_belt=None)`

Creates a parameterized session and checkpoints the opening state.

| Argument | Type | Default | Meaning |
|---|---|---|---|
| `problem_id` | `str \| None` | `"url-shortener"` | Kata id. If omitted while `target_belt` is set, an eligible kata is sampled automatically |
| `target_belt` | `str \| None` | `None` | Requested session belt: `white`, `yellow`, `green`, `blue`, `black`, or `None` for automatic |

```json
{
  "session_id": "0b1c…",
  "message": "Welcome to the Dojo. Today's challenge: **Design a URL Shortener**…",
  "problem": "url-shortener",
  "target_belt": "green",
  "belt_range": { "floor": "white", "ceiling": "green" },
  "difficulty_score": 7.5,
  "canonical_survives": true,
  "stage": "CLARIFYING",
  "turn_count": 1,
  "active_speaker": "analyst"
}
```

`target_belt` and `belt_range` are the **sampled** values after the kata's `[floor, ceiling]`
clamp, not necessarily what was requested. An unknown kata id raises an error that lists the
available ids.

### 2.3 `candidate_turn(session_id, user_message="", whiteboard=None, action="chat")`

Runs one turn of the interview.

| Argument | Type | Default | Meaning |
|---|---|---|---|
| `session_id` | `str` | required | Session id from `start_interview` |
| `user_message` | `str` | `""` | What the candidate says |
| `whiteboard` | `str \| None` | `None` | Full whiteboard text (`Client -> LB -> API …`). Replaces the stored whiteboard when provided |
| `action` | `"chat" \| "request_wrap_up" \| "confirm_provisional" \| "advance_stage"` | `"chat"` | Protocol action |

```json
{
  "session_id": "0b1c…",
  "speaker": "analyst",
  "response": "Good. Let's quantify scope. What is your expected DAU …?",
  "stage": "CLARIFYING",
  "turn_count": 2,
  "route": { "target_agent": "analyst", "reason": "…", "…": "…" },
  "banked_functional": ["shorten a long URL into a unique short code"],
  "banked_non_functional": ["redirects must be < 100ms p99"],
  "banked_scale": ["100M new URLs/month", "10:1 read-to-write"]
}
```

`route` is the Moderator's decision record (target, reason, stage exit, balance flag, meta
intent, skill) plus the turn's `output_guard` and `turn_metrics`. `banked_*` echo the
requirements state after the turn. `action: "request_wrap_up"` asks to finish early; the
panel may answer with a request to confirm, which `confirm_provisional` accepts.

### 2.4 `get_whiteboard(session_id)`

Returns the stored whiteboard and the parsed topology.

```json
{
  "session_id": "0b1c…",
  "whiteboard": "Client -> Load Balancer -> API Service",
  "nodes": [{ "id": "load-balancer", "label": "Load Balancer", "category": "lb" }],
  "edges": [{ "source": "client", "target": "load-balancer", "label": "" }],
  "components_mentioned": ["Load Balancer", "API Service"]
}
```

Unknown sessions return `{"error": "Session '<id>' not found"}` rather than raising.

### 2.5 `get_scorecard(session_id)`

Returns the evidence gathered so far and the final scorecard when one exists.

```json
{
  "session_id": "0b1c…",
  "stage": "DEEP_DIVE",
  "turn_count": 14,
  "evidence_count": 3,
  "evidence": [{ "rubric": "data_modeling", "quote": "…", "turn": 9 }],
  "final_scorecard": null
}
```

After wrap-up, `final_scorecard` is the `ScorecardResult`: `total_score`, `belt`, `status`
(`complete` or `provisional`), `app_version`, `problem_hash`, `dimensions` (score, weight,
feedback), `evidence`, `strengths` and `weaknesses`. Every evidence quote has already passed
verbatim verification against the candidate's own turns.

### 2.6 `compact_memory(session_id, keep_recent_messages=6, keep_recent_tools=4, prune_checkpoints=False)`

Clears stale refetchable tool outputs, folds older dialogue into the deterministic summary, and
optionally prunes intermediate checkpoints. Verbatim transcript messages are preserved so quote
verification keeps working.

| Argument | Type | Default |
|---|---|---|
| `keep_recent_messages` | `int` | 6 |
| `keep_recent_tools` | `int` | 4 |
| `prune_checkpoints` | `bool` | `false` |

Returns the service's compaction summary object; errors are returned as `{"error": "…"}`.

### 2.7 `refetch_tool_output(session_id, tool_index)`

Recomputes a previously cleared refetchable tool call from the pure tool implementation.

```json
{
  "session_id": "0b1c…",
  "tool_index": 4,
  "tool": "estimate_qps",
  "args": { "volume": 100000000.0, "period": "month" },
  "was_cleared": true,
  "refetched_result": { "…": "…" }
}
```

An out-of-range index returns `{"error": "tool_index N out of range (0..M)"}`; an unknown
session returns `{"error": "Session '<id>' not found"}`.

Only these tools are refetchable: `stage_gate_status`, `estimate_qps`, `get_canon_pitfalls`,
`simulate_load`, `get_consistency_reference`, `get_scale_facts`, `get_failure_catalog`. Ledger
records (`advance_stage`, `calculate_score`) are never cleared and do not need refetching.

---

## 3. Resources

| URI template | Returns |
|---|---|
| `designdojo://problems/{problem_id}` | The full kata JSON (`ProblemLoader.load_problem`), pretty-printed — prompt, seed requirements, expected components, clarification bank, question bank, pitfalls, structural metadata and rubric anchors |
| `designdojo://sessions/{session_id}/state` | The current `InterviewState` snapshot as pretty-printed JSON (stage, turn count, requirements, design doc, whiteboard graph, coverage, tool calls, memory, scorecard draft/final, recent messages) |

Both resources return a JSON document containing an `error` field instead of failing when the
kata or session does not exist.

---

## 4. Provider and fallback behaviour

The MCP server builds the same `InterviewService` and checkpointer as the API, so model
selection follows the standard precedence chain in `Settings`:

1. Explicit keyword arguments (not used by the MCP server).
2. Process environment variables (`LLM_PROVIDER`, `OPENROUTER_API_KEY`, `ANALYZER_MODEL`, …).
3. The app `.env` file: `DESIGNDOJO_ENV_FILE` if set; `<repo>/.env` in a source checkout; nothing
   for a packaged install.
4. **`~/.designdojo/config.json`** — the file written by `designdojo config` and by the local
   Settings modal.
5. Built-in defaults — `mock`.

So an MCP server started by a desktop host inherits nothing from your shell by default: with no
environment and no user config it runs on the deterministic `mock` provider, and every tool works
offline with canned-but-valid panel replies. Configure a provider once with `designdojo config`
(the file is reused by the CLI, the web app, and MCP), or export `LLM_PROVIDER` plus the matching
key in the client's environment block.

Per-aspect settings (`ANALYZER_*`, `INTERVIEWER_*`/`RENDERER_*`, `VISION_*`) apply here exactly
as they do over HTTP, because both go through `Settings.resolve_task_target()` and
`get_llm_client(task=...)`. MCP calls carry no per-request BYOK headers, so the server-side
configuration is what the tools use.

Session state is stored wherever the running configuration points — SQLite at
`CHECKPOINT_DB_PATH` by default — so an MCP session is visible to the web UI and the CLI on the
same machine, and `get_scorecard` works on sessions begun elsewhere.
