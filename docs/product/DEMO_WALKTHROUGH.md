# Five-Minute Demo Walkthrough

A live, click-by-click script for showing DesignDojo in a browser. Every label below is the exact
string rendered by the component named in brackets, so the demo can be driven from this page.

- Full feature reference: [User Guide](./USER_GUIDE.md)
- What the product is: [Product Overview](./OVERVIEW.md)

**Before you start**

- Hosted cloud build (`DEPLOYMENT_MODE=cloud`): the demo shows guests, **Save progress** and
  share links.
- Local packaged build: there are no accounts. The header shows **Sign in** (not **Save
  progress**) and share links are the only account-like surface — skip step 3 and say so.
- Use a desktop window ≥ 1024 px wide so the workspace drawer opens automatically.
- Have a PNG/JPEG/WebP diagram (under 4 MiB) ready in a folder for step 4.

---

## Step 1 — The Lobby (0:00–0:40) [`DojoLobby.tsx`]

1. Open the app. The hero reads **"The AI System Design Panel that Fights Back."** and the
   catalogue below lists the katas.
2. Point at the belt filter row (**All**, White, Yellow, Green, Blue, Black). Each card shows its
   belt span, e.g. **White → Green** for *Design a URL Shortener (TinyURL / Bitly)*. Click a belt
   such as **Green** and show the counter shrink — only katas whose `[floor, ceiling]` contains
   green remain.
3. Clear the filter, select **Design a URL Shortener**, and open the **Target** picker. It reads
   **Target: Auto**; pick **green** to fix the session belt. (Leave it on **Auto** to let the
   sampler choose.)
4. Mention the **Demo** strip (*Seeded sessions, not a real candidate run.* — **Mid-clarification**,
   **Requirements complete**, **Deep dive**, **Wrap-ready**). You will not use it: this is a real
   guest run.
5. Click **Enter Dojo**. On the cloud build the button changes to **Starting Session...** and a
   guest session is created; the server returns a signed `guest_token` that owns it.

## Step 2 — `CLARIFYING`: requirements as a conversation (0:40–1:25)

1. The Requirements Analyst opens with the brief from the kata's `prompt` field and invites
   questions. The stage chip in the workspace **Rubric** tab shows **Clarify — Uncover scope &
   scale** as current.
2. Ask two questions of the Analyst, e.g. *"What's the expected write volume, and is this
   read-heavy or write-heavy?"* and *"Do short links ever expire?"* The answers are served
   **verbatim** from the kata's `clarification_bank` and frozen for this session, so the scale
   numbers match the sampled difficulty tuple (here: about 100M new URLs a month, 10:1 reads,
   10+ year retention).
3. Open the **Discovered** tab: **Scale & Traffic**, **Functional Scope** and **Non-Functional**
   fill in as facts are banked — zero spoilers, nothing invented.
4. Point at the small runway bar above the composer: *"N of M turns left"* with *resets in …*
   [`UsageMeter.tsx`]. On cloud it reflects `GET /interview/usage` for `guest:<ip>`
   (`FREE_TIER_TURNS_PER_HOUR`, default 20). Say that hitting 0 swaps the composer for the
   quota card offering **Use your own key**.

## Step 3 — **Save progress** and guest adoption (1:25–2:05) [`AuthModal.tsx`, `AccountMenu.tsx`]

1. In the header the account control reads **Save progress** (with the bookmark icon) because a
   guest session is active.
2. Click it. The modal opens in **Create account** mode titled **"Save your progress"** — *"Create
   a free account to keep this interview and resume it on any device."*
3. Fill **Display name** (optional), **Email**, **Password** (at least 8 characters) and click
   **Create account**.
4. Behind the scenes the browser calls `POST /auth/claim-guest` with the guest token *before*
   storing the account, so the interview is never orphaned. A toast confirms **"Progress saved to
   your account."** (`"Signed in."` when there was nothing to claim). The header now shows the
   initials avatar and display name, and the conversations list refreshes.
5. Optional: open the avatar menu to show **Signed in**, then the **Sign out** item — do not click
   it mid-demo.

## Step 4 — Workspace: whiteboard and full-resolution diagram (2:05–3:05)
[`WorkspaceDrawer.tsx`, `ArchitectureCanvas.tsx`, `ChatAttachmentPreview.tsx`, `AttachmentLightbox.tsx`]

1. The workspace drawer opened automatically on desktop. It has four tabs — **Design Doc**,
   **Architecture**, **Discovered**, **Rubric** — and can be dragged on its left edge
   (340–640 px). Open **Architecture**.
2. Switch the Draw/Text toggle to **Text**. The placeholder shows arrow syntax:
   `Client -> Load Balancer -> API Service`, `API Service -> Redis`, `API Service -> PostgreSQL`
   (*Two-way synced with Draw canvas*).
   Type those three lines. Switch back to **Draw**: boxes and arrows appear, and the header reads
   **`N nodes · M arrows`**.
