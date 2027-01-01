# Frontend Architecture

The candidate surface is a Next.js 14 App Router application in `frontend/`. It renders the
lobby, the interview arena, the workspace drawer, the scorecard and the public share page, and
talks to the FastAPI engine exclusively over HTTP and Server-Sent Events (SSE).

Related documents:

- [API and Streaming](./API_AND_STREAMING.md) — endpoints, SSE frame contract, auth headers.
- [Agent Behavioral Contracts](./AGENT_CONTRACTS.md) — the C1/C2/C9 rules the UI surfaces.
- [Data and Storage](./DATA_AND_STORAGE.md) — persistence behind the API.

---

## 1. Build and delivery

`frontend/next.config.mjs` sets:

```js
const nextConfig = {
  output: 'export',        // static HTML export, no Node server
  trailingSlash: true,     // every route is a directory with index.html
  images: { unoptimized: true },
};
```

`npm run build` produces a fully static bundle in `frontend/out`. There is no server-side
rendering and no Next.js API routes; the browser fetches everything from the FastAPI origin.

The packaged/container build copies `frontend/out` into `backend/src/designdojo/static/`. On
startup `designdojo/main.py` checks for `static/index.html`:

- When present, `GET /` serves that `index.html` with `metadataBase`-derived OpenGraph URLs
  rewritten to the request origin, and the whole directory is mounted at `/` via
  `StaticFiles(..., html=True)` so `/share/` and other exported routes resolve.
- When absent (development), `GET /` returns a small JSON status object.

`backend/src/designdojo/static/` is build output: it is gitignored and untracked. Edit
`frontend/src` only.

`frontend/src/app/layout.tsx` is the single root layout: it loads KaTeX CSS and the global
stylesheet, declares the site metadata/OpenGraph block, and loads the Google fonts. The candidate
screens live in the `(dojo)` route group (below); there is no client provider tree, and state
lives in the group's shell.

The dojo uses one stateful client shell for two URLs so a live interview survives navigation:

| URL | Screen | Route file |
|---|---|---|
| `/` | Lobby — kata and belt selection, conversation list | `src/app/(dojo)/page.tsx` |
| `/arena/` | Live interview — top bar, transcript, composer, workspace | `src/app/(dojo)/arena/page.tsx` |
| `/share/?token=…` | Public read-only scorecard | `src/app/share/page.tsx` |

`src/app/(dojo)/layout.tsx` renders `dojo-app.tsx`, and the two page files are route markers.
The shell derives the active view from `usePathname()` and `navigate()` pushes `/` or `/arena/`;
because both routes share the layout, the shell stays mounted and the session state is not reset.
`/arena/?session=<id>` deep-links to a saved interview, and a bare `/arena/` reopens the most
recent session id from `lib/session-storage.ts` (falling back to the lobby when there is none).

Runtime dependencies (from `frontend/package.json`): `next`, `react`, `react-dom`,
`react-markdown` (with `remark-gfm`, `remark-math`, `remark-breaks`, `rehype-sanitize`,
`rehype-katex`, `rehype-highlight`), `mermaid`, `lucide-react`, `clsx`, `tailwind-merge` and
`katex`. Tests run on Vitest + Testing Library (`npm test`).

---

## 2. Interview state lifecycle (`src/app/(dojo)/dojo-app.tsx`)

`DesignDojoApp` is a single client component that owns the whole interview. It has two views
driven by the URL: `"lobby"` at `/` (`<DojoLobby>`, kata and belt selection, conversation list)
and `"arena"` at `/arena/` (top bar, stage pipeline, transcript, composer, workspace drawer).

### Session creation and resumption

- **Creation** — `startInterview(probId, targetBelt)` resets every session-scoped
  piece of state, aborts any in-flight request, and issues `POST /interview/start` with
  `{ problem, target_belt }`. A 90 s `AbortController` timeout bounds the call.
  A `401` while a stored guest token exists drops the token and retries once. The response's
  `state` hydrates stage, turn count, speaker, design doc, coverage and `route.turn_metrics`,
  and `guest_token` (cloud only) is stored by `rememberGuestToken`.
