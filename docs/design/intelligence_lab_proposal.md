# Phase 4 — Intelligence Lab: audit, design system and plan

Status: **proposal + Overview prototype** on branch `feature/intelligence-lab`. Production (`main`, deployed to
Streamlit Community Cloud) is untouched. Nothing here changes data, models, the pipeline or the evaluation.

## 1. Architecture audit (what we build on)

| Layer | Today | Constraint for the redesign |
|---|---|---|
| Analytics, models, SQLite, pipeline | `src/sentiment_agent/` (unchanged) | Not rewritten. Pages keep calling `queries`, `insights`, the engine |
| App shell | `app/streamlit_app.py`, `st.navigation`, 9 pages in `app/views/` | Same pages and URLs |
| Design system | `app/assets/theme.css` (tokens), `app/ui.py` (components), `.streamlit/config.toml` (widget colours) | Replaced by a lab token set; components keep their Python API |
| Charts | Plotly via `st.plotly_chart` (WebGL-capable plotly.js is already in Streamlit's bundle) | Restyle, add selection interactions; no new chart library |
| Custom frontend | None so far | Needed for the 3D object and the boot sequence |
| Hosting | Streamlit Community Cloud, ~230 MB RAM, VADER live backend | No new services, no build step, nothing fetched from CDNs |
| Privacy | No third-party requests from the app's own code (platform telemetry excepted, see DEPLOYMENT.md) | All new assets must be local/inline |

Streamlit **1.67** ships `st.components.v2`: inline HTML/CSS/JS mounted directly in the page (no iframe, no npm
build, no static file server), with data passed from Python and values sent back. This removes the main historical
obstacle to rich frontends in Streamlit.

## 2. Visual design system — "Lab"

**Palette** (contrast measured against the canvas; marks ≥ 3:1, text ≥ 4.5:1):

| Token | Light (default) | Dark | Use |
|---|---|---|---|
| canvas | `#F3F1EC` warm off-white | `#111110` | page |
| panel | `#FBFAF7` | `#1A1918` | panels |
| ink | `#141414` (16.3:1) | `#F1EEE6` | text, structure |
| ink-2 / ink-3 | `#4A4844` / `#6B6862` (4.9:1) | `#C9C5BB` / `#A29E95` | secondary text, labels |
| grid | `#D6D2C9` | `#2A2826` | 1 px technical grid, borders |
| signal | `#F04A0C` safety orange (3.3:1 as a mark) | `#FF6A2B` | the one accent: focus, selection, alerts |
| signal-ink | `#C2410C` (4.6:1) | `#FF6A2B` | orange text |

**Sentiment ramp — "orange means attention".** Orange is no longer neutral branding: it marks what needs a human.

| Sentiment | Light | Dark | Rationale |
|---|---|---|---|
| Positive | `#2F6F55` deep green (5.3:1) | `#5FBF94` | calm, distinct hue |
| Neutral | `#85827B` grey (3.4:1) | `#8E8B84` | recedes |
| Negative | `#3A3733` charcoal (10.5:1) | `#E9E4D9` | heavy, serious |
| Highly unsatisfied | `#F04A0C` signal (3.3:1) | `#FF6A2B` | the alarm colour |

The four differ in **lightness**, not just hue, so they stay distinguishable for colour-blind viewers and in greyscale.
No blue, violet or pink anywhere; no decorative gradients.

**Typography** (system fonts only — web fonts would be third-party requests):
- Display: `"Segoe UI Variable Display", "Helvetica Neue", Arial` — heavy, tight tracking, oversized (clamp 2.4–4.6 rem).
- Technical labels, KPIs, axis ticks: `ui-monospace, "Cascadia Mono", "SF Mono", Consolas` — uppercase, 0.08 em tracking.
- Labels use a bracketed index: `[01] SIGNAL DISTRIBUTION`.

**Geometry:** 0–2 px radii; panels with a 12 px chamfered top-right corner (`clip-path`), 1 px grid borders, a faint
24 px background grid on the canvas, corner tick marks on focused panels. Depth comes from offset hard shadows
(`4px 4px 0 ink @ 8%`), not blur.

**Motion:** 160–240 ms ease-out; reveal-on-load stagger (40 ms) for panels; one idle animation (the 3D core).
`prefers-reduced-motion` disables all of it and renders the core as a static frame.

## 3. Recommended frontend architecture

**Streamlit stays the app framework; rich pieces are small `st.components.v2` components with inline JS.**

- `app/lab/core3d.py` — the 3D "Sentinel Core" (raw WebGL, ~12 KB of JS, no library).
- `app/lab/boot.py` — the boot sequence overlay (HTML/CSS; shown once per session; numbers come from the data).
- `app/assets/lab.css` — the lab token set and panel system (replaces `theme.css` at roll-out).
- Plotly for all data charts, restyled; `st.plotly_chart(on_select="rerun")` for click-to-explore.

Rejected: rewriting the frontend in React/Next (backend rewrite risk, second deployment, cost), npm-built Streamlit
components (build tooling for little gain now that v2 exists), loading Three.js from a CDN (third-party request).

## 4. 3D feasibility

**Raw WebGL instead of Three.js.** The object is a faceted icosahedral core (white facets, charcoal edges) inside a
segmented orange orbit ring — ~1.3 k triangles, one shader pair, flat lighting. That is ~350 lines of WebGL; Three.js
would add ~650 KB unminified (≈170 KB gzipped) plus vendoring work for no visual gain at this scale. Three.js stays
the fallback option if we later need imported models (glTF), shadows or post-processing.

- **Pointer:** the core eases toward the cursor (±18°), with inertia.
- **Idle:** slow rotation + breathing scale (period 6 s).
- **Analysis state:** ring spins up, facets flicker toward orange, then settles (Analyse text page).
- **Data binding (honest):** the ring is split into four arcs whose lengths are the **actual** sentiment shares.
- **Performance:** DPR capped at 1.5, render loop paused when off-screen (IntersectionObserver) or tab hidden, stops
  when removed from the page. Measured in the prototype (see PROGRESS).
- **Fallbacks:** no WebGL → static SVG emblem; `prefers-reduced-motion` → single static frame; mobile → smaller canvas.

## 5. Performance and deployment risks

| Risk | Mitigation |
|---|---|
| Component re-mount on every Streamlit rerun recreating the GL context | Context kept per mount element; later calls only update data |
| Heavier first paint | Inline JS ~12 KB; boot overlay is CSS; no assets fetched |
| GPU-less / old devices | SVG fallback, reduced-motion path, paused when hidden |
| Community Cloud memory | Python side unchanged (~230 MB measured) |
| `st.components.v2` is new API | Pinned Streamlit 1.67.0; a test asserts the API exists |
| Third-party requests | All assets inline; existing test forbids CDN/font URLs |
| Accessibility of canvas | Canvas is decorative (`aria-hidden`); every number it encodes is also in text |

## 6. Page-by-page plan (after prototype approval)

| Page | Lab treatment |
|---|---|
| 1 Overview — command centre | **Prototyped.** Boot sequence, Sentinel Core with real sentiment arcs, KPI readout strip, selectable distribution → live drill-down, category × **priority** matrix (a category × team matrix carries no information: each category maps to exactly one team in the demo data), weekly volume with anomaly beacons |
| 2 Dissatisfaction tracker — ops monitor | Queue-style table with signal bars, orange "attention" rail for open highly-unsatisfied tickets, detail as a terminal-style panel |
| 3 Recurring issues — issue intelligence | Cluster map (2D layout of TF-IDF groups sized by tickets, coloured by dissatisfaction); click a node to inspect |
| 4 Trends & anomalies — exploration | Timeline with anomaly beacons, brushable range (Plotly selection) |
| 5 Ticket explorer — investigation | Split workspace: list ↔ case file panel |
| 6 Analyse text — AI analysis | Sentinel Core switches to analysis state while scoring; result readouts as instrument panels |
| 7 Real-data insights — research | Method sheet styling, CI whiskers, brand ranking |
| 8 Model evaluation — validation | Protocol checklist (pending), metric sheet once labels exist |
| 9 About — architecture | Interactive architecture diagram in the lab style |

Every number on every page continues to come from `app_data/` and the existing analytics functions.

## 7. Prototype results (Overview, 2026-12-04)

Measured with Chrome 158 (Playwright) against the local app:
- **Sentinel Core:** 60 fps, 0.7 ms of work per frame, on Intel UHD integrated graphics (WebGL via ANGLE/D3D11). JS is
  about 12 KB with no library; loaded as an in-page module (no network request).
- **Interaction:** clicking a bar in *Signal distribution* switches the drill-down panel (verified: Positive, 233 tickets).
  A segmented control gives the same choice for keyboard users.
- **Themes:** light and dark render with 0 errors; the ramp inverts as designed.
- **Mobile (390 px):** no horizontal overflow; readouts become a 2 × 2 grid; panels stack.
- **Reduced motion:** boot sequence not shown; the core draws one static frame (0 frames rendered afterwards).
- **Privacy:** 0 third-party requests from the app (the only request reported is a same-origin `blob:` URL Streamlit uses
  to load component code).

**Known prototype gaps (handled at roll-out):** the logo mark and the theme switcher's active state still use the
old indigo (global `config.toml` / logo SVG); other pages keep the old design until approved; the Analyse text
"analysis state" of the core is implemented but only wired up at roll-out.

## 8. Rollout results (all nine pages, 2026-12-05)

| Page | Distinct layout |
|---|---|
| 1 Overview | Signal command: boot sequence, Sentinel Core (real sentiment arcs), readouts, selectable distribution → drill-down, category × priority matrix, anomaly beacons |
| 2 Tracker | Dissatisfaction monitor: attention queue (open + highly unsatisfied, keyboard buttons) beside the worklist; case file with timeline |
| 3 Recurring | Issue intelligence: issue map (busiest-week share × dissatisfied share, flag thresholds as guides), click to inspect |
| 4 Trends | Signal timeline: instrument strip, drag-to-zoom timeline, anomaly cards |
| 5 Explorer | Case investigation: list beside a case file with a real-timestamp timeline |
| 6 Analyse | Analysis console: the core enters its analysis state during real scoring and shows the analysed mix |
| 7 Research | Research intelligence: method sheet, Wilson-interval brand ranking, model agreement matrix |
| 8 Evaluation | Validation protocol: status steps, batch composition (268 / 182 / 50 pilot) |
| 9 About | Product architecture: interactive local/public diagram with the privacy boundary |

Measured locally (Chrome 158, Intel UHD integrated graphics, ANGLE/D3D11):
- **Sentinel Core:** 60 fps at about 0.6 ms of work per frame (Overview); 0 fps when scrolled off-screen; about 51–55 fps on Analyse.
- **Memory:** about 33 MB page JS heap; Streamlit server about 263 MB.
- **Smoke test:** first load 4.4 s; page switches 1.2–2.5 s, except Recurring issues at 7.8 s on its first visit (TF-IDF clustering; cached afterwards) and Analyse at 4.3 s (it includes running an analysis).
- **Verification:** 9 pages × light / dark / 390 px mobile with 0 exceptions, 0 overflow, the correct theme, 0 external requests and 0 console errors; the smoke test passes fully.