3. In **Draw**, click a palette preset (**Client**, **CDN**, **Load Balancer**, **API Gateway**,
   **API Service**, **Worker Pool**, **Redis Cache**, **Kafka Queue**, **PostgreSQL**,
   **DynamoDB**, **Object Store**, **External API**), drag a box, use the arrow tool to connect two
   boxes, and press **Ctrl+Z** to undo. Note the **Panel-Tracked Components** strip underneath.
4. Switch to the chat composer. Attach the diagram with the image button, by pasting, or by
   dropping it on the composer (*Drop an image to attach it*). **ChatAttachmentPreview** shows the
   pre-send chip with filename and size. Send the turn: the browser uploads the raw bytes to
   `POST /interview/{session_id}/attachments` with the `X-Attachment-Name` header.
5. In the transcript, click the thumbnail. The lightbox opens fitted to the screen (header shows
   `image/png · 1.2 MB · fitted`). Click **100%** to see crisp arrows and labels with scroll, click
   **Fit** to return, and close with **Escape** (or the ✕ / backdrop). **Download** returns the
   original.

## Step 5 — Advance, stress-test, and live rubric (3:05–4:05)
[`ChatComposer.tsx`, `RubricProgressPanel.tsx`, `DesignDocPanel.tsx`, `TraceDrawer.tsx`]

1. Open the composer's **⋯** menu (**Stage controls**) and click **Advance stage**. The Moderator
   applies the deterministic C6 gate; if criteria are met the stage moves to **High-Level**, if
   not it names what is missing.
2. Type an architecture answer, then address the specialists directly: `@data` (alias for the Data
   Architect) asks about the data model, and `@skeptic` starts a Scalability Skeptic failure drill.
   Type `@` first to show the mention menu (`@analyst`, `@architect`, `@skeptic`, `@hiring_manager`).
3. Under `@skeptic`, the already-uploaded diagram highlights the affected nodes in the canvas —
   switch back to **Architecture** to show the pulsing drill state.
4. Open the **Rubric** tab: **Interview Stages** lists **Clarify**, **High-Level**, **Deep Dive**,
   **Wrap-Up** with the current step highlighted, and **Coverage Checklist** shows `k/N covered`
   with each topic marked **Addressed** (with *Turn 5: "…"* evidence quote) or **Outstanding**.
5. Open the **Design Doc** tab: **Functional**, **Non-functional**, **Capacity**, **Core APIs**,
   **Data model** and **Settled trade-offs** fill in as the engine banks them; an empty section
   says *"Not established yet — the panel stays empty rather than guessing."*
6. Optional, 15 seconds: click **Traces** in the header. The **Execution Traces** drawer lists
   turns; pick one to show the span waterfall (`turn`, `turn_analyzer`, `moderator.route`,
   `<speaker>.render`, `turn.overhead`). Close it.

## Step 6 — `WRAP_UP`: evidence-backed belt, export, share (4:05–5:00)
[`ScorecardModal.tsx`, `SharedScorecardView.tsx`, `app/share/page.tsx`]

1. Use the **⋯** menu → **Request wrap-up** (or the `/wrap-up` slash command). If the panel agrees,
   a **Confirm Provisional Wrap-Up** pill appears; confirm it only if you want to show the
   **Provisional** path. Otherwise finish the drills and let the gate open **Wrap-Up**.
2. When the scorecard lands, the transcript shows the **Belt Evaluation Ready** card
   (`score/100`) and the composer becomes the read-only footer *"Session completed (… Belt ·
   n/100) — read-only review."* with **View Scorecard**.
3. In the modal: the status pill reads **Validated**; the hero shows **Final Evaluation**, e.g.
   **Green Belt 緑帯** and **82/100**. Expand a dimension to show `n/5` and its feedback, then
   open **Strengths** / **Next Steps** and **Verbatim Transcript Receipts (n)** — each row is a
   quoted turn with its rubric.
4. Click **Share scorecard**. The block under *Public read-only link* fills with a
   `…/share/?token=…` URL. Click **Copy**, then open it in a private window.
5. In the private window `/share/?token=…` renders the header **"DesignDojo · Verified
   Scorecard"**, the **Kata** title, **Final Evaluation**, the dimensions, **Strengths**, **Next
   Steps**, **Verbatim Transcript Receipts** and the footer *"Evidence-backed · read-only
   snapshot"* — with no transcript, traces or account details. Click **Markdown** to download
   `<kata-slug>-scorecard.md`.
6. Back in the real tab: **Print** for a PDF, **Revoke** to kill the link (the private window then
   shows **"Scorecard unavailable"**), and **Choose Another Challenge** to return to the lobby.

---

## The 30-second version

**Enter Dojo** → ask two Analyst questions → **Save progress** → type arrows in **Architecture** →
attach a PNG and open it at **100%** → **Advance stage** and `@skeptic` → show the **Rubric** tab →
**Request wrap-up** → **Share scorecard** → open the link in a private window.