- **Resumption** — `resumeConversation(sessionId)` runs `GET /interview/{sid}` and
  `applyInterviewSession` rebuilds the transcript from `state.messages`. Candidate turns render
  `original_content` (pre-translation text) when present; `turnNumber` is re-derived by
  counting candidate turns. `403`/`404` forget the session id and drop it from the list.
- **Conversation list** — account-only. `fetchConversations` calls
  `GET /interview/sessions?limit=50` only for a signed-in user (or in local single-tenant mode);
  guests get `403` from the server and the Conversations/Traces affordances are hidden. This
  keeps history behind an account so a lost guest token cannot expose old runs. Rename/pin go
  through `PATCH /interview/{sid}` (`{ title, pinned }`); delete uses `DELETE /interview/{sid}`.
  `lib/session-storage.ts` keeps the last 50 known session ids in `localStorage`.
- **Sign-out** — `revokeAuthSession` posts `/auth/logout`, local state is cleared, the view
  returns to the lobby.

### Message list and optimistic updates

`messages: ChatMessageItem[]` is the rendered transcript. Senders are `candidate`, `system`
stage separators, and panel agents (`analyst`, `architect`, `skeptic`, `hiring_manager`,
`moderator`), each styled from `lib/dojo-constants.ts` (`AGENTS`).

On submit, `sendTurn` appends the candidate bubble immediately (optimistic), then streams the
reply. Streaming tokens are buffered and flushed at most once per animation frame
(`requestAnimationFrame`) into a provisional bubble whose id is `agent-stream-{clientTurnId}`,
which avoids a re-render per token. The `done` frame is authoritative: the provisional bubble
is removed and the guarded final message(s) are appended from `state.route.turn_messages`
(each panelist bubble keeps its own sender), falling back to `data.response`.

If the user submits while a turn is running, the text is pushed onto `queuedQuestions` and an
effect drains the queue one turn at a time once the request settles. Each assistant bubble can
carry `outputGuard`, `llmError` and `turnMetrics` metadata rendered under the message. The
OutputGuard badge is diagnostics-only: it appears when the local Diagnostics preference is
enabled; the transcript otherwise shows just the panel message.

### Turn submission and abort

- Endpoint: `POST /interview/{sid}/turns/stream`, `Accept: text/event-stream`, body
  `{ session_id, user_message, whiteboard?, client_turn_id, action, attachments?, regenerate_turn? }`.
  `action` is `chat`, `request_wrap_up`, `confirm_provisional` or `advance_stage`.
- `client_turn_id` (`web-{timestamp}`) keys server-side idempotency; the last payload is kept in
  `lastTurnPayloadRef` so the error banner's **Retry** replays the same id instead of
  double-counting the turn.
- **Abort** — `stopGenerating` sets `stopRequestedRef` and aborts the `AbortController`. The
  server still completes and checkpoints the turn, so the client silently drops the partial
  bubble. Timeouts surface as "Request timed out after 90s" from the AbortError path.
- **Regenerate** — `regenerateMessage` (latest assistant turn only) removes that turn's
  assistant bubbles and re-sends with `regenerate_turn = turnNumber`.
- **Rewind** — a candidate bubble with turn ≥ 2 offers rewind. The confirm dialog posts
  `POST /interview/{sid}/rewind` with `{ turn_count }`; the returned session payload replaces
  local state, so requirements, whiteboard and design doc snapshots restore to before that
  answer.

### Memory compaction, guest banner and usage

- The consolidated telemetry strip in the `ChatComposer` footer reads `route.turn_metrics`
  (`context_tokens`, `context_estimated`, `session_tokens_used`, `max_session_tokens`,
  `context_messages`, `compaction_count`), showing `Session <used>/<max> · <ctx> ctx` with
  the budget bar, and surfacing message count and `compacted ×N` in its tooltip when the
  engine has summarised older dialogue.
