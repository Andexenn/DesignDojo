# Page Design System: The Belt Ceremony (Scorecard)

> **Inherits from:** `design-system/designdojo/MASTER.md`  
> **Route:** `/interview/[id]/scorecard`  
> **Screen Type:** Evaluation, Belt Award & Verbatim Receipts  

---

## 1. Visual Hierarchy: The Shihan's Judgment

The scorecard is not an informal summary; it is an evidence-backed judicial record signed by the Hiring Manager (**Shihan 師範**):

* **Hero Belt Banner:**
  * Displays the earned belt insignia across the 5 martial ranks:
    * `白帯 (White Belt)` • `黄帯 (Yellow Belt)` • `緑帯 (Green Belt)` • `青帯 (Blue Belt)` • `黒帯 (Black Belt)`
  * Total composite score out of 100 (`code-computed` from the 4 weighted rubric dimensions).
  * Formal verdict text tied to the earned belt (e.g., *"Blue Belt — strong trade-offs; tighten hot-partition mitigations"* or *"Retain White Belt — deepen hot-partition mitigations"*).

* **The Four Rubric Dimensions (Anchored 0–5):**
  1. **Requirements Gathering (20%)** — Socratic precision, scale estimation, functional boundaries.
  2. **Data Modeling (25%)** — Schema justification, partition keys, access pattern analysis.
  3. **Scalability Reasoning (30%)** — Bottlenecks, SPOF discovery, failover blast radius.
  4. **Trade-Off Articulation (25%)** — Cost vs complexity, ACID vs BASE, push vs pull pricing.

* **Receipts & Verbatim Quotes Drawer:**
  * For every dimension, exactly 2 exact candidate quotes cited directly from the transcript with turn number links.
  * Avoids uncalibrated feedback: judges can click any quote to jump directly into the interview replay turn.

* **Kaizen (改善) Refinement Protocol:**
  * Bulleted actionable growth recommendations written in a firm, constructive martial tone.

---

## 2. Component Tokens & Styling

```css
/* Belt Banner Glow */
.belt-banner-black {
  background: radial-gradient(circle at 50% 0%, rgba(245, 158, 11, 0.15) 0%, rgba(15, 23, 42, 0.8) 100%);
  border: 1px solid rgba(245, 158, 11, 0.4);
  box-shadow: 0 10px 30px rgba(0, 0, 0, 0.5), inset 0 1px 0 rgba(245, 158, 11, 0.2);
}

/* Verbatim Quote Chip */
.quote-chip {
  background: rgba(15, 23, 42, 0.6);
  border-left: 3px solid #38BDF8;
  font-family: var(--font-mono);
  font-size: 0.8125rem;
  color: #E2E8F0;
}
```

---

## 3. Print / Export PDF Mode
* Supports clean single-page PDF rendering for competition judges or candidate portfolios.
* Clean monochrome / sumi-e borders with QR code linking back to verifiable session replay.
