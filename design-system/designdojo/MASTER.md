# DesignDojo Master Design System: Budo & High-Performance Engineering

> **LOGIC:** When building a specific page, first check `design-system/designdojo/pages/[page-name].md`.
> If that file exists, its rules **override** this Master file. If not, strictly follow the rules below.

---

**Project:** DesignDojo 🥋  
**Category:** Multi-Agent AI System Design Training Arena  
**Cultural Paradigm:** Japanese Budo (武道 — Martial Discipline), Wabi-Sabi (侘寂 — Uncluttered Precision), and Shokunin Kishitsu (職人気質 — Craftsmanship)  
**Design Dials:** Variance 7/10 (Balanced / Modern) | Motion 5/10 (Standard / Purposeful) | Density 7/10 (Developer Console Standard)  
**Target Stack:** Next.js 14 (App Router) + Tailwind CSS + shadcn/ui (Radix Primitives) + React Flow + Lucide/Phosphor Icons + JetBrains Mono  

---

## 1. Design Philosophy: The Martial Way of Systems

DesignDojo is not a generic chatbot and not an anime parody. It is a modern, high-precision engineering dojo where software engineers spar with an expert panel under strict martial etiquette (**Rei 礼**), undergo sudden stress-testing (**Zanshin 残心**), and advance through belt ranks following the classic martial progression of **Shu-Ha-Ri (守破離)**:

* **Shu (守 — Obey the Rules):** White Belt fundamentals; validating scale and non-functional requirements before touching architecture.
* **Ha (破 — Break the Form):** Green & Blue Belts; dissecting trade-offs, handling fan-out bottlenecks, and knowing where canonical patterns fail.
* **Ri (離 — Transcend):** Black Belt mastery; calmly defending distributed failover and surviving chaos outages with zero panic.

### Visual Pillars
1. **Sumi-e (墨絵) Dark Palette:** Deep ink-stone backgrounds (`#080A0F`), layered slate tatami surfaces (`#111622`), crisp typography with 7:1+ contrast, and sharp accent strikes.
2. **Tatami (畳) Modular Grid:** Strict 8px baseline rhythm with 2:1 and 1:2 aspect ratios reflecting traditional tatami proportions in dashboard panels.
3. **Kamon (家紋) Crest Semantics:** Every agent and state is identified by a minimalist geometric crest icon rather than arbitrary emojis or cartoons.
4. **Living Architecture:** The whiteboard canvas is alive—components materialize as candidate designs evolve, and flash crimson under Scalability Skeptic attacks.

---

## 2. Global Design Tokens

### 2.1 Color Palette (CSS Variables & OKLCH)

```css
:root {
  /* Sumi-e Dark Theme Base (Default & Enforced) */
  --color-background: #080A0F;           /* Ink Obsidian (Canvas Base) */
  --color-surface-tatami: #111622;       /* Tatami Mat (Card & Panel Surface) */
  --color-surface-elevated: #182030;     /* Elevated Paper Card */
  --color-surface-hover: #1F2A3F;        /* Interactive Hover Surface */
  --color-border-subtle: rgba(255, 255, 255, 0.08); /* Fine Washi Paper Divider */
  --color-border-strong: rgba(255, 255, 255, 0.16); /* Structural Grid Line */

  /* Text & Readability (WCAG AAA / AA Compliant) */
  --color-foreground: #F8FAFC;          /* Rice Paper White (Primary Headings/Text - 15:1 contrast) */
  --color-foreground-muted: #94A3B8;    /* Mist Gray (Descriptions, Helper text - 6.5:1 contrast) */
  --color-foreground-subtle: #64748B;   /* Slate Ash (Timestamps, Inactive states - 4.5:1 contrast) */

  /* Brand & Martial Accents */
  --color-torii-vermilion: #EA580C;     /* Shinto Torii Red (CTA, Highlights, Focus Rings) */
  --color-zen-bamboo: #10B981;          /* Zen Bamboo Green (Success, Validated Exit Gates) */
  --color-katana-steel: #38BDF8;        /* Forged Steel Blue (Active Routing, Mentions) */
  --color-destructive: #EF4444;         /* Kumite Chaos Crimson (Failure Injection, SPOF) */
}
```

### 2.2 The 5-Agent Identity Palette

Each agent has a dedicated martial archetype, Kamon emblem, border accent, and semantic glow:

