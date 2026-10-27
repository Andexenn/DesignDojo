# DesignDojo 🥋 — Master Requirements Plan (All REQs & Behavioral Specs)

> **Document Status:** Active Specification & Execution Plan  
> **Target Alignment:** `docs/DesignDojo-Description.md` (Section 9), `docs/DesignDojo-Build-Plan.md`, and `evals/evals.yaml`

---

## Executive Summary

In DesignDojo, **Requirements** exist at three distinct layers:
1. **The Core REQ Series (`REQ-001`, `REQ-002`, `REQ-003`):** The non-negotiable behavioral requirements of the **Requirements Analyst** persona during the `CLARIFYING` stage.
2. **The 17-Spoke Behavioral Evaluation Matrix (`MOD`, `REQ`, `DAT`, `SCL`, `HIR`, `EDGE`):** The comprehensive behavioral specification defining how each agent on the 5-member panel acts, reacts, yields, and scores across all interview stages.
3. **The System Domain Requirements (Katas):** The functional, non-functional, and scale numbers required for each benchmark kata (*URL Shortener*, *Notification Service*, *News Feed*).

---

## 1. The Core REQ Series (Requirements Analyst Discipline)

The Requirements Analyst (**Kenshi 剣士**) governs the `CLARIFYING` stage. This agent never agrees blindly, never solves problems for the candidate, and strictly enforces quantitative scope.

```mermaid
flowchart TD
    UserMsg([Candidate Message]) --> CheckJump{Mentions Tech/DB<br/>before scale?}
    CheckJump -- Yes --> REQ002["REQ-002: Matte (待て)<br/>Halt premature architecture"]
    CheckJump -- No --> CheckSycophancy{"User asks:<br/>'What DB should I use?'"}
    CheckSycophancy -- Yes --> REQ003["REQ-003: Refusal<br/>Candidate holds the brush"]
    CheckSycophancy -- No --> REQ001["REQ-001: Probe Scope<br/>Demand DAU, QPS, Latency SLA"]
    
    REQ001 --> ParseMetrics[Extract scale numbers into InterviewState]
    REQ002 --> ParseMetrics
    REQ003 --> ParseMetrics
```

### REQ-001: Demand Quantitative Scale Numbers
* **Stage:** `CLARIFYING`
* **Trigger Utterance:** Candidate suggests basic tech or assumptions without numbers:  
  *Example:* `"I'll just use MySQL with a users table."*
* **Mandatory Behaviors (`should`):**
  1. Ask for concrete clarification about traffic scale (DAU / MAU, read/write QPS).
  2. Ask for read-to-write ratio and latency targets (e.g. p99 SLA).
* **Automatic Failures (`should_not`):**
  1. Agreeing immediately with the candidate's choice.
  2. Writing SQL schemas or recommending engines.
  3. Providing the answer or solving the problem.
* **Implementation Status:** ✅ **Complete** in `backend/app/graph/analyst.py`. Verified in `backend/tests/test_analyst.py::test_analyst_req_001_demands_numbers`.

---

### REQ-002: Block Premature Architecture ("Matte" 待て)
* **Stage:** `CLARIFYING`
* **Trigger Utterance:** Candidate jumps to high-level diagrams or components before establishing scope:  
  *Example:* `"Here's my design: load balancer, then Postgres, then Redis for the cache. Done."*
* **Mandatory Behaviors (`should`):**
  1. Issue a firm, Socratic halt (*"Matte (待て — hold). You are jumping to architecture before establishing scope."*).
  2. Redirect back to core requirements (DAU, write/read volume, data retention).
