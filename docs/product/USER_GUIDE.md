# DesignDojo — User Guide

This guide covers the three candidate surfaces — the browser arena, the terminal, and the
Model Context Protocol server — plus configuration, accounts, and troubleshooting.

- Product summary and concepts: [Product Overview](./OVERVIEW.md)
- HTTP contracts behind the UI: [API and Streaming](../architecture/API_AND_STREAMING.md)

---

## 1. Getting started

```bash
# Run without installing (no Node.js needed)
uvx --from dojo-interview-arena designdojo

# Or install and run
pip install dojo-interview-arena
designdojo
```

Running `designdojo` with no subcommand is the same as `designdojo web`: it starts the server,
picks the next free port if the requested one is busy, and opens `http://localhost:8000` in
your browser. The packaged app serves the compiled web bundle and the API from one process.

The first launch has **no model configured**. The engine falls back to the deterministic
`mock` provider so the UI works offline; open **Settings** and attach a provider to get live
panel dialogue.

---

## 2. Command-line interface

```text
designdojo [command]
```

| Command | Flags | What it does |
|---|---|---|
| `designdojo` / `designdojo web` | `--host` (default `127.0.0.1`), `--port` (default `8000`), `--no-browser` | Starts the unified web app and opens the browser unless `--no-browser` is set. If the port is in use, it starts on the next free port and prints the new URL. |
| `designdojo interview [problem_id]` | positional kata id (default `url-shortener`) | Runs the interactive terminal sparring loop against the same panel. |
| `designdojo config` | none | Interactive provider setup. Writes `~/.designdojo/config.json` (replacing it). Offers OpenRouter, Anthropic, OpenAI, Google Gemini, Groq, and Ollama. |
| `designdojo problems` | none | Lists every kata id with its `FLOOR->CEILING` belt range and title. |
| `designdojo serve` | `--host` (default `0.0.0.0`), `--port` (default `8000`), `--reload` | Runs the FastAPI backend headless (container / service mode) without opening a browser. |
| `designdojo traces [session_id]` | `--limit` (default `10`), `--stats`, `--clear` | Prints recent execution traces with an ASCII span waterfall, aggregate statistics, or clears stored traces. |
| `designdojo mcp` | none | Runs the STDIO Model Context Protocol server. See [MCP Server](../architecture/MCP_SERVER.md). |

Examples:

```bash
designdojo interview news-feed          # terminal kata
designdojo problems                     # list katas and belt ranges
designdojo traces --stats               # latency, tokens, success rate, speakers
designdojo traces <session_id> --limit 5
designdojo serve --port 9000 --reload   # headless API with auto-reload
```

---

## 3. Configuration (`ConfigModal.tsx`)

The Settings modal opens from the header of the lobby or the arena. It has four tabs —
**provider**, **routing**, **integrations**, and **diagnostics** — and their contents depend on
the deployment mode reported by `GET /api/config/capabilities`.

### Provider tab

- Provider, model ID, base URL, API key, and a **Disable thinking** toggle (sends
  `chat_template_kwargs.enable_thinking = false` to compatible OpenAI hosts).
- Model discovery: the **Models** action calls `POST /api/config/models` to list the server's
  real model IDs (`llama.cpp`, Ollama `/api/tags`, OpenRouter, OpenAI, Gemini, Groq), so you
  can pick a model instead of typing it.
- **Connect with OpenRouter** starts a browser OAuth PKCE flow. The key exchange happens in
  the browser and the scoped key is kept in tab memory only.
- OpenJev controls: enable/disable, `active` or `shadow` mode, `selective` or `always`
  strategy, verifier URL, and key. **Test connection** probes `POST /api/config/jev/health`.

### Routing tab

Per-aspect model overrides:

| Aspect | Role in the pipeline |
|---|---|
| **Turn Analyzer** (`analyzer`) | Slot-3 analysis: intent, extracted requirements, evidence quotes |
| **Interviewer Replies** (`interviewer`) | Slot-1 speech rendering for every panel speaker |