| Agent | Dojo Archetype | Primary Hue | Hex Code | Tailwind Utility Classes | Kamon / Vector Icon |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Moderator** | **Dojo Cho / Sensei** (道場主)<br>Presiding Master | Imperial Amber | `#F59E0B` | `text-amber-400 bg-amber-950/40 border-amber-500/40` | `ShieldAlert` / `Compass` |
| **Requirements Analyst** | **Kenshi** (剣士)<br>The Disciplined Scout | Horizon Sky | `#0EA5E9` | `text-sky-400 bg-sky-950/40 border-sky-500/40` | `Cpu` / `Target` |
| **Data Architect** | **Kaji-shi** (鍛冶師)<br>Master Armorer | Mystic Indigo | `#6366F1` | `text-indigo-400 bg-indigo-950/40 border-indigo-500/40` | `Database` / `Layers` |
| **Scalability Skeptic** | **Ronin / Sparring Partner** (組手)<br>Chaos Tester | Crimson Flame | `#EF4444` | `text-rose-400 bg-rose-950/40 border-rose-500/40` | `Flame` / `Zap` |
| **Hiring Manager** | **Shihan** (師範)<br>Grandmaster Evaluator | Jade Emerald | `#10B981` | `text-emerald-400 bg-emerald-950/40 border-emerald-500/40` | `Award` / `Scroll` |

### 2.3 Belt Progression System Palette (5 Ranks)

| Belt Tier | Kanji | Color Name | Hex Token | Glow & Border Token | Benchmark Arena | Score & Seniority |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **White Belt** | 白帯 (*Shiro-obi*) | Ivory Cloud | `#F8FAFC` | `border-slate-200/50 shadow-slate-200/10` | Diagnostic Baseline | $< 60\%$ (Intern / Foundation) |
| **Yellow Belt** | 黄帯 (*Kiiro-obi*) | Amber Gold | `#EAB308` | `border-amber-500/50 shadow-amber-500/20` | URL Shortener Kata | $60\% - 74\%$ (Junior / L3) |
| **Green Belt** | 緑帯 (*Midori-obi*) | Bamboo Jade | `#10B981` | `border-emerald-500/50 shadow-emerald-500/20` | Notification Service Kata | $75\% - 84\%$ (Mid-Level / L4) |
| **Blue Belt** | 青帯 (*Ao-obi*) | Samurai Ocean | `#3B82F6` | `border-blue-500/50 shadow-blue-500/20` | News Feed Kata | $85\% - 94\%$ (Senior / L5) |
| **Black Belt** | 黒帯 (*Kuro-obi*) | Urushi Lacquer | `#0F172A` | `border-amber-400/80 shadow-amber-400/30` | Full Chaos Sparring Run | $\ge 95\%$ (Staff / Principal L6+) |

---

## 3. Typography & Character System

### 3.1 Font Families

```css
/* Google Fonts Import */
@import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500;700&family=Noto+Sans+JP:wght@400;500;700&family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');

:root {
  --font-sans: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
  --font-kanji: 'Noto Sans JP', 'Hiragino Sans', 'Meiryo', sans-serif;
  --font-mono: 'JetBrains Mono', 'Fira Code', monospace;
}
```

* **UI & Headings (`--font-sans`):** `Plus Jakarta Sans` — ultra-clean, modern geometric humanist typography with superb legibility.
* **Japanese Accents & Badges (`--font-kanji`):** `Noto Sans JP` — balanced strokes for belt names (`白帯`, `緑帯`, `青帯`), martial commands (`始め`, `待て`, `それまで`), and archetype subtitles.
* **Calculations & System Metrics (`--font-mono`):** `JetBrains Mono` — used strictly for QPS throughput, storage math (`100M DAU x 200B`), latency budgets (`< 100ms p99`), and code-level schema keys.

### 3.2 Type Scale (Desktop & Mobile)

| Token | Size | Line Height | Weight | Letter Spacing | Use Case |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `display` | 40px / 2.5rem | 1.15 | 800 (ExtraBold) | `-0.03em` | Hero Kata Title, Final Score Grade |
| `h1` | 32px / 2.0rem | 1.20 | 700 (Bold) | `-0.02em` | Stage Machine Header, Problem Title |
| `h2` | 24px / 1.5rem | 1.30 | 700 (Bold) | `-0.01em` | Panel Section, Canvas Panel Header |
| `h3` | 18px / 1.125rem | 1.40 | 600 (SemiBold) | `0em` | Agent Persona Name, Metric Title |
| `body-lg` | 16px / 1.0rem | 1.60 | 400 / 500 | `0em` | Agent dialogue, Candidate answer input |
| `body-sm` | 14px / 0.875rem | 1.50 | 400 / 500 | `+0.01em` | Exit criteria list item, component tooltip |
| `caption` | 12px / 0.75rem | 1.40 | 600 (SemiBold) | `+0.04em` | Stage badges, kanji tags, timestamps |
| `mono` | 13px / 0.8125rem | 1.50 | 500 (Medium) | `0em` | QPS numbers, memory bytes, latency |

