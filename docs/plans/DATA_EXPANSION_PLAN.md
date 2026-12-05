# DesignDojo — Data Bank & Daily Retention Expansion Plan

**Status:** Active Roadmap (`2026-12-01`)  
**Principle:** Retention in daily system-design practice comes from **`skin × tuple` rotation + weekly release cadence**, not writing 100 bespoke architectures from scratch — **provided** every tuple is architecturally meaningful and every skin passes deterministic CI and `OutputGuard` baselines.

---

## 1. Current Baseline Audit (Ground Truth)

Before scaling volume, an audit of `data/problems/*.json` and `backend/src/designdojo/` established three baseline facts that adjust our sequencing:

1. **Actual session count today is `20`, not `~1,000`:**
   - Each kata holds a static hand-authored `structural_metadata.parameter_tuples` list, covering every belt in its `belt_range` and sometimes holding two tuples at the same belt: `url-shortener` (`4`), `notification-service` (`5`), `news-feed` (`6`), `vietnam-toll-network` (`5`).
   - `SessionSampler.sample_session()` (`backend/src/designdojo/loaders/session_sampler.py`) accepts `seed` and `recent_tuples`, so the pool rotates per owner instead of always selecting `pool_c[0]`; a tuple is only repeated once the belt's fresh pool is exhausted (#44). Named variants are still post-submission (#43).
2. **Beginner (`white` belt) rotation has 2 templates:**
   - `url-shortener`: `white → green`
   - `notification-service`: `white → blue` *(single-channel transactional emailer floor)*
   - `news-feed`: `yellow → black`
   - `vietnam-toll-network`: `yellow → black`
3. **Hardcoded `problem_id` & domain leaks must be decoupled first (Phase 0):**
   - Detectors in `extractor.py`, `workflow.py`, `analyst.py`, `fact_checker.py`, and `bank_math.py` previously branched on literal `state.problem == "..."` strings or URL-shortener text (`"100m"`, `"Bitly"`). Decoupling them onto `structural_metadata.template_id` is required so Path A sibling skins truly inherit collision detectors, scale math, and completeness checks cleanly.

---

## 2. Phased Expansion Roadmap

### Phase 0 — Template Abstraction & Hardcode Cleanup (`✅ IN PROGRESS / IMMEDIATE`)
Decouple runtime logic from literal `problem_id` values so new Path A skins require **zero Python edits**:
- Add `structural_metadata.template_id` to every problem JSON (`kv_redirect`, `async_notification`, `fanout_timeline`, `edge_sync_sla`) and enforce it in `scripts/validate_bank_entry.py`.
- Propagate `template_id` into `state.session_params` in `session_sampler.py`.
- Refactor `extractor.py`, `workflow.py`, `analyst.py`, `fact_checker.py`, and `bank_math.py` to resolve rules via `template_id`, `scale_input`, `derived_scale_metrics`, and optional per-skin `completeness_cues`.
- Add regression tests verifying an unseen Path A skin (e.g., `smart-airport-parking` using `edge_sync_sla`, `pastebin-vault` using `kv_redirect`) inherits detectors and scale math with zero Python branches.

### Phase 1 — Constrained Axis Enumerator (`20` → `~80–120` High-Signal Tuples on 4 Templates)
Instead of naive Cartesian `3^5 = 243` expansion (which creates contradictory combos and cosmetic duplicates like `3yr` vs `5yr` retention), define **architecturally distinct axes** where each axis flips a real system-design decision (single-DB vs. sharded, sync vs. async, strong vs. eventual, push vs. hybrid pull, local edge vs. cloud):
- Target **`15–30` validated, architecturally distinct tuples per template** (`~80–120` high-signal sessions across the existing 4 templates).
- Build `scripts/enumerate_variants.py` with:
  1. Declarative `parameter_axes` + explicit incompatibility rules (`forbid` predicates).
  2. Automatic `derive_scale_metrics()` + `compute_difficulty_score()` belt partitioning across `[floor, ceiling]`.
  3. Automatic `scripts/validate_bank_entry.py` verification (`C5` renderability, zero fact conflicts, enumerated `consistency_collisions`).