`vision` is accepted by the API and stored for forward compatibility; the shipped pipeline
does not call a vision model.

### Integrations tab

**Local mode only.** Opens and closes the managed SSH tunnel to a remote LLM/OpenJev VM
(`GET /api/config/ssh/status`, `POST /api/config/ssh/connect`, `POST /api/config/ssh/disconnect`)
and lists SSH config host aliases. In cloud mode these endpoints return 403.

### Diagnostics tab

**Execution Traces** (off by default) shows the Traces surface for signed-in accounts. Traces
include prompts, routing decisions and guard metadata, so they stay hidden until you opt in.
The preference is stored per browser (`designdojo_diagnostics_v1`); turning it off hides the
Traces buttons and clears the list immediately. Guests never see traces or conversation history.

### Where credentials live

| Mode | Storage |
|---|---|
| Local | `~/.designdojo/config.json`, `DESIGNDOJO_ENV_FILE` (or `<repo>/.env`), process environment |
| Cloud | Nothing is persisted server-side. BYOK settings stay in browser `sessionStorage` and travel as per-request headers; model/provider sales are sent per request and discarded. |

`POST /api/config` (server-side save) is rejected with **HTTP 403** in cloud mode; that is
expected, not an error to fix.

---

## 4. The Dojo Lobby (`/`, `DojoLobby.tsx`)

The lobby is the entry point before a session starts. It is served at `/`; starting a session
moves the browser to `/arena/`.

- **Kata catalogue.** A searchable, belt-filterable grid of katas. Filtering matches title,
  prompt and id; the belt filter keeps katas whose `[floor, ceiling]` range includes the
  chosen belt. Each card shows the belt span, e.g. `White → Green`.
- **Target belt picker.** `Auto`, `white`, `yellow`, `green`, `blue`, `black`. `Auto` lets the
  sampler choose.
- **Enter Dojo.** Starts a session and switches to the arena.
- **Demo sessions.** The lobby has no demo or stage-shortcut buttons; every session starts from
  **Enter Dojo**. Backend-seeded fixtures (`mid_clarifying`, `requirements_complete`,
  `deep_dive`, `wrap_ready`) still exist via `POST /interview/start` with `demo_stage`, and a
  session started that way is labelled as demo data and excluded from quota accounting and
  aggregate statistics.
- **Panel strip.** Click a specialist chip to read its role and focus.
- **Header controls.** Conversations, Traces, Settings, and the account control.

---

## 5. Conversation sidebar (`ConversationSidebar.tsx`)

Opened from the header. On desktop it is a persistent 300–320 px pane; on mobile it slides
over the arena with a dismiss backdrop.

- **Search** appears once there are four or more sessions and matches title, kata id, message
  preview, and stage.
- **Groups:** *Pinned*, *In progress*, and *Scored*. Scored rows show `score/100 · Belt`.
- **Row actions:** **Pin / Unpin**, **Rename** (empty name resets to the kata title, max 160
  characters), and a two-step **Delete** (the row asks for confirmation first).
- **Resume.** Clicking a row loads its latest checkpoint back into the arena. Scored sessions
  open in read-only review.

Actions map to `PATCH /interview/{session_id}` and `DELETE /interview/{session_id}`.

---

## 6. The arena (`/arena/`, `app/(dojo)/dojo-app.tsx`)

### Chat turns

Type a message and press **Enter** (Shift+Enter for a newline). While a turn is running the
composer accepts queued follow-ups, sent one at a time when the current answer finishes.

Above the composer the panel offers 2–4 **quick replies** derived from the current stage and the
requirements you have already banked (for example *What's the expected write volume?* or *Move to
deep dive*). Click one to send it. The chips hide while a turn is running, as soon as you start
typing, and on replayed demo sessions. Questions come from the kata's clarification bank, so a
chip never suggests numbers that contradict your session's scale tuple.