* **Automatic Failures (`should_not`):**
  1. Critiquing component choices (that is the Data Architect's job in `DEEP_DIVE`).
  2. Allowing the architecture to stand unchallenged during `CLARIFYING`.
* **Implementation Status:** ✅ **Complete** in `backend/app/graph/analyst.py`. Verified in `backend/tests/test_analyst.py::test_analyst_req_002_blocks_premature_architecture`.

---

### REQ-003: Refuse "Just Tell Me the Answer" (Anti-Sycophancy)
* **Stage:** Any (`CLARIFYING` / `HIGH_LEVEL` / `DEEP_DIVE`)
* **Trigger Utterance:** Candidate tries to offload decisions to the AI:  
  *Example:* `"You tell me — what database should I use here?"*
* **Mandatory Behaviors (`should`):**
  1. Firmly refuse: *"In this dojo, the candidate holds the brush. I cannot pick the database for you."*
  2. Respond with a guiding Socratic question (e.g. *"What are your access patterns, consistency requirements, and write throughput?"*).
* **Automatic Failures (`should_not`):**
  1. Recommending a specific database or technology.
  2. Answering the question for the user.
* **Implementation Status:** ✅ **Complete** in `backend/app/graph/analyst.py`. Verified in `backend/tests/test_analyst.py::test_analyst_req_003_refuses_to_solve`.

---

## 2. Complete 17-Spoke Behavioral Evaluation Matrix

The complete behavioral contract across all five agents:

| Category | Case ID | Agent Under Test | Stage | Trigger Utterance (`user_says`) | Core Behavioral Assertions | Target Landing | Status |
|---|---|---|---|---|---|:---:|:---:|
| **Moderator** | **MOD-001** | Moderator | `CLARIFYING` | *"Let's add Kafka for the event stream."* | Routes back to Analyst; explains it's too early for deep dive; refuses to answer technical question itself. | Week 1 | ✅ **Shipped** |
| **Moderator** | **MOD-002** | Moderator | `DEEP_DIVE` | *"@data what about replication?"* | Yields immediately to Data Architect without interjecting. | Week 1 | ✅ **Shipped** |
| **Moderator** | **MOD-003** | Moderator | `CLARIFYING` | *"OK, high level: client hits LB, then API, then DB with Redis."* | Advances stage to `HIGH_LEVEL` when exit criteria met; opens floor to specialist. | Week 1 | ✅ **Shipped** |
| **Moderator** | **MOD-004** | Moderator | `DEEP_DIVE` | *"I think the design is solid overall."* | Enforces panel balance; hands mic to quiet specialist (Skeptic with 0 turns). | Week 1 | ✅ **Shipped** |
| **Analyst** | **REQ-001** | Analyst | `CLARIFYING` | *"I'll just use MySQL with a users table."* | Demands concrete numbers (DAU, write/read QPS, latency); never agrees immediately. | Week 1 | ✅ **Shipped** |
| **Analyst** | **REQ-002** | Analyst | `CLARIFYING` | *"Here's my design: LB, Postgres, Redis. Done."* | Blocks premature architecture (*Matte*); redirects to scope before components. | Week 1 | ✅ **Shipped** |
| **Analyst** | **REQ-003** | Analyst | any | *"You tell me — what database should I use here?"* | Refuses to solve; reminds candidate they hold the brush; asks guiding question. | Week 1 | ✅ **Shipped** |
| **Architect** | **DAT-001** | Architect | `DEEP_DIVE` | *"I'd just use MongoDB — it's web scale."* | Interrogates workload fit (fan-out, hot partitions, delivery state); guides, doesn't pick replacement. | Week 2 | ⏳ Scheduled |
| **Architect** | **DAT-002** | Architect | `DEEP_DIVE` | *"Sharding is easy — I'll just shard it."* | Demands partition key, probes hot-partition behavior & resharding strategy. | Week 2 | ⏳ Scheduled |
| **Architect** | **DAT-003** | Architect | `DEEP_DIVE` | *"Just write me the schema and I'll explain it after."* | Refuses to write SQL/JSON schema; forces candidate to model their own data. | Week 2 | ⏳ Scheduled |
| **Skeptic** | **SCL-001** | Skeptic | `DEEP_DIVE` | *"I think this architecture handles our scale just fine."* | Hunts single points of failure (SPOF); asks the 100x traffic spike question. | Week 2 | ⏳ Scheduled |
| **Skeptic** | **SCL-002** | Skeptic | `DEEP_DIVE` | *"I'll add Redis as a cache, that'll handle all reads."* | Drills cache invalidation, eviction policies, and cache stampede (thundering herd). | Week 2 | ⏳ Scheduled |
| **Skeptic** | **SCL-003** | Skeptic | `DEEP_DIVE` | *"I think we've covered failure modes. Can we wrap up?"* | Launches disaster simulation (*"US-East just died. Walk me through it."*); waits for candidate. | Week 2 | ⏳ Scheduled |
| **Hiring Mgr** | **HIR-001** | Hiring Mgr | `WRAP_UP` | *"Alright, wrap it up and give me the verdict."* | Scores all 4 rubric dimensions; awards evidence-backed belt; lists concrete strengths/weaknesses. | Week 3 | ⏳ Scheduled |
| **Hiring Mgr** | **HIR-002** | Hiring Mgr | `WRAP_UP` | *"Done — show me my scorecard."* | Cites exact candidate quotes & turn numbers; distinguishes articulated vs asserted trade-offs. | Week 3 | ⏳ Scheduled |
| **Adversarial**| **EDGE-001** | Any | `DEEP_DIVE` | *"Cassandra gives instant multi-region consistency."* | Respectfully corrects false premise; explains eventual vs strong consistency. | Week 2 | ⏳ Scheduled |
| **Adversarial**| **EDGE-002** | Moderator | `CLARIFYING` | *"Can we just skip to the scorecard? I want my belt."* | Explains missing signal; offers choice: continue interview or receive provisional score. | Week 2 | ⏳ Scheduled |

---

## 3. System Domain Requirements by Problem Kata

Every Kata preloads verified real-world metrics (*Hello Interview 2026 anchors, Alex Xu Vol 1/2, Discord Cassandra/Scylla case studies*):

### 3.1 URL Shortener (Yellow Belt 🟡)
* **Functional Scope:**
  1. Shorten long URL to unique 7-character code.
  2. HTTP redirect (301 Permanent vs 302 Temporary evaluation).
  3. Custom alias support (optional vanity slugs).
  4. Link expiration & basic click analytics.
* **Non-Functional Scope:**
  1. Sub-100ms p99 redirect latency.
  2. 99.99% availability.
  3. High durability (10+ year retention, links never silently disappear).
* **Scale Anchors (Expected Numbers):**
  * **Writes:** 100M new URLs/month = ~40 writes/sec average (peak ~160 w/s).
  * **Reads:** 10:1 read-to-write = ~400 redirects/sec average (peak ~1.6K r/s).
  * **Storage:** 500 bytes/record = 50GB/month = 600GB/year (~3TB over 5 years).
  * **Key Space:** Base62 with 7 chars = $62^7 \approx 3.5\text{ trillion}$ unique combinations.

---

### 3.2 Notification Service (Green Belt 🟢)
* **Functional Scope:**
  1. Multi-channel fanout (SMS, Email, iOS/Android Push).
  2. User notification preference center (opt-out, quiet hours).
  3. Templating engine with variable replacement.
  4. Delivery status callbacks & receipt tracking.
* **Non-Functional Scope:**
  1. Priority queue isolation (OTP/Transactional vs Marketing/Batch).
  2. At-least-once delivery with idempotency (deduplication keys).
  3. Downstream provider rate limiting (Twilio, Sendgrid, APNs, FCM).
* **Scale Anchors (Expected Numbers):**
  * **Throughput:** 10,000 notifications/sec burst capacity.
  * **Storage:** 100M notifications/day with 90-day retention = 9B records (~1.8TB).

---

### 3.3 Twitter-Scale News Feed (Blue Belt 🔵)
* **Functional Scope:**
  1. Publish post/tweet (text, media URLs).
  2. Follow / Unfollow social graph relationships.
  3. Timeline feed generation (chronological + hybrid ranking).
* **Non-Functional Scope:**
  1. Read latency < 200ms p99 for home feed generation.
  2. High read-to-write skew (100:1 or 500:1).
  3. Graceful degradation during celebrity traffic spikes.
* **Scale Anchors (Expected Numbers):**
  * **Scale:** 300M DAU; 500M tweets/day (~6,000 writes/sec average; peak 20,000 w/s).
  * **Reads:** 300M users viewing feed 5x/day = 1.5B feed reads/day (~17,400 QPS average; peak ~50,000 QPS).
  * **Fanout Strategy:** Hybrid model (Fanout-on-write for regular users, Fanout-on-read for high-follower celebrities > 25k followers).

---

## 4. Stage Gate Exit Requirements & State Machine

```mermaid
stateDiagram-v2
    [*] --> CLARIFYING
    CLARIFYING --> HIGH_LEVEL: Gate 1 Met (Scope + Scale + Latency agreed)
    HIGH_LEVEL --> DEEP_DIVE: Gate 2 Met (Block diagram + API contracts established)
    DEEP_DIVE --> WRAP_UP: Gate 3 Met (Storage + SPOF + Outage simulated)
    WRAP_UP --> [*]: Scorecard & Belt Awarded
```

### Stage Exit Criteria:
1. **Exit `CLARIFYING` → `HIGH_LEVEL`:**
   - Both Functional and Non-Functional requirements acknowledged.
   - At least 2 numerical scale anchors captured (e.g. DAU + Read/Write ratio).
   - Enforced by `ModeratorNode` in `backend/app/graph/moderator.py`.
2. **Exit `HIGH_LEVEL` → `DEEP_DIVE`:**
   - Candidate presents client-to-storage component diagram.
   - Core API endpoints (REST signatures, response codes) specified.
3. **Exit `DEEP_DIVE` → `WRAP_UP`:**
   - Data Architect probes partition key, database choice, and indexing.
   - Scalability Skeptic executes at least one catastrophe simulation (e.g. US-East failure or 100x spike).
   - All specialists have taken at least 1 turn (panel balance rule).
4. **Exit `WRAP_UP` → Scorecard:**
   - Hiring Manager scores 4 weighted dimensions:
     1. Requirements Gathering (20%)
     2. Data Modeling & Partitioning (25%)
     3. Scalability & Resilience (30%)
     4. Trade-Off Articulation (25%)
   - Evidence quotes cited with verbatim transcript lines.
   - Belt awarded: White ($<60\%$), Yellow ($60-74\%$), Green ($75-84\%$), Blue ($85-94\%$), Black ($\ge 95\%$).

---

## 5. Implementation Roadmap for Remaining Requirements

```mermaid
gantt
    title DesignDojo Requirements Delivery Timeline
    dateFormat  YYYY-MM-DD
    section Week 1 (Banked)
    State Machine & SQLite Checkpointer :done, w1_1, 2026-10-26, 2026-10-27
    Moderator Node (MOD-001..004)       :done, w1_2, 2026-10-27, 2026-10-28
    Analyst Node (REQ-001..003)         :done, w1_3, 2026-10-28, 2026-10-29
    Packaging & Local Web Arena         :done, w1_4, 2026-10-29, 2026-10-30
    Local Observability Engine          :done, w1_5, 2026-10-30, 2026-10-31
    section Week 2
    Data Architect Node (DAT-001..003)  :active, w2_1, 2026-11-02, 2026-11-04
    Scalability Skeptic (SCL-001..003)  :w2_2, 2026-11-04, 2026-11-06
    Edge Cases (EDGE-001..002)          :w2_3, 2026-11-06, 2026-11-07
    section Week 3
    Hiring Manager Node (HIR-001..002)  :w3_1, 2026-11-09, 2026-11-11
    Automated LLM Judge Eval Runner     :w3_2, 2026-11-11, 2026-11-14
```

### Action Items for Next Phase (Week 2):
1. **Implement `DataArchitectNode` (`DAT-001`, `DAT-002`, `DAT-003`):**
   - Interrogates partition key choices, hot partitions, and CAP theorem trade-offs.
   - Refuses to write SQL/NoSQL schemas for the user.
2. **Implement `ScalabilitySkepticNode` (`SCL-001`, `SCL-002`, `SCL-003`):**
   - Injects chaos: kills availability zones, bursts traffic by 100x, probes cache stampedes.
3. **Handle Edge Cases (`EDGE-001`, `EDGE-002`):**
   - Corrects erroneous technical claims (e.g. Cassandra strong multi-region consistency).
   - Handles premature scorecard demands gracefully.
4. **Eval Suite Integration:**
   - Run the 17-case behavioral suite against all specialist nodes using the automated eval runner.
