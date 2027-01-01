# Page Design System: Live Interview Arena (Tatami)

> **Inherits from:** `design-system/designdojo/MASTER.md`  
> **Route:** `/interview/[id]`  
> **Screen Type:** Interactive Multi-Agent Sparring Console  

---

## 1. Layout Architecture (The Tatami Split)

The interview view uses a responsive 2-column or 3-column layout adhering to the Tatami proportion:

* **Top Bar (Stage Monitor):**
  * Stage Gate Progression: `CLARIFYING` → `HIGH_LEVEL` → `DEEP_DIVE` → `WRAP_UP`
  * Radial Exit-Criteria Meter: percentage of stage requirements fulfilled
  * Active Speaking Mic: Indicator showing currently speaking agent with their archetype badge
  * Session Timer + Audio Dictation Toggle (Web Speech API mic)

* **Left Panel (50% desktop, 100% mobile): The Panel Chat Stream**
  * Turn discipline indicator: Shows current turn count and turn limit
  * Streaming SSE token buffer with ink-bleed pulse cursor
  * `@mention` autocomplete dropdown for panel override (`@moderator`, `@analyst`, `@architect`, `@skeptic`, `@manager`)
  * Voice dictation input bar with live waveform indicator

* **Right Panel (50% desktop, collapsible drawer mobile): The Living Architecture Canvas**
  * Built on **React Flow**
  * Auto-grows nodes when components are recognized in candidate speech or analyst confirmations
  * **Skeptic Attack Overlay:** Red banner + node crimson pulse when chaos is injected

---

## 2. Interactive States & Component Tokens

### 2.1 Agent Message Card Overrides
* Active speaker gets subtle outer glow matching their archetype color (e.g. `border-amber-500/50 shadow-amber-500/10` for Moderator).
* Non-speaking agents remain dim (`opacity-70`) in the panel bar.

### 2.2 Voice Input (Web Speech API)
* Button: Compact composer icon (`w-8 h-8`), switching to active crimson (`bg-kumite/15 text-rose-300`) while listening; hidden where the browser exposes no `SpeechRecognition` API.
* Listening state: Pulse ring animation `animate-ping motion-reduce:animate-none` with `border-rose-400/60`, paired with a `Listening` pill above the input box (`animate-pulse motion-reduce:animate-none`).
* Real-time transcript preview: Italicized muted interim text inside the listening pill until finalized and appended to the draft.

### 2.3 React Flow Attack Flash
```css
.react-flow__node.attacked {
  border-color: #EF4444 !important;
  box-shadow: 0 0 25px rgba(239, 68, 68, 0.7) !important;
  animation: attack-wobble 0.3s ease-in-out infinite alternate;
}
```

---

## 3. Responsive Behavior
* `≥ 1280px`: Side-by-side 50/50 Tatami split with synchronous scrolling.
* `768px – 1279px`: 60/40 split with compact canvas controls.
* `< 768px`: Tabbed view (`[ 🥋 Sparring Chat ]` | `[ 🗺️ Architecture Canvas ]`) with persistent bottom stage exit tracker.