- ✅ Done (#92): `notification-service` now floors at `white` with `notif_single_channel_white` (*Simple Transactional Emailer*), giving beginners a second white-belt template.

### Phase 2 — Presentation & Daily Retention UX (Same 4 Templates, Zero "Rerun" Feel)
Surface the tuple space directly as product UX:
- **Named Variants:** Derive a distinct title + constraint subtitle per tuple (e.g., *"Flash-Crowd Shortener — 10B/mo, 24h TTL, hot-key analytics"*, *"Tet-Surge Compliance Toll — 10× peak, ambiguous vendor timeouts"*).
- **Deterministic Daily Challenge (`seed = YYYY-MM-DD`):** Everyone practices the same daily `(skin, tuple)` kata, with belt-scoped tracks and streak continuity.
- **Per-User No-Repeat Rotation:** Upgrade `SessionSampler.sample_session()` to accept `seed` and `recent_tuples` so candidates never repeat a tuple within the template's window.
- **"What Broke Canonical?" Post-Session Debrief:** Render `breaking_reasons` in the final Hiring Manager / Coach view showing exactly which session parameters broke the textbook architecture and how the candidate adapted.

### Phase 3 — Path A Multi-Skin Launch Set (`4` → `12–15` Skins, `~240–450` High-Signal Sessions)
Author 2–3 sibling domain skins per validated canonical template (hours per skin instead of days, inheriting probes, detectors, and `OutputGuard` invariants):

| `template_id` | Canonical Architecture | Launch Skins (`12–15` Target) | Priority Notes |
|---|---|---|---|
| **`kv_redirect`** | LB → Stateless API → Key Service → SQL/KV + Redis | URL Shortener, **Pastebin / Snippet Vault**, **QR & Marketing Link Tracker**, Feature-Flag Lookup | Ship 1st to expand `white` belt coverage |
| **`async_notification`** | API → Queue (Kafka/SQS) → Fan-out Workers → Channel Providers | Notification Hub, **Transactional Email / OTP Dispatcher**, **Emergency Alert Broadcast** | Add `white`-belt single-channel floor |
| **`fanout_timeline`** | Post Service → Fan-out Workers → Redis Timeline + Timeline DB | Twitter/X News Feed, **Instagram Visual Feed**, **LinkedIn Activity Stream** | High-fanout celebrity & LRU bounds |
| **`edge_sync_sla`** | Edge Sensor/Controller → Sync External Fee API → Billing + Ledger | Vietnam Toll Bridge, **Smart Airport Parking**, **Metro Fare Card**, **EV Charging Settlement** | Non-blocking edge gates + idempotent ledger |

- **Release cadence:** Ship **1 validated skin per week** publicly rather than batch-dumping all 15 — weekly cadence drives habit retention and matches eval QA throughput.

### Phase 4 — Path B Depth (Year 1: `20–25` Skins)
Only add brand-new canonical architectures (e.g., live-comments / chat pub-sub, payment double-entry ledger, real-time collaborative editor for Black-belt depth) after Path A weekly rotation is live and retention data shows demand for new architectural genres.

---

## 3. Target Milestone Table

| Milestone | Skins | High-Signal Sessions (≈) | User-Facing Story |
|---|---:|---:|---|
| **Today** | `4` | `14` *(hand-authored)* | Verified engine + 9-model benchmark |
| **Phase 0 + 1 + 2** | `4` | `~80–120` | `template_id` clean + Daily Challenge + Named Variants + No-repeat rotation |
| **Beta (Phase 3a)** | `8` | `~160–240` | Weekly 1-skin release cadence starts; White-belt variety unlocked |
| **Launch (Phase 3b)** | `12–15` | `~240–450` | Full rotation across 4 canonical families (6–12+ months daily no-repeat) |
| **Year 1 (Phase 4)** | `20–25` | `500+` | Path B new canonical architectures (Black-tier depth) |

---

## 4. Non-Negotiable Quality Guardrails per New Skin

No skin is promoted to the catalog until all **4 gates** pass:
1. **Bank & Data CI:** `uv run python scripts/validate_bank_entry.py` and `uv run python scripts/validate_data.py` pass with zero errors (`template_id` valid, dual-copy sync clean, `C5` renderability, full `[floor, ceiling]` belt reachability).
2. **Targeted Smoke Evals:** `5–8` smoke cases per skin verifying bank facts, consistency collisions, and C2 single-question/word-budget discipline.
3. **Guard Rescue Convergence:** Live `Guard Rescue Rate` converges to the tier baseline (`≤ 10%` on `qwen3.5:4B` / `gemma-4-e4b`, `≤ 5%` on `26B` / `e4b + Jev`) with `100%` Safety Floor (`MQ-001..006`).
4. **Domain-Generic Fallback Packs:** Keep `OutputGuard` fallback prose domain-generic until per-skin fallback packs are explicitly authored, because 1B–1.7B models depend on fallback on `25–58%` of turns.
