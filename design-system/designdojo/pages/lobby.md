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
  * Quick 5-belt progression overview (`Shu-Ha-Ri` framework: White → Yellow → Green → Blue → Black).

* **Problem Kata Selection Cards (3 Canonical Benchmark Arenas):**
  1. **URL Shortener (TinyURL / Bitly)** — `白帯 (White Belt Kata)` | Beginner Arena | Tests White & Yellow Belt fundamentals.
  2. **Notification Service** — `緑帯 (Green Belt Kata)` | Intermediate Arena | Tests Green Belt fan-out and idempotency.
  3. **News Feed (Twitter / Instagram)** — `青帯 (Blue Belt Kata)` | Advanced Arena | Tests Blue & Black Belt distributed mastery.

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