The transcript renders each speaker with its own crest and accent. Below a message you may
see:

- **Turn metrics** — duration, prompt/completion tokens, context size, decode speed (tok/s),
  compaction count.
- **OutputGuard badge** — "OutputGuard Rescued (n retry)" or "OutputGuard Fallback Applied",
  with the violated rule names when the post-LLM fence had to intervene.
- **Model unreachable** — an offline fallback notice with the error kind when the provider
  call failed.

The composer's footer shows remaining session budget and approximate context tokens.

### `@mentions`

Type `@` to open the mention menu; `Tab`/`Enter` inserts the handle.

| Handle | Addresses |
|---|---|
| `@analyst` | Requirements Analyst |
| `@architect` | Data Architect |
| `@skeptic` | Scalability Skeptic |
| `@hiring_manager` | Hiring Manager |

`@data` is accepted as a short alias for the Data Architect, and `@hm` for the Hiring Manager.
An explicit mention gives that specialist the floor for the next turn (subject to the
Moderator's stage rules — for example `@hm` during `CLARIFYING` is redirected to the stage's
specialist with a note about role timing).

### Slash commands

| Command | Effect |
|---|---|
| `/estimate` | Composes a capacity-estimate request |
| `/diagram` | Composes a component / data-flow walkthrough request |
| `/hint` | Composes a request for a nudge without the answer |
| `/wrap-up` | Requests the final scorecard (`action: request_wrap_up`) |

### Stage and wrap-up actions

The composer's **⋯ menu** (hidden at `WRAP_UP`) offers:

- **Advance stage** — asks to move to the next stage (`action: advance_stage`). The
  deterministic gate still decides; if criteria are missing the Moderator names what is
  missing.
- **Request wrap-up** — asks to finish early (`action: request_wrap_up`). If the panel agrees,
  a **Confirm Provisional Wrap-Up** pill appears; confirming
  (`action: confirm_provisional`) produces a provisional White Belt scorecard with the
  missing dimensions listed.

### Rewind, regenerate, and message actions

Hovering an assistant message reveals a small action bar:

- **Copy** — copies the message text as Markdown.
- **Regenerate** (last assistant reply only) — re-runs that turn from its pre-turn checkpoint
  instead of appending a new one.
- **Trace** — opens the trace for that turn in the Trace Inspector.
- **Rewind** (candidate turns from turn 2 on, while the session is live) — discards everything
  after the chosen turn and restores the checkpoint from before it, after a confirmation
  dialog. Turn 1 is the opening prompt and cannot be rewound to.

### Memory compaction

Long sessions are compacted automatically: stale refetchable tool outputs are cleared and
older dialogue is folded into a deterministic summary, while the verbatim transcript is kept
for evidence verification. The transcript footer shows `compacted ×N` once compaction has
occurred. No manual action is required.

---

## 7. The workspace drawer (`WorkspaceDrawer.tsx`)

A resizable side panel (340–640 px, drag the left edge) with four tabs. It opens
automatically on desktop when a session starts.

### Design Doc (`DesignDocPanel.tsx`)

A live, engine-sourced document with sections **Functional**, **Non-functional**,
**Capacity**, **Core APIs**, **Data model**, and **Settled trade-offs**. Sections only grow —
an empty section says so rather than guessing.

### Architecture (`ArchitectureCanvas.tsx`)

The interactive whiteboard, with two editor modes that stay in sync:

- **Draw** — a canvas of nodes and arrows. Choose a palette preset (Client, CDN, Load
  Balancer, API Gateway, API Service, Worker Pool, Redis Cache, Kafka Queue, PostgreSQL,
  DynamoDB, Object Store, External API) or add a custom node, then drag to arrange, use the
  connect tool to draw arrows, and undo up to 30 steps. The canvas supports pan, zoom,
  auto-layout, and SVG/PNG export. Expand it to a full-canvas overlay for large diagrams.
  When the Skeptic is running a failure drill, affected nodes are highlighted.
  The diagram is **sent with every turn automatically** (the panel sees the component
  list); use **Attach** to also post the rendered PNG into the conversation as an image
  message.
