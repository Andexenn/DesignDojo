# Page Design System: The Dojo Lobby (Problem Kata Selection)

> **Inherits from:** `design-system/designdojo/MASTER.md`  
> **Route:** `/` or `/lobby`  
> **Screen Type:** Problem Kata Catalog & Resumable Session Manager  

---

## 1. Visual Hierarchy: The Dojo Entrance

The lobby welcomes the candidate into the dojo before stepping onto the tatami:

* **Hero Section:**
  * Clean, atmospheric Sumi-e background with subtle tatami grid lines.
  * Headline: *"DesignDojo — The System Design Arena That Fights Back."*
  * Quick belt progression overview (`Shu-Ha-Ri` framework).

* **Problem Kata Selection Cards (3 Canonical Problems):**
  1. **URL Shortener (TinyURL / Bitly)** — `白帯 (White Belt)` | Beginner | Core focus: ID generation, 301 vs 302, caching.
  2. **Notification Service** — `緑帯 (Green Belt)` | Intermediate | Core focus: Fan-out bursts, idempotency, multi-channel rate limiting.
  3. **News Feed (Twitter / Instagram)** — `青帯 (Blue Belt)` | Advanced | Core focus: Celebrity problem, hybrid push/pull, hot partition storage.

* **Card Components:**
  * Kanji belt badge in top-right corner (`白帯`, `緑帯`, `青帯`).
  * Expected components count & estimated sparring duration (~45 min).
  * Direct action button: *"Enter Tatami (始め)"* or *"Resume Session (Checkpointer)"*.

* **Session Checkpointer Drawer:**
  * Lists active or paused interviews saved in the SQLite checkpointer.
  * Shows last active stage and timestamp, with a 1-click *"Resume Kata"* button.

---

## 2. 3D Lobby / Spline Integration (Tier B with Fallback)
* If WebGL is enabled: renders an interactive, low-poly 3D Dojo gate with 3 belt banners.
* Fallback: If WebGL fails or takes > 1.5s, gracefully fades in the high-performance CSS grid card view without jank or layout shift.