---

## 4. Spacing, Rhythm & Tatami Proportions

### 4.1 Spacing Scale (8pt Baseline Rhythm)

Density: **7/10 (Standard Developer Tooling)**

| Token | Pixels | Rem | Usage |
| :--- | :--- | :--- | :--- |
| `--space-3xs` | 2px | 0.125rem | Hairline borders, micro badges |
| `--space-2xs` | 4px | 0.25rem | Badge padding, icon-text gap |
| `--space-xs` | 8px | 0.5rem | Button inline gap, tight list gap |
| `--space-sm` | 12px | 0.75rem | Card inner padding (compact), input padding |
| `--space-md` | 16px | 1.0rem | Standard card padding, chat item spacing |
| `--space-lg` | 24px | 1.5rem | Section spacing, container insets |
| `--space-xl` | 32px | 2.0rem | Modal padding, major layout gaps |
| `--space-2xl` | 48px | 3.0rem | Stage transition hero spacing |
| `--space-3xl` | 64px | 4.0rem | Landing hero vertical margin |

### 4.2 The Tatami 2:1 Aspect Ratio

When designing side-by-side split panels (e.g., **Left: Chat Stream & Moderator Stage Gate** | **Right: Living Architecture Canvas**):
* Maintain a **1:1** or **5:7** ratio on desktop displays (`≥ 1280px`).
* Stack vertically with sticky stage progression on mobile (`< 1024px`).
* All cards feature rounded corners with `border-radius: 12px` (standard) and `border-radius: 16px` (modal / whiteboard frames).

---

## 5. Core Component Specifications

### 5.1 Tatami Chat Message Card

```html
<!-- Agent Message Item -->
<div class="flex flex-col gap-2 p-4 rounded-xl bg-slate-900/70 border border-slate-800 transition hover:border-slate-700">
  <div class="flex items-center justify-between">
    <div class="flex items-center gap-2.5">
      <!-- Agent Kamon Crest Badge -->
      <div class="w-7 h-7 rounded-lg border border-amber-500/40 bg-amber-500/10 flex items-center justify-center text-amber-400">
        <svg class="w-4 h-4" ... />
      </div>
      <div class="flex items-baseline gap-2">
        <span class="text-sm font-bold text-slate-100 tracking-tight">Moderator</span>
        <span class="text-xs font-semibold text-amber-400/90 font-['Noto_Sans_JP']">道場主 (Sensei)</span>
      </div>
    </div>
    <span class="text-xs font-mono text-slate-500">14:02:15</span>
  </div>

  <!-- Agent Message Body -->
  <div class="text-sm leading-relaxed text-slate-200 pl-9 font-normal">
    Step onto the tatami. We begin with the <strong class="text-amber-300">URL Shortener Kata</strong>. 
    Analyst, interrogate the scale requirements.
  </div>

  <!-- Verbatim Quote Pill (if evidence citation) -->
  <div class="mt-2 ml-9 px-3 py-1.5 rounded-md bg-slate-950/80 border-l-2 border-amber-500 text-xs text-slate-300 font-mono">
    "Candidate volunteered 100M URLs/month and 10:1 read ratio unprompted."
  </div>
</div>
```

### 5.2 Stage Gate & Exit Criteria Checklist

The Moderator displays the stage progression at the top of the interview:
* **CLARIFYING (始め - Hajime):** Exit requires Functional + Non-Functional + Scale numbers.
* **HIGH_LEVEL (構想 - Kousou):** Exit requires API contracts + Core components identified.
* **DEEP_DIVE (鍛錬 - Tanren):** Exit requires Schema/Storage + Sharding + Bottleneck analysis.
* **WRAP_UP (結び - Musubi):** Final rubric scoring + Belts.

**Visual Specs:**
* Active Stage is highlighted with a pulse dot and Torii Vermilion ring.
* Exit Criteria items render as animated checkboxes (`Lucide.CheckCircle2`). When checked, they turn `--color-zen-bamboo` (`#10B981`).
* Radial Jev Decision Confidence ring (`0–100%`) indicates the Moderator's confidence that current stage exit conditions are satisfied.