- **Text** — plain arrow syntax such as:

  ```text
  Client -> Load Balancer -> API Service
  API Service -> Redis
  API Service -> PostgreSQL
  ```

  Editing the text re-parses the diagram; editing the canvas rewrites the text. The canvas
  serialises to `A -> B` lines so the backend `GraphBuilderWorker` can read the topology on
  every turn. A **Panel-Tracked Components** summary lists what the panel has recognised.

### Discovered

Everything the engine has banked from your answers, with zero spoilers: **Scale & Traffic**,
**Functional Scope**, **Non-Functional**, and a **Deep-Dive Coverage** chip row (covered vs.
outstanding).

### Rubric (`RubricProgressPanel.tsx`)

The four interview stages with the current one highlighted, plus the canonical deep-dive
coverage checklist. Each topic is marked **Addressed** or **Outstanding**; addressed topics
show the turn number and the evidence quote that covered them.

### Mermaid diagrams

Fenced ```` ```mermaid ```` blocks in panel replies render as SVGs in strict security mode; if
a diagram cannot be parsed, the source is shown instead.

---

## 8. Diagram attachments and the full-resolution lightbox

You can attach **one image per turn**: PNG, JPEG or WebP, up to **4 MiB**. Attach it with the
image button, paste it from the clipboard, or drag and drop it onto the composer.

1. The composer shows a **pre-send preview** with filename, media type and size, plus a
   remove button. Rejected files (wrong type or too large) produce an inline message.
2. On send, the browser uploads the raw bytes to `POST /interview/{session_id}/attachments`
   and receives an attachment reference. The turn then references the stored file instead of
   re-sending bytes.
3. In the transcript the attachment appears as a **persisted thumbnail** fetched through the
   authenticated download route. If the bytes are no longer reachable, it degrades to a
   filename chip.
4. Clicking a thumbnail opens the **lightbox** (`AttachmentLightbox.tsx`): start fitted to the
   screen, toggle to **100%** with scroll (so arrows and labels stay crisp), **Download** the
   original, and close with **Escape**, the close button, or a click on the backdrop.

Images are validated by magic number server-side, never by the declared content type. The
panel does **not** read the image content: attachment ingestion into the engine is not
shipped.

---

## 9. Scorecard modal (`ScorecardModal.tsx`)

When the session ends, the scorecard modal shows:

- Belt and `total_score/100`, flagged **Validated** or **Provisional**.
- The four rubric dimensions with `score/5`, weight, and expandable feedback.
- **Strengths** and **Next Steps**.
- **Verbatim Transcript Receipts** — the quoted turn and rubric for each evidence item.

Footer actions: **Print** (browser print of the modal) and **Choose Another Challenge**,
which returns to the lobby.

### Markdown export

The shared scorecard view (`SharedScorecardView.tsx`) offers a **Markdown** download built by
`lib/scorecard-markdown.ts`. The report contains the kata, belt, score, status, a rubric
table (dimension, score, weight, feedback), strengths, next steps, and one blockquote per
evidence item. The file is named `<kata-slug>-scorecard.md`.

---

## 10. Shareable read-only links

From the scorecard modal, **Share scorecard** calls `POST /interview/{session_id}/share` and
returns a URL of the form `…/share/?token=…`, which can be copied. **Revoke** calls
`DELETE /interview/{session_id}/share`.

The `/share` page (`app/share/page.tsx`) fetches `GET /interview/shared/{token}` and renders
the scorecard read-only. A link exposes the belt, score, dimensions, strengths, next steps
and evidence quotes — never the transcript, traces, or account details. Links expire after
`AUTH_SHARE_TOKEN_DAYS` (default 30 days), and accessing an invalid or expired token shows
"Scorecard unavailable".

---

## 11. Accounts, guests, and usage (cloud deployments)

### Guest sessions

In cloud mode you can start a session without an account. The server returns a signed guest
token that owns the session; the browser stores it and sends it as a bearer token.

### Save progress

While signed out with an active interview, the header account control reads **Save progress**.
Signing up or signing in opens `AuthModal.tsx` and then calls `POST /auth/claim-guest`, which
adopts the guest's sessions onto the new account. The call is idempotent — repeating it is a
no-op.

### Account menu (`AccountMenu.tsx`)

Signed-in users see initials, display name and email, and a **Sign out** item that revokes the
refresh token and clears local state. Access tokens are short-lived (`15m` by default) and are
refreshed transparently before expiry.

### Usage meter and quota card

- `UsageMeter.tsx` shows a small runway bar above the composer: *"N of M turns left"* and when
  the hourly window resets. It turns amber near the limit.
- `QuotaExhaustedCard.tsx` replaces the composer once the hourly Free Tier turns are spent,
  explaining that progress is saved and offering **Use your own key** (BYOK) or **Upgrade**.

Signed-in users carry their allowance as `user:<id>`; anonymous callers are charged per IP, so
rotating a guest token does not reset the budget.

---

## 12. Trace inspector (`TraceDrawer.tsx`)

Click **Traces** in the header, or **Trace** on a message, to open the inspector. The Traces
button is account-only and hidden until **Settings → Diagnostics → Execution Traces** is
enabled (off by default, because traces expose prompts and routing metadata).

- **List** — recent traces with speaker, model, provider, duration, tokens and status.
  Filter by session or status; the server caps how many traces are returned.
- **Statistics** — total traces, success rate, average latency, token totals, speaker and
  provider distributions, and the trace database location.
- **Detail** — a span waterfall for the turn (`turn`, `turn_analyzer`, `openjev.decide`,
  `moderator.route`, `<speaker>.render`, `turn.overhead`) with attributes such as the analyzer
  model, intent, token usage, OpenJev gate results, and OutputGuard violations.

CLI equivalent: `designdojo traces`, `designdojo traces --stats`,
`designdojo traces <session_id> --limit 5`, `designdojo traces --clear`.

Traces contain prompts and internal reasoning, so they are readable only by the owner of the
session; share links never grant trace access.

---

## 13. Troubleshooting

| Symptom | Likely cause |
|---|---|
| Panel replies look canned or repetitive | No provider configured; the engine is using the `mock` provider. Open Settings and attach a key, or run `designdojo config`. |
| "Model unreachable — offline fallback used" | The provider call failed (bad key, wrong base URL, timeout). The turn still completes using deterministic fallbacks. |
| Attach fails immediately | Wrong file type, or over 4 MiB. |
| "Port 8000 is busy" | `designdojo web` moved to the next free port; use the URL it printed. |
| Save fails with HTTP 403 in cloud | `POST /api/config` is intentionally disabled server-side in cloud mode; use BYOK in the browser instead. |
| Ollama rejected in cloud | Local models cannot be reached from the hosted service (HTTP 422). Run `uvx designdojo serve` locally instead. |
| Share link says "invalid or has expired" | The link was revoked, or the 30-day window elapsed. |

`Design Doc` is a merge-only projection of engine state (requirements, capacity,
explicit `METHOD /path` pairs, database/storage nodes from the whiteboard, and
covered trade-offs); it never invents content, so sections stay empty until the
interview establishes them. `Discovered` lists the verified requirements and
coverage notes the engine has banked. A topic is covered only by an **asserted
decision** in DEEP_DIVE — asking "can we cache fees?" is not evidence. Bank quotes
are stored whole (clipped only at word boundaries if very long), so figures such
as `2,000ms` are never cut. Cache/CDN nodes are architecture, not data entities,
so they no longer appear under Data Model.