- A `demo_stage` banner marks fixture-seeded sessions (started via the API's `demo_stage`
  parameter; the lobby has no demo buttons) as "DEMO — not a real candidate run";
  `activeScenario` renders the Skeptic chaos-drill banner.
- Usage meter: `fetchUsage` polls `GET /interview/usage` on entering the arena, after each
  completed turn, and when credentials change. When `free_tier` and not exempt, the composer
  shows `UsageMeter { remaining, limit, resetAt }`; `turns_remaining <= 0` swaps it for
  `QuotaExhaustedCard` (BYOK / upgrade prompts).
- Guest-to-account adoption: after a successful sign-in `handleAuthenticated` calls
  `claimGuestSessions(access_token, guest_token)` → `POST /auth/claim-guest`; a throw keeps the
  modal open, and the guest token is cleared only after the claim succeeds.

---

## 3. Workspace drawer, canvas and diagrams

### `WorkspaceDrawer.tsx` — four tabs

`WorkspaceTab = "doc" | "whiteboard" | "notes" | "rubric"`, rendered as **Design Doc**,
**Architecture**, **Discovered** and **Rubric**. The drawer is a resizable right pane
(340–640 px, persisted in component state), a fixed full-screen panel below `lg`, supports
swipe between tabs on touch, and can expand into a modal canvas (`Escape` closes it unless an
input is focused).

| Tab | Content |
|---|---|
| `doc` — Design Doc | `<DesignDocPanel>` — engine-sourced functional, non-functional, capacity, API, data-model and trade-off sections from `state.designDoc`. |
| `whiteboard` — Architecture | **Draw** / **Text** toggle. Draw renders `ArchitectureCanvas`; Text is a plain `whiteboard` textarea. Also lists panel-tracked components from `state.whiteboardGraph` (falling back to `componentsMentioned`). |
| `notes` — Discovered | Verified scale, functional and non-functional requirements plus deep-dive `coverage` chips; empty state until real state arrives ("zero spoilers"). |
| `rubric` — Rubric | `<RubricProgressPanel stage coverage topics>` — outstanding deep-dive topics. |

### Canvas ↔ text whiteboard sync (`lib/whiteboard-diagram.ts`)

The canvas is a **hand-written HTML5/SVG/pointer canvas** — not React Flow and no graph library.
`DiagramState = { nodes: DiagramNode[], edges: DiagramEdge[] }` where a node is
`{ id, label, category, x, y, note? }` and a category is one of `client`, `network`, `compute`,
`cache`, `queue`, `database`, `storage`, `external`.

The whiteboard text is the single source of truth that the engine receives. Sync runs in both
directions:

- **Draw → Text**: `WorkspaceDrawer.handleDiagramChange` serializes edits with
  `serializeDiagramToWhiteboard`. Output is deterministic ASCII the backend `GraphBuilderWorker`
  understands: `Source -> Target` lines first, then `Components: A, B` for unconnected nodes,
  then a `Notes:` block (`- Edge (A to B): label`, `- Node: note`). Dragging fires per
  pointer-move, so the sync is coalesced to one write per ~120 ms and flushed on pointer-up,
  unmount or an external reset; that keeps the transcript from re-rendering every frame.
- **Text → Draw**: `parseWhiteboardToDiagram(text, existingNodes)` accepts
  `->`, `=>` and `→`, a `Components:` line, a `Notes:` block, and optional `Prefix: A -> B`
  labels. It preserves existing node `(x, y)`; only when new nodes appear does it run
  `autoLayoutDiagram` (BFS layered left-to-right layout). A `useEffect` re-parses whenever the
  external `whiteboard` string differs from the last serialized value.

Supporting helpers: `inferCategory(label)` (regex guess), `slugifyNodeId`, `computeEdgeCurve`
(cubic Bézier + midpoint label anchor, shared with export), `isNodeHitByScenario` (highlights
components targeted by the active chaos drill), and `PALETTE_PRESETS` (12 presets such as
Client, CDN, Load Balancer, API Gateway, Redis Cache, Kafka Queue, PostgreSQL, DynamoDB,
Object Store).