### 5.3 Living Architecture Graph Node (React Flow)

Custom React Flow node styling for dynamic architecture diagrams:
* **Default Node:** Dark obsidian card (`#111622`), 1px slate border (`#334155`), clean icon + title + technology pill.
* **Attack-Flash State (`kumite-attack`):** When the Scalability Skeptic attacks a component (e.g. `Cache Redis Cluster` or `Key Generation Node` fails):
  * Node flashes with crimson glow (`box-shadow: 0 0 20px rgba(239, 68, 68, 0.6)`).
  * High-frequency subtle shake (100ms duration).
  * Outage banner pops above node: `[CHAOS INJECTED: 100x Traffic Surge]`.

```css
@keyframes kumite-attack-flash {
  0% { border-color: rgba(239, 68, 68, 0.3); box-shadow: 0 0 0 rgba(239, 68, 68, 0); }
  50% { border-color: rgba(239, 68, 68, 1); box-shadow: 0 0 24px rgba(239, 68, 68, 0.8); }
  100% { border-color: rgba(239, 68, 68, 0.5); box-shadow: 0 0 8px rgba(239, 68, 68, 0.3); }
}

.node-under-attack {
  animation: kumite-attack-flash 600ms ease-in-out infinite alternate;
}
```

### 5.4 Martial Belt Scorecard

* **Header:** Dojo Seal with earned belt (e.g., `🥋 青帯 (Blue Belt - Senior Level)`).
* **Radar Chart / 4-Bar Metric:**
  1. Requirements Gathering (`0–5` against written rubric anchors)
  2. Data Modeling (`0–5` against written rubric anchors)
  3. Scalability Reasoning (`0–5` against written rubric anchors)
  4. Trade-Off Articulation (`0–5` against written rubric anchors)
* **Verbatim Receipts:** Each dimension features 2 exact candidate quotes cited from transcript with turn indices.
* **Kaizen (改善) Growth Guidance:** Concrete, objective points for advancing to the next belt rank.

---

## 6. Sound & Micro-Interaction Guidelines

1. **Rei / Stage Advance:** Soft, deep wooden percussion (*Hyoshigi* 拍子木 or low *Taiko* thud) synthesized cleanly with HTML5 Web Audio oscillator (60Hz -> 180Hz sine drop, 150ms). Zero network audio lag.
2. **Kumite Sparring Strike:** Crisp wooden clack when the Skeptic attacks a component on the React Flow canvas.
3. **Turn Microphone Yield:** Subtle metallic slide when user uses `@mention` (e.g., `@skeptic`, `@analyst`) to override the panel routing.

---

## 7. Forbidden Anti-Patterns (Do NOT Use)

- ❌ **No Emojis as Structural Icons:** Never use emojis (🎨, 🚀, ⚙️) for buttons, navigation, or architecture nodes. Always use Lucide/Phosphor vector SVGs.
- ❌ **No Cartoonish Anime Tropes:** Avoid loud pop-culture caricatures, samurai sword clipart, or broken phonetic accents. Respect authentic martial restraint.
- ❌ **No Pure White Backgrounds (`#FFFFFF`):** High brightness burns candidate eyes during 45-minute intense mock interviews. Use dark OLED/Sumi-e surfaces.
- ❌ **No Layout-Shifting Hovers:** Card hover effects must not alter container geometry; use opacity, border-color, and subtle GPU `translateY(-2px)`.
- ❌ **No Uncalibrated Text Scores:** Never display generic "Good job!" or "You scored 8/10" without citing the exact rubric anchors and transcript receipts.

---

## 8. Pre-Delivery Checklist

- [ ] All 5 agent color tokens match their assigned martial archetype.
- [ ] Primary text contrast is ≥ 7:1 against dark surfaces (`#F8FAFC` on `#080A0F`).
- [ ] Secondary text contrast is ≥ 4.5:1 (`#94A3B8`).
- [ ] Interactive touch targets meet minimum 44x44px.
- [ ] Keyboard navigation (`Tab`, `Enter`, `Escape`) traverses chat input, modal dialogs, and whiteboard nodes cleanly.
- [ ] `prefers-reduced-motion` suppresses attack-flash pulses and smooths transforms.
- [ ] Canvas renders smoothly at 60fps with zero layout shifts on streaming agent tokens.
