# Kata parameter axes: what the 14 tuples already cover

Research for wayfinder ticket [#91](https://github.com/Andexenn/DesignDojo/issues/91), child of the
map [#90](https://github.com/Andexenn/DesignDojo/issues/90). The follow-on decision ticket is
[#92](https://github.com/Andexenn/DesignDojo/issues/92) ("Choose the six tuples that reach 20").

**Scope of this document:** a factual map of the 14 `(brief, parameter_tuple)` katas that exist today
against the parameter axes they flip, a duplicate analysis, a per-brief belt-coverage table, and six
candidate tuples to reach 20, ranked by cheapness. It does not choose the final six.

**Verification status:** every number in this report was produced by running the repo's own
pure-stdlib difficulty function (`compute_difficulty_score`) and scale math (`derive_scale_metrics`)
from `backend/src/designdojo/loaders/bank_math.py` against the four problem JSONs at commit
`a70817a`. `scripts/validate_bank_entry.py` passes on that commit, which is the evidence that the
`calibrated_belt` values match the code-computed belts.

---

## 0. Sources checked

| What | Where |
|---|---|
| 14 tuple definitions | `backend/src/designdojo/data/problems/{news-feed,notification-service,vietnam-toll-network,url-shortener}.json` |
| Byte-identical copy the runtime loads | `data/problems/*.json` (verified identical by `Get-FileHash`; the validator enforces dual-copy sync) |
| Difficulty function and belt clamp | `backend/src/designdojo/loaders/bank_math.py` – `compute_difficulty_score`, `clamp_belt_to_range`, `derive_scale_metrics` |
| Belt bands, weights | `backend/src/designdojo/constants/interview.py` – `BELT_SCORE_THRESHOLDS`, `DEFAULT_DIFFICULTY_WEIGHTS`, `BELT_ORDER` |
| Tuple selection (what the sampler can actually pick) | `backend/src/designdojo/loaders/session_sampler.py` – `sample_session`, `verify_preset_calibration` |
| Bank validator (schema rules a new tuple must satisfy) | `scripts/validate_bank_entry.py`, called from `scripts/validate_data.py` |
| Crash-collision detectors | `backend/src/designdojo/graph/workers/extractor.py` – `check_consistency_collision` |
| Completeness-category cues | `backend/src/designdojo/graph/workers/extractor.py` – `check_completeness_gap` (`category_cues`) |
| Prior audit that first counted 14 | `docs/plans/DATA_EXPANSION_PLAN.md` §1 |

### 0.1 How a tuple becomes a belt (verified from code)

`compute_difficulty_score(params, floor_belt, ceiling_belt)` sums seven weighted terms
(`w1..w7` in `DEFAULT_DIFFICULTY_WEIGHTS`):

| Term | Weight | Source field |
|---|---|---|
| consistency_collisions | 1.0 | `num_consistency_collisions` |
| completeness_categories | 0.5 | `num_completeness_categories` |
| assumed_basis_ticks | 1.0 | `num_assumed_basis_ticks_expected` |
| architectural_thresholds | 1.5 | `architectural_thresholds_crossed` |
| stakeholders | 1.0 | `num_stakeholders` |
| dual_consistency | 2.0 | `realtime_and_eventual_both_required` |
| canonical_subversion | 3.0 | `canonical_architecture_survives == false` |

Bands (`BELT_SCORE_THRESHOLDS`): black ≥ 18, blue ≥ 13.5, green ≥ 9, yellow ≥ 5, white otherwise.

Then `clamp_belt_to_range(belt, floor, ceiling)` in `bank_math.py` **hard-clamps the result into the
brief's `belt_range`**. This is the single most important structural fact for ticket #92:

- A tuple authored into `notification-service` (floor `yellow`, ceiling `blue`) can never be
  `white`, however low its score. A score of 2.0 clamps up to **`yellow`**.
- A tuple authored into `url-shortener` (floor `white`, ceiling `green`) can never be `blue` or
  `black`, however high its score. A score of 15.5 clamps down to **`green`**.

Verified by the `CEILING PROBE` experiment: a maxed-out tuple (`3 coll / 5 cat / 2 ticks / 3
thresholds / 3 stakeholders / dual / canonical broken` = score 20.0) computes `black` on a
`[yellow..black]` brief but `blue` on `notification-service` and `green` on `url-shortener`.

Consequence: "add a white-belt `notification-service` tuple" as the ticket phrases it is **not a
tuple-only change**. It requires either editing `notification-service`'s `belt_range.floor` from
`yellow` to `white` (a brief edit, and a semantic claim that a simpler notification problem exists),
or accepting that the cheapest white-floor coverage comes from `url-shortener` (which already has
one) and is duplicated there, not added to `notification-service`.

For completeness-category evidence, `check_completeness_gap` in `extractor.py` maps category keys to
substring cues. New tuples that raise `num_completeness_categories` inherit a cue set **only for
categories already declared** on their brief. A new category requires a new entry in that dict
(a Python edit), which is the "no new Python" cheapness axis used in §4.

---

## 1. The 14 tuples, flattened, with their axes

The table lists the axes that are actually stored on each tuple. "Coll" = `consistency_collisions`;
"Cat" = `num_completeness_categories`; "Ticks" = `num_assumed_basis_ticks_expected`; "Thr" =
`architectural_thresholds_crossed`; "Stake" = `num_stakeholders`; "Dual" =
`realtime_and_eventual_both_required`; "Survives" = `canonical_architecture_survives`.

Columns `Scale` show the derived numbers from `derive_scale_metrics` (writes/s avg), which is the
"only changes a number" axis. Columns `Coll` and `Surv` are the "changes a decision" axes.

| `tuple_id` | Brief | `calibrated_belt` | Writes/s avg | Files' consistency collisions | Cat | Ticks | Thr | Stake | Dual | Survives | Score | Override keys |
|---|---|---|---:|---|---:|---:|---:|---:|---|---|---:|---|
| `url_small_white` | url-shortener | white | 0.04 | – (0) | 2 | 0 | 0 | 1 | – | yes | 2.0 | `scale`, `retention` |
| `url_mid_yellow` | url-shortener | yellow | 3.86 | C-1 custom alias vs hashing (1) | 3 | 1 | 1 | 1 | – | yes | 6.0 | `scale`, `retention` |
| `url_prod_green` | url-shortener | green | 38.58 | C-1 301 vs analytics; C-2 permanence vs naive key gen (2) | 4 | 2 | 2 | 1 | – | **no** | 13.0 | `scale`, `retention` |
| `notif_transactional_yellow` | notification-service | yellow | 2.31 | – (0) | 3 | 1 | 1 | 1 | – | yes | 5.0 | `scale`, `scope:channels` |
| `notif_multi_channel_green` | notification-service | green | 115.74 | C-1 pref filtering vs burst ingestion (1) | 4 | 1 | 2 | 2 | – | yes | 9.0 | `scale`, `scope:channels` |
| `notif_blast_blue` | notification-service | blue | 1,157.41 | C-1 blast vs OTP head-of-line; C-2 retry storm vs dedupe (2) | 5 | 2 | 2 | 3 | – | **no** | 15.5 | `scale`, `scope:channels` |
| `feed_hobby_yellow` | news-feed | yellow | 0.58 | – (0) | 3 | 1 | 1 | 1 | – | yes | 5.0 | `scale`, `consistency` |
| `feed_growing_green` | news-feed | green | 57.87 | C-1 SQL join on read vs <500ms (1) | 4 | 1 | 2 | 2 | – | yes | 9.0 | `scale`, `consistency` |
| `feed_hybrid_blue` | news-feed | blue | 1,157.41 | C-1 read-your-writes vs async; C-2 fan-out vs Redis RAM (2) | 4 | 2 | 3 | 2 | **yes** | yes | 14.5 | `scale`, `consistency` |
| `feed_celebrity_black` | news-feed | black | 5,787.04 | C-1 celebrity vs pure fan-out; C-2 author vs follower; C-3 cold-cache storm (3) | 5 | 2 | 3 | 2 | **yes** | **no** | 19.0 | `scale`, `consistency` |
| `toll_regional_yellow` | vietnam-toll-network | yellow | 5.79 | – (0) | 3 | 1 | 1 | 1 | – | yes | 5.0 | `scale`, `identification` |
| `toll_corridor_green` | vietnam-toll-network | green | 28.94 | C-1 sync fee API vs <100ms gate (1) | 4 | 1 | 2 | 2 | – | yes | 9.0 | `scale`, `identification` |
| `toll_national_blue` | vietnam-toll-network | blue | 115.74 | C-1 sync fee API; C-2 retry double-charge (2) | 4 | 2 | 3 | 2 | **yes** | yes | 14.5 | `scale`, `third_party_sla` |
| `toll_tet_black` | vietnam-toll-network | black | 115.74 | C-1 sync fee API; C-2 retry double-charge; C-3 RFID/ANPR dedupe (3) | 5 | 2 | 3 | 3 | **yes** | **no** | 20.0 | `scale`, `third_party_sla` |

### 1.1 Which axis actually changes a decision

The difficulty function weights `architectural_thresholds_crossed` at 1.5 (third-largest per-unit
weight, behind canonical subversion 3.0 and dual-consistency 2.0), but the field is a
**hand-authored integer** with no derivation. `derive_scale_metrics` computes QPS, reads, storage GB/day, retention TB and (for
url-shortener) key-space runway, but **nothing in `bank_math.py` or `validate_bank_entry.py`
derives `architectural_thresholds_crossed` from those numbers.** The tuple JSON stores it by hand.

So the axes split as follows:

**Axes that change a live architectural decision (each one is also a crash-collision probe in
`check_consistency_collision`, i.e. the engine will actually challenge the candidate on it):**

| Axis | Where it lives | Why it changes the answer |
|---|---|---|
| Consistency / read-your-writes-vs-eventual | `consistency_collisions[*].req_a/req_b` + `realtime_and_eventual_both_required` | Forces a second consistency path. `feed_celebrity_black` C-2 and `toll_tet_black` C-2 are the probes. |
| Fan-out shape | `check_consistency_collision` `fanout_timeline` branch (checks literal tokens `celebrity`, `10m`, `influencer`, …) | Pure fan-out-on-write vs hybrid push/pull. `feed_hybrid_blue` and `feed_celebrity_black` are the only tuples whose `consistency_collisions[0]` is about fan-out. |
| Failure mode | `check_consistency_collision` `edge_sync_sla` / `async_notification` branches + DLQ / retry wording | Synchronous third-party call vs async queue, retry double-charge, retry storm. `toll_*` and `notif_blast_blue`. |
| Collision detectors | `check_consistency_collision` `kv_redirect` `301`/analytics branch; `collision_and_key_generation` cue set | 301 vs 302 with analytics, custom alias vs hashing, KGS vs counter. Only `url_mid_yellow` (alias) and `url_prod_green` (301) exercise them. |
| Canonical-survives | `canonical_architecture_survives` + `breaking_reasons` | The only axis with a 3.0 weight, the largest single term. Exactly 4 tuples set it to `false`: `url_prod_green`, `notif_blast_blue`, `feed_celebrity_black`, `toll_tet_black`. |
| Stakeholder count | `num_stakeholders` (and `structural_metadata.stakeholders`) | Changes whether the answer must reconcile two parties (author vs follower, operator vs driver, promo vs transactional). |
| Completeness categories | `num_completeness_categories` | Changes how many distinct gaps `check_completeness_gap` can surface. |

**Axes that only change a number (no code path branches on them in a way a candidate would see).** 

- `scale_input.*` (vehicles/day, posts/day, writes/day, record_bytes, retention_years,
  peak_factor): feeds `derive_scale_metrics` and `derive_scale_facts`. It makes the candidate
  compute a bigger treadmill, but the *answer shape* is unchanged until some other axis (collision,
  canonical flag) flips. The two exceptions where a scale number is itself a decision are the
  `peak_factor` (Tet 10x vs 3–4x) and the `bridges` fan-out (1 bridge vs 50 bridges) — those change
  the per-bridge rate and therefore the edge-buffering decision. `peak_factor` is stored in
  `scale_input`, but it is also reflected in the tuple's commentary text; no code derives it.
  **Unverified:** whether any runtime agent prompt currently branches on `peak_factor` — I did not
  audit every prompt template.
- `num_assumed_basis_ticks_expected`: arithmetic only, but it reflects a real "how many unstated
  assumptions must the candidate bank" axis. It does not change the architecture; the tuple's
  commentary does. Treat as numeric.
- `record_bytes` and `retention_years`: pure arithmetic. `retention_total_tb` is derived and printed;
  nothing branches on it.

> **Bottom line:** there are only **three structural levers** in the current 14: (1) number of
> distinct consistency collisions (0 / 1 / 2 / 3), (2) canonical survives or not, (3) which
> `check_consistency_collision` template branch the brief exposes. The `scale_input` block is a
> number axis, and the tuple JSON is the only place the "architectural threshold" is claimed.

---

## 2. Near-duplicate pairs inside the 14

A pair is a near-duplicate if the same seven axes and the same collision shape reappear with only
different `scale_input` numbers. The engine cannot tell them apart: `sample_session` sorts by
`(canonical_survives, -score)` and returns `pool_c[0]`, so two tuples with the same belt and the same
`canonical_survives` will have the same selection behaviour and the same score.

| Pair | Why the same lesson | What differs |
|---|---|---|
| `feed_hobby_yellow` ≡ `toll_regional_yellow` | Both score exactly 5.0 with 0 collisions, 3 categories, 1 tick, 1 threshold, 1 stakeholder, no dual, canonical survives. Both are "canonical works at low scale". | Different brief (different domain, different expected components). **Cross-brief, not same-brief duplicate.** |
| `feed_growing_green` ≡ `notif_multi_channel_green` ≡ `toll_corridor_green` | All three score exactly 9.0 with 1 collision, 4 categories, 1 tick, 2 thresholds, 2 stakeholders, no dual, canonical survives. Each is "one forward-looking requirement on a single-pipeline canonical". | Different collision text; different brief. The `feed` C-1 is about SQL-join latency, `notif` C-1 is about synchronous DB lookups on ingestion, `toll` C-1 is about synchronous external API. Three different domain instances of the same lesson: *the naive synchronous path on a single pipeline breaks one SLA*. |
| `feed_hybrid_blue` ≡ `toll_national_blue` | Both score exactly 14.5 with 2 collisions, 4 categories, 2 ticks, 3 thresholds, 2 stakeholders, dual = yes, canonical survives. | Different collision text; different brief. Both are "two independent contradictions, eventually + real-time both required". |
| `feed_celebrity_black` vs `toll_tet_black` | Both are the "canonical breaks under celebrity/10x" black tuple: 3 collisions, 5 categories, 2 ticks, 3 thresholds, dual, canonical = false. The **only** difference is `num_stakeholders` (2 vs 3). `feed` scores 19.0, `toll` scores 20.0. **The exact same lesson, one stakeholder apart — read almost as a duplicate.** | Different brief and different domain. |
| `notif_blast_blue` vs `notif_ordered_black` (a prospective candidate) | Both have 3 collisions and canonical = false. `notif_blast_blue` scores 15.5 (blue) because it omits dual-consistency and only crosses 2 thresholds, while the ordered variant adds dual + a third threshold. | If you author a `notification-service` black tuple with three collisions and canonical = false **and nothing else new**, it lands at blue (the current ceiling) and reads exactly like `notif_blast_blue`. A black `notification-service` tuple must carry *both* the dual flag and a third threshold *and* a new collision card, or it is a duplicate. |

**Within-brief duplicates (the ones that actually matter for #92):**

- **news-feed:** `feed_hobby_yellow` (score 5.0) vs `feed_growing_green` (9.0) are the only two
  yellow/green candidates. They differ only in that `feed_growing_green` adds one collision and one
  stakeholder. A *fifth* news-feed tuple aimed at yellow would almost certainly duplicate
  `feed_hobby_yellow` unless it introduces a new collision shape (e.g. flash-crowd / celebrity as a
  yellow rather than a black factor). The 14 already contain one yellow duplicate candidate.
- **url-shortener:** `url_small_white` (score 2.0) is the only really simple tuple in the set and
  the only way a white-belt candidate can play — **it is a unique data point and must not be
  duplicated.**
- **notification-service:** the brief is missing `white` entirely, and it is structurally impossible
  to add `white` without editing the brief (see §0.1). The three tuples it has are one of each
  yellow/green/blue; a `notif_*_white` tuple that clamps to yellow **would duplicate
  `notif_transactional_yellow`** unless its collision count or canonical flag moves.
- **vietnam-toll-network:** the three lower tiers are already a clean 1-per-tier ladder. A fourth
  yellow/green tuple without a new collision shape duplicates.

**Verdict:** the only *true* near-duplicates are **cross-brief** (the 9.0 triple and the 14.5 pair).
They are acceptable if the domain differs, because the candidate's domain transfer is the lesson.
Intra-brief, the 14 are clean: **no two tuples in the same brief are duplicates.** That is the bar a
new tuple must clear: **a new tuple in a brief that already has a tuple of that belt is an
intra-brief duplicate unless it adds a distinct collision card or flips `canonical_architecture_survives`.**

---

## 3. Per-brief belt coverage (the gap table)

`belt_range` is the clamp; the tuple is what can actually be drawn. `sample_session` will only ever
draw the *calibrated* tuple for a belt if one exists (it filters `c[2].belt == effective_belt`,
then `-score`); if no exact match, it picks the nearest and **still plays at the clamped belt**, so a
missing belt means the sampler silently plays a different difficulty. That is why the gap matters.

| Brief | `belt_range` | White | Yellow | Green | Blue | Black | Full range reachable? |
|---|---|:---:|:---:|:---:|:---:|:---:|---|
| `url-shortener` | white → green | ✅ `url_small_white` | ✅ `url_mid_yellow` | ✅ `url_prod_green` | ⛔ (ceiling) | ⛔ (ceiling) | yes for its own range |
| `notification-service` | yellow → blue | ⛔ **no tuple** (and structurally unreachable) | ✅ `notif_transactional_yellow` | ✅ `notif_multi_channel_green` | ✅ `notif_blast_blue` | ⛔ (ceiling) | yes for its own range; **white is not in range** |
| `news-feed` | yellow → black | ⛔ (floor) | ✅ `feed_hobby_yellow` | ✅ `feed_growing_green` | ✅ `feed_hybrid_blue` | ✅ `feed_celebrity_black` | yes |
| `vietnam-toll-network` | yellow → black | ⛔ (floor) | ✅ `toll_regional_yellow` | ✅ `toll_corridor_green` | ✅ `toll_national_blue` | ✅ `toll_tet_black` | yes |

`validate_bank_entry.py` enforces reachability **only within each brief's own `belt_range`**
(the `missing_belts` check iterates `range(floor..ceiling)`), which is why the validator passes:
the white-belt hole in `notification-service` is not a validator failure, it is a product hole.
`scripts/validate_data.py` does not check cross-brief belt coverage either — the union over briefs
is `{white (url only), yellow, green, blue (notif + news + toll), black (news + toll)}`.

**Belt-capacity counts across all 14 (what a sampler can draw per belt):**

| Belt | Count | Briefs that can draw it |
|---|---:|---|
| white | 1 | url-shortener only |
| yellow | 4 | all four |
| green | 4 | all four |
| blue | 3 | notification-service, news-feed, vietnam-toll-network |
| black | 2 | news-feed, vietnam-toll-network |

White is the thinnest belt by 4x and the only belt with a single brief. That is the real gap.

---

## 4. Six candidate tuples, ranked by cheapness

Ranked by cheapness, defined as:

1. **No Python edit** — no new `completeness_categories` keys (which would require an `extractor.py`
   cue edit), no new `check_consistency_collision` branch, no new scale-math key.
2. **No brief edit** — `belt_range` and `structural_metadata` unchanged (see §0.1 for why this
   matters for white).
3. **No duplicate** — adds a collision card or flips `canonical_architecture_survives` relative to
   the same-brief same-belt tuple.
4. **Passes `validate_bank_entry.py` without hand-holding** — feasible `calibrated_belt` computed
   from the same weight table.

Each candidate below was scored with the real `compute_difficulty_score` against its brief's
`belt_range`. **All six candidates were scored end-to-end through `compute_difficulty_score`**
against their brief's range; the "computed score / belt" column is code output. The field set for
each candidate (collision count, categories, thresholds, stakeholders, dual, canonical) is what was
fed in; the *collision text* is a suggested card that must be re-validated with `validate_bank_entry.py`
when written.

| Rank | Brief | Target belt | `tuple_id` (suggested) | Axis inverted vs existing | Computed score / belt | Not a duplicate because | Effort |
|---:|---|---|---|---|---|---|---|
| **1** | `news-feed` | **green** | `feed_pull_merge_green` | **Fan-out shape inversion**: default-to-pull (read-time merge) rather than push. Same belt as `feed_growing_green`, opposite fan-out *answer* | 9.0 → `green` (verified: 1 collision, 4 cat, 1 tick, 2 thr, 2 stake) | `feed_growing_green` C-1 is "SQL JOIN on read vs <500ms"; this C-1 is "pull merge at read × <500ms at 1M DAU". Different canonical choice, same belt. | 1 JSON tuple |
| **2** | `url-shortener` | **yellow** | `url_multi_tenant_yellow` | **Collision-detector inversion**: single-tenant alias collision is `url_mid_yellow` C-1; multi-tenant (cross-org) custom-alias collisions add a shape no existing tuple has | 6.5 → `yellow` (verified: 1 collision, 4 cat, 1 tick, 1 thr, 1 stake) | New collision card: "aliases are globally unique but org-scoped lookups must not leak". Introduces a decision (tenant isolation) no current tuple needs. | 1 JSON tuple |
| **3** | `notification-service` | **green** | `notif_preference_green` | **Compliance/preference axis**: quiet-hours + per-user preference store vs campaign burst — the `preferences_and_compliance` category as the *collision*, not a side note | 9.0 → `green` (verified: 1 collision, 4 cat, 1 tick, 2 thr, 2 stake) | `notif_multi_channel_green` C-1 is "pref filtering vs burst ingestion" — **same lesson**. This one's card is "unsubscribe/quiet-hours state must be consistent across channels, mid-blast". Different card; **moderate duplicate risk**, see 4.2. | 1 JSON tuple |
| **4** | `vietnam-toll-network` | **blue** | `toll_ledger_blue` | **Ledger-query axis**: append-only ledger write vs indexed read by owner/bridge/time — the `transaction_history_ledger_and_queries` category as the collision | 14.5 → `blue` (verified: 2 collisions, 4 cat, 2 tick, 3 thr, 2 stake, dual) | `toll_national_blue` C-1/C-2 are fee-API sync and retry double-charge. This adds a *ledger indexing* collision; the fee-API card is reused as C-1 so it is close to `toll_national_blue`. **Moderate duplicate risk.** | 1 JSON tuple |
| **5** | `news-feed` | **blue** | `feed_cold_cache_blue` | **Cold-cache / stampede axis** at blue: 100K cold misses + singleflight, instead of celebrity + read-your-writes | 15.0 → `blue` (verified: 2 collisions, 5 cat, 2 tick, 3 thr, 2 stake, dual) | `feed_hybrid_blue` C-1/C-2 are read-your-writes and Redis RAM. This swaps in a cold-storm card (currently black-only in `feed_celebrity_black` C-3). Different failure mode. | 1 JSON tuple |
| **6** | `notification-service` | **white** *(requires `belt_range.floor` edit yellow→white)* | `notif_single_channel_white` | **New floor**: single channel (email only), 1 stakeholder, 0 collisions, 0 ticks, canonical survives — the simplest notification problem | 2.0 → clamps to **`yellow`** unless `belt_range.floor` is edited to `white` | **Only a non-duplicate if the floor edits.** With the floor left at `yellow`, this is the same 0-collision / 1-stakeholder shape as `notif_transactional_yellow` and *is* a duplicate. | 1 JSON tuple **+ brief floor edit** |

**Rejected scale-only variants (documented so #92 does not re-derive them):**

- `toll_sensor_fallback_yellow` — 5.0 → `yellow` with 0 collisions. Its axis tuple is **identical**
  to `toll_regional_yellow` (0 collisions, 3 cat, 1 tick, 1 thr, 1 stake); only the collision
  *text* differs. This is a pure scale-down and fails the duplicate bar.
- `feed_flash_yellow` — 6.0 → `yellow` with 1 collision. Its collision card is `feed_celebrity_black`
  C-1 moved to low scale: the same 10k-follower fan-out lesson at a smaller treadmill. Scale-only.

### 4.1 Why the cheapest six are not "scale down", and what the real axis costs

The four "cheap-looking" options that only lift a number (`toll_sensor_fallback_yellow`,
`feed_flash_yellow`, and any `notif_*_yellow` clone) **are duplicates** — they add a scale line and
zero new collision card. The six ranked above each flip a *decision*:

1. **Rank 1 `feed_pull_merge_green`** — flips the fan-out default itself (push → pull). No brief
   edit, same belt as the tuple it replaces in spirit but the answer is the opposite. **Cheapest real
   decision.**
2. **Rank 2 `url_multi_tenant_yellow`** — adds a decision (tenant scoping) no tuple needs today.
   Cheap because `url-shortener` already has the alias-detector infrastructure.
3. **Rank 3 `notif_preference_green`** — turns the compliance category into an actual collision.
   Moderate duplicate risk with `notif_multi_channel_green`; acceptable only if the card is written
   as cross-channel consistency, not as "pref lookups are slow".
4. **Rank 4 `toll_ledger_blue`** — adds a ledger-index collision. Moderate risk because it reuses
   `toll_national_blue`'s fee-API card as C-1; the *new* card (index vs append) is the value.
5. **Rank 5 `feed_cold_cache_blue`** — the cold-storm failure mode currently lives only at black.
   Moving it to blue is a genuine new failure mode at that belt, not a scale change.
6. **Rank 6 `notif_single_channel_white`** — the only path to true white variety, but the most
   expensive: it needs a `belt_range.floor` edit *and* it duplicates the yellow tuple if the edit
   does not happen. Include it only if #92 accepts the brief edit.

### 4.2 Recommended 6, ordered, with the edit cost made explicit

Only **one** of the six needs a one-line `belt_range` edit (Rank 6, the white floor). If #92 forbids
brief edits, **drop Rank 6** and the honest fifth/sixth slot becomes weakest: a second
`notification-service` green (`notif_priority_blue` computes 12.0 = green with 2 collisions and no
dual-flag, so it would need more fields to reach blue) or a second `url-shortener` green (already
occupied by `url_prod_green`). There is no clean sixth without either a brief edit or accepting a
moderate duplicate — that is the real cost of 14 → 20 on four briefs.

| Order | Brief | Belt | Axis flipped | Verdict | Cost |
|---:|---|---|---|---|---|
| 1 | `news-feed` | green | push → pull-merge default (fan-out shape) | **Distinct; take it** | tuple |
| 2 | `url-shortener` | yellow | multi-tenant alias isolation | **Distinct; take it** | tuple |
| 3 | `news-feed` | blue | cold-cache storm failure mode | **Distinct; take it** | tuple |
| 4 | `vietnam-toll-network` | blue | ledger index vs append collision | Distinct card; reuses fee-API as C-1 | tuple |
| 5 | `notification-service` | green | cross-channel preference/quiet-hours consistency | Moderate duplicate risk; card wording decides | tuple |
| 6 | `notification-service` | white | single-channel floor | Only if `belt_range.floor` edits; else duplicate | tuple + floor edit |

If #92 wants **no brief edits at all**, the fifth slot is the weak one; the sixth must come from a
brief that still has room — the only clean uninhabited slot is `url-shortener`'s single **green**
(`url_prod_green` is the only one, so a second green there is an intra-brief duplicate too). In that
case the honest answer is **five tuples plus one `notif_single_channel_white` with the brief edit**,
because `notification-service`'s white slot cannot be filled without it.

### 4.3 Unverified / out of scope for this report

- **Whether the sampler treats a `belt_range` edit as acceptable.** The validator rejects
  `floor > ceiling`, but nothing forbids widening `notification-service` to `[white..black]`.
  Whether that is a "brief edit" the map allows is a #92 decision, not a fact in this repo.
- **Whether any runtime prompt or detector depends on `belt_range` beyond `clamp_belt_to_range`.**
  I read `session_sampler.py` and `bank_math.py` end-to-end; I did not exhaustively grep every
  graph node for `belt_range` reads. A widening of `notification-service` should be smoke-tested
  with the `frozen`/`dev` eval suites before it ships.
- **The exact `calibrated_belt` of hidden fields.** The candidate scores in §4 were computed with
  `compute_difficulty_score` on the same seven fields; any authored `consistency_collisions`
  text must be added to `extractor.py`'s cue map **only if** the collision is not already
  declared on the brief, which is why "no new Python" is the cheapness axis.

---

## 5. Summary for #92

- **Only three structural levers exist today:** collision count (0/1/2/3), canonical-survives, and
  which `check_consistency_collision` template branch exposes the failure. Scale numbers change the
  treadmill, not the answer.
- **The real near-duplicates are cross-brief** (the score-9.0 triple and the score-14.5 pair). No
  two tuples in the same brief are duplicates. The bar for a new tuple is: *same-brief, same-belt,
  must add a new collision card or flip canonical-survives.*
- **The white-belt gap in `notification-service` is structural, not cosmetic.** `belt_range`
  clamps a tuple to the brief; `notification-service`'s ceiling is `blue` and its floor is
  `yellow`, so a white tuple there is impossible without editing the brief. True white variety
  therefore costs one brief edit (`belt_range.floor: yellow → white`) plus one tuple;
  `url-shortener` already owns the only white slot today.
- **The six cheapest are:** `feed_pull_merge_green` (green, push→pull), `url_multi_tenant_yellow`
  (yellow, tenant-scoped aliases), `feed_cold_cache_blue` (blue, cold-storm failure mode),
  `toll_ledger_blue` (blue, ledger index vs append), `notif_preference_green` (green, cross-channel
  preference consistency — moderate duplicate risk), and `notif_single_channel_white` (white,
  single-channel floor — *requires `belt_range.floor` edit; duplicate without it*).
- **Rejected as scale-only duplicates:** `toll_sensor_fallback_yellow` (same 0-collision axis tuple
  as `toll_regional_yellow`) and `feed_flash_yellow` (`feed_celebrity_black` C-1 at low scale).
- **Do not author a tuple that only lowers scale.** `feed_hobby_yellow`, `toll_regional_yellow`,
  and `notif_transactional_yellow` already provide the three affordable low-scale "canonical works"
  lessons; a fourth is arithmetic, not architecture.