`ArchitectureCanvas.tsx` consumes this model: select/connect tools, dragging, undo history
(30 steps), pan and zoom, delete, auto-layout, and SVG/PNG export via `lib/diagram-export.ts`.
The expanded overlay renders a single canvas (the drawer copy is unmounted) and the component is
memoized so chat updates do not re-render the diagram. **Attach** rasterizes the diagram with
`renderDiagramPngDataUrl` and hands it to the composer as a normal image attachment.

### Diagnostics preference (`lib/diagnostics.ts`)

Execution traces reveal prompts, routing and guard metadata, so the Traces surface is opt-in:
`Settings → Diagnostics → Execution Traces` stores `designdojo_diagnostics_v1` in
`localStorage` (default off). `canViewTraces = canViewHistory && diagnosticsEnabled`; turning it
off hides the Traces buttons and clears the trace list immediately. Guests never see traces or
conversations regardless of this preference (server returns `403`).

`DiagramPreview.tsx` is separate: it renders fenced ` ```mermaid ` blocks as SVG through the
`mermaid` package, initialised once with `securityLevel: "strict"`, `theme: "dark"` and
`startOnLoad: false`. Invalid diagrams fall back to the raw source. `MessageText.tsx` routes any
`language-mermaid` code fence to it; every other fence renders as a copyable highlighted code
block, and all prose is sanitized by `rehype-sanitize` before KaTeX/highlight run.

---

## 4. Network, auth and credential transport

### SSE client (`lib/sse.ts`)

`readSseFrames(stream)` is a minimal WHATWG parser over a `fetch()` `ReadableStream` — native
`EventSource` cannot send a POST body or auth headers. It decodes UTF-8 incrementally,
normalises CRLF/CR, keeps a trailing `\r` across chunks, splits on blank lines, and yields
`{ event, data }` (multi-line `data:` joined with `\n`). `SSE_EVENTS` mirrors the server:
`agent_status`, `token`, `done`, `error`.

`dojo-app.tsx` consumes them: `agent_status` drives the waiting card and current speaker;
`token` deltas paint progressively; `done` carries `{ response, speaker, state }`;
`error` throws with the server message.

### BYOK headers (`lib/byok-storage.ts`)

Cloud mode persists nothing server-side. The Settings modal writes the whole credential set to
`sessionStorage` under `designdojo_byok_session_v1` (OpenRouter PKCE verifier under
`designdojo_openrouter_pkce_verifier`), scoped to the browser tab. `buildRequestAuthHeaders`
returns `{}` in local mode; in cloud mode it emits ephemeral per-request headers only when
`credentialMode === "byok"` and a key is present:

- `X-LLM-Provider`, `X-LLM-API-Key`, `X-LLM-Model`, `X-LLM-Base-URL`
- per-aspect overrides `X-Analyzer-*`, `X-Interviewer-*`, `X-Vision-*` for roles in
  `TASK_MODEL_ROLES = ["analyzer", "interviewer", "vision"]`
- `X-LLM-Disable-Thinking`
- OpenJev: `X-Jev-Enabled`, and when enabled with URL and key, `X-Jev-Mode`
  (`active` | `shadow`), `X-Jev-Strategy` (`selective` | `always`), `X-Jev-Base-URL`,
  `X-Jev-API-Key`.

OpenRouter "Connect" is a browser-only PKCE flow (`startOpenRouterPkce` /
`exchangeOpenRouterPkceCode`): it exchanges `?code=` directly with OpenRouter and never sends
the code through the DesignDojo backend.

### Auth sessions (`lib/auth-session.ts`, `lib/session-auth.ts`, `lib/session-storage.ts`)

- **Account** — `AuthSession { access_token, refresh_token, token_type, expires_in, user }`
  stored in `localStorage` under `designdojo_auth_v1`. `isAccessTokenFresh` decodes the JWT `exp`
  with a 30 s skew. `getValidAccessToken` refreshes via `POST /auth/refresh`; concurrent callers
  share a single in-flight refresh so a rotating refresh token is never replayed. A rejected
  refresh clears the stored account. Every change dispatches the `designdojo:auth-changed`
  event the app listens to.
- **Guest** — `designdojo_guest_token_v1` in `localStorage`, issued by `POST /interview/start`.
  `buildSessionAuthHeaders` prefers the account's `Authorization: Bearer {access}` and otherwise
  sends the guest token; local installs send neither and stay anonymous.
- **Login/signup** — `authenticate` posts `/auth/signup` or `/auth/login`, then loads the
  profile from `/auth/me`.

---

## 5. Attachments, scorecard and sharing

### Composer quick replies

`lib/suggestions.ts` reads `state.route.suggested_replies` — 2–4 candidate moves the engine
computes deterministically from the stage and the banked requirements (`graph/suggestions.py`).
`ChatComposer` renders them as chips above the textarea only while the input is empty, the panel
is idle, and no provisional confirmation is pending; clicking one sends it as the next turn.

### Attachment upload

`ChatComposer` produces `ImageAttachment { name, media_type, data_url, size_bytes }` from a
picked or pasted PNG/JPEG/WebP. Before the turn is sent, `sendTurn` uploads the bytes with
`POST /interview/{sid}/attachments` (`Content-Type = media_type`, `X-Attachment-Name` =
URL-encoded name) and replaces the inline data with the returned `AttachmentRef`
(`{ name, media_type, attachment_id, object_key, size_bytes }`). The turn then carries
`attachments: [ref]`, so Retry replays it without re-sending bytes. If the turn never consumes
the upload, the attachment is kept in the composer.

### `ChatAttachmentPreview.tsx`

Stored attachments are shown as a 12×12 thumbnail fetched with the session's auth headers from
`GET /interview/{sid}/attachments/{attachment_id}`, converted to an object URL (revoked on
unmount/abort). Anything not fetchable degrades to a filename/size chip. Clicking emits a
`PreviewableImage` for the lightbox.

### `AttachmentLightbox.tsx`

Full-resolution viewer used for both pasted and stored diagrams:

- **Fit ↔ 100 %**: image starts fitted (`max-h-[82vh]`, `object-contain`); toggling switches to
  native resolution inside a scroll container; clicking the image toggles back.
- **Download**: an `<a download={name}>` pointing at the object URL.
- **Close**: `Escape`, the ✕ button, or a backdrop click (clicks inside stop propagation).
- `formatFileSize` renders B/KB/MB labels shared by the chip and lightbox.

### `ScorecardModal.tsx` and Markdown export

Shown when `state.finalScorecard` exists. It renders the belt badge (`BELTS`), the
`Validated` / `Provisional` status pill, per-dimension scores and weights, expandable
dimensions, strengths/weaknesses and a receipts section of verbatim evidence quotes, plus
print. Share controls create (`POST /interview/{sid}/share`) and revoke
(`DELETE /interview/{sid}/share`) a read-only link and copy it to the clipboard.

The Markdown report (`lib/scorecard-markdown.ts`) is built from the structured scorecard
payload — never by scraping the transcript. `buildScorecardMarkdown` emits a title, Kata,
Belt, Score and Status header, a `| Dimension | Score | Weight | Feedback |` rubric table,
Strengths, Next Steps and `### {dimension} · Turn {n}` block-quoted evidence. Filename is
`{slug}-scorecard.md`; `downloadScorecardMarkdown` triggers the download. It is used by the
public share page's **Markdown** button.

### Public share page (`src/app/share/page.tsx`)

A static-export route with its own `share/layout.tsx` metadata. It reads `?token=` from
`useSearchParams` (wrapped in `Suspense`), fetches the anonymous
`GET /interview/shared/{token}`, and renders `SharedScorecardView`:

- **Loading** state, **Scorecard unavailable** state for a missing token, `404`
  ("invalid or has expired") or other failures, with a link back to `/`.
- `SharedScorecardView` shows the kata title, belt and score bar, dimension cards, strengths,
  next steps and verbatim evidence, and offers **Markdown** download. It performs no
  authenticated action; the share token is a read-only capability.
