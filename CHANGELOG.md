# Project BW Morph — Change Log

All notable changes, architectural milestones, and fixes for Project BW Morph are documented in this file.

---

## [2026-12-11] Compact Flow Diagram Sizing & Clip-Free Edge Turnarounds
- **What Changed**:
  - Compacted `_build_flow_svg()` card/grid proportions (`192x72` cards, `260px` column step, `88px` row step) and constrained rendered dimensions (`max-width:900px; max-height:295px; preserveAspectRatio="xMidYMid meet"`) in `api/routers/graph.py` and `dashboard/app.py` so the full multi-tier diagram displays compactly alongside `Selected Node` and `Node Column Schema` in a single viewport.
  - Increased horizontal SVG canvas margin (`pad_x=46`) and tightened cross-row cubic Bézier turnaround offsets (`out_x = sx + 12`, `in_x = tx - 12`, curve handles `+-16`) so cross-band curves stay 100% inside the canvas with zero left/right clipping.
- **Verification**:
  - `python -m py_compile dashboard/app.py api/routers/graph.py` + AST direct-import check (`DIRECT_ENGINE_IMPORTS: []`): passed.
  - `python -m pytest tests/ -v -p no:cacheprovider`: `50 passed in 24.04s`.
  - Offline/local Playwright E2E suite (10 `.spec.ts` files): `15 passed (45.3s)` + visual screenshot verification via `v2_page3_step1.png`.

## [2026-12-11] Non-Scroll Wrapped Flow Layout & Collision-Free Arrow/Label Routing
- **What Changed**:
  - Updated `_build_flow_svg()` in `api/routers/graph.py` and `dashboard/app.py` to wrap pipelines with >= 5 tiers (`cols_per_row = (total_tiers + 1) // 2`) into 2 clean horizontal bands fitting `width:100%` of the card with zero horizontal scrollbar (`overflow-x:hidden`).
  - Added multi-edge port spreading (`14px` spacing), overhead detour lanes above intermediate boxes for skip-tier connections, open inter-band corridor curves between Band 0 and Band 1, and collision-avoidance bounding-box nudging (`occupied_rects`) so arrow curves and `SOURCE`/`DATA_FLOW` labels never hide behind node cards or overlap each other.
  - Added `.bw-flow-wrap` non-overflow assertion (`scrollWidth <= clientWidth + 2`) in `clean_code/playwright/test_phase13_ms_one_ui_e2e.spec.ts`.
- **Verification**:
  - `python -m py_compile dashboard/app.py api/routers/graph.py` + AST direct-import check (`DIRECT_ENGINE_IMPORTS: []`): passed.
  - `python -m pytest tests/ -v -p no:cacheprovider`: `50 passed in 12.92s`.
  - Offline/local Playwright E2E suite (10 `.spec.ts` files): `15 passed (1.1m)` + visual screenshot verification (`TEST_PHASE7`/`TEST_PHASE8` live-SAP specs excluded).

## [2026-12-11] Removed Importer Expander From Page 2 (`Sync, Explore & Export with Ease`)
- **What Changed**:
  - Removed the `Portable .zip, BWMT XML Importer & Eclipse HANA Dump SQL` expander (`Upload .zip package`, `InfoArea Filter (Dump SQL)`, `Generate Dump SQL`, `Paste BWMT XML`, `Import BWMT XML`) from `render_object_selection_page` in `dashboard/app.py` to keep Page 2 clean and focused.
  - Added `toHaveCount(0)` assertion in `clean_code/playwright/test_phase13_ms_one_ui_e2e.spec.ts`.
- **Verification**:
  - `python -m py_compile dashboard/app.py` + AST direct-import check (`DIRECT_ENGINE_IMPORTS: []`): passed.
  - `python -m pytest tests/ -v -p no:cacheprovider`: `50 passed in 13.99s`.
  - Offline/local Playwright E2E suite (10 `.spec.ts` files): `15 passed (49.3s)` + `v2_page2_1366x768.png` visual verification (`TEST_PHASE7`/`TEST_PHASE8` live-SAP specs excluded).

## [2026-12-11] Extended Full-Scale Interactive Flow SVG (`228x86` Cards, 1:1 Horizontal Scroll)
- **What Changed**:
  - Updated `_build_flow_svg()` in both `api/routers/graph.py` and `dashboard/app.py` to render full-scale, non-shrinking SVGs (`width:{width}px; min-width:{width}px` instead of `width:100%` downscaling), larger `228x86` node cards with `14px` bold titles, `11px` subtitles, `10px` badges, `#0A6CFF` connectors, and `296x108` tier spacing.
  - Increased `.bw-flow-wrap` container height (`max-height: 420px; min-height: 210px; padding: 14px`) in `dashboard/app.py` so multi-branch flows and labels stay crisp and easy to read.
- **Verification**:
  - `python -m py_compile dashboard/app.py api/routers/graph.py` + AST direct-import check (`DIRECT_ENGINE_IMPORTS: []`): passed.
  - `python -m pytest tests/ -v -p no:cacheprovider`: `50 passed in 16.82s`.
  - Offline/local Playwright E2E suite (10 `.spec.ts` files): `15 passed (1.1m)` + visual Step 1 screenshot verification (`TEST_PHASE7`/`TEST_PHASE8` live-SAP specs excluded).

## [2026-12-11] Aligned Field Table Columns & Crisp Disabled Button Contrast (`✓ Final Step`)
- **What Changed**:
  - Updated `_render_blue_tick_field_table()` in `dashboard/app.py` to render sticky 5-column headers (`Include`, `BW Field`, `Datasphere Column`, `Business Label`, `Type & Key`) using the exact same `st.columns([0.55, 1.05, 1.4, 1.45, 0.95])` proportions as the data rows, with crisp horizontal row dividers (`#DCE8FA`), vertical column dividers (`#E2ECF9`), hover tint (`#F4F8FF`), and centered blue checkboxes.
  - Fixed disabled button contrast (`div.stButton > button:disabled *` had inherited `#FFFFFF` from `kind="primary" p`), scoping primary white text with `:not(:disabled)`, rendering **`✓ Final Step`** as `secondary` when `cur >= len(stages)`, and setting `#E2E8F0` fill / `#334155` dark slate text / `#CBD5E1` border on disabled buttons.
  - Added automated Playwright assertions in `clean_code/playwright/test_phase13_ms_one_ui_e2e.spec.ts` verifying column header x-alignment (`<= 25px`) and `✓ Final Step` text color (`rgb(51, 65, 85)`).
- **Verification**:
  - `python -m py_compile dashboard/app.py` + AST direct-import check (`DIRECT_ENGINE_IMPORTS: []`): passed.
  - `python -m pytest tests/ -v -p no:cacheprovider`: `50 passed in 18.24s`.
  - Offline/local Playwright E2E suite (10 `.spec.ts` files): `15 passed (1.3m)` + visual screenshot inspection (`TEST_PHASE7`/`TEST_PHASE8` live-SAP specs excluded).

## [2026-12-11] Landing Next Button Spacing, Anchor Cleanup & Uniform Button Gaps Across All Pages
- **What Changed**:
  - Added clean breathing room (`margin-top: clamp(1.25rem, 3.2vh, 2rem)`) above **`Next: Select BW Objects →`** and wider spacing (`gap: clamp(0.85rem, 2vh, 1.35rem)`) on Page 1, plus hid Streamlit's stray auto-injected H1 anchor link (`[data-testid="stHeaderActionElements"], .bw-landing-h1 a`).
  - Standardized button spacing and touch ergonomics across Pages 1–3 (`[data-testid="stHorizontalBlock"]` gap `clamp(0.65rem, 1.25vw, 1rem)`, button `min-height: 2.65rem`, `padding: 0.48rem 0.95rem`, `border-radius: 9px`), widened Page 3 fluid container to `min(94vw, 80rem)` so stepper buttons display clearly without collision, and removed a duplicate `stVerticalBlockBorderWrapper` CSS rule.
  - Added `ctaGap >= 20px` check in `clean_code/playwright/test_phase13_ms_one_ui_e2e.spec.ts`.
- **Verification**:
  - `python -m py_compile dashboard/app.py` + AST direct-import check (`DIRECT_ENGINE_IMPORTS: []`): passed.
  - `python -m pytest tests/ -v -p no:cacheprovider`: `50 passed in 21.68s`.
  - Offline/local Playwright E2E suite (10 `.spec.ts` files): `15 passed (1.3m)` + visual screenshot inspection (`TEST_PHASE7`/`TEST_PHASE8` live-SAP specs excluded).

## [2026-12-11] 100% Adaptive Screen Sizing, `O(V+E)` Graph Complexity & Backend Throughput Optimization
- **What Changed**:
  - **100% Adjustable Responsive Frontend (`dashboard/app.py`, `DESIGN.md`)**:
    - Converted Page 2 (`min(95vw, 82rem)`) and Page 3 (`min(95vw, 76rem)`) to fluid `vw`/`rem`/`clamp()` containers with responsive `@media (max-width: 48rem)` column stacking and adaptive table heights (`clamp(8.5rem, 24vh, 17rem)`).
    - Moved **`Next: Migration Pipeline →`** into the top bar alongside **`← Back`** and **`Sync, Explore & Export with Ease`** and tightened vertical spacing so `Filter by BW Object Type`, `Search`, `Select BW Object`, and `Next` stay completely visible above the fold on `1366x768` at 100% zoom with zero clipping.
    - Deferred `/health` checks off Page 1 (`render_landing_page`) so the initial landing screen opens instantaneously.
  - **Time Complexity, Caching & Load-Balancer Readiness (`repository/db_manager.py`, `api/routers/repository.py`, `api/routers/graph.py`, `api/routers/health.py`, `api/main.py`)**:
    - Eliminated `O(S * V^2)` inner scans in `get_bw_explorer_tree` and `resolve_top_down_scope` via one-pass `trfn_by_target`/`trfn_by_source` maps (`O(V+E)`) and `collections.deque.popleft()`.
    - Added thread-safe SQLite WAL mode + mutation-versioned caches on `get_all_objects()`, `get_all_dependencies()`, `get_stats()`, `/explorer-tree`, and `/graph/scope/{tech_name}`.
    - Added `GZipMiddleware(minimum_size=500)`, ASGI `lifespan` cache warm-up, and `10s` TTL TCP probe caching in `api/routers/health.py` (while keeping `keepalive_enabled` dynamically live).
- **Verification**:
  - `python -m py_compile` across all modified `.py` files + AST direct-import check (`DIRECT_ENGINE_IMPORTS: []`): passed.
  - `python -m pytest tests/ -v -p no:cacheprovider`: `50 passed in 22.70s`.
  - Offline/local Playwright E2E suite (10 `.spec.ts` files): `15 passed (1.2m)` including `1366x768` above-the-fold and `390x844` mobile overflow checks (`TEST_PHASE7`/`TEST_PHASE8` live-SAP specs excluded).

## [2026-12-10] Fast Cached Page 2 (`Sync, Explore & Export with Ease`), Sidebar Removal & Top-Left `← Back` Navigation
- **What Changed**:
  - **Performance Fixes (`dashboard/app.py`)**:
    - Replaced per-call `requests.get`/`post` with a shared `@st.cache_resource` `requests.Session()` (`_http_session`).
    - Added `@st.cache_data(ttl=25)` on `/health`, `/repository/stats`, `/repository/explorer-tree`, and `/graph/scope/{tech_name}` (`cached_health`, `cached_repo_stats`, `cached_explorer_tree`, `cached_graph_scope`) with `st.cache_data.clear()` on SAP sync, Keep-Alive toggle, and `.zip`/BWMT XML import.
    - Removed eager synchronous `/generate/export-package` `.zip` packaging (`0.755s+` blocking call) from Page 2 initialization and filter switches; `.zip` generation now triggers lazily on click.
  - **Sidebar Removal & Top-Left `← Back` Navigation**:
    - Removed `render_sidebar(...)` and hid `[data-testid="stSidebar"]` across all pages; hid `header[data-testid="stHeader"]` globally so the transparent header bar no longer intercepts top-left clicks.
    - Added top-left **`← Back`** buttons on Page 2 (`→ landing`) and Page 3 (`→ select`) alongside **`Next: Migration Pipeline →`**.
  - **Page 2 Redesign (`Sync, Explore & Export with Ease`)**:
    - Built the centered `max-width: 64rem` layout matching the mockup: **`Sync, Explore & Export with Ease`** title, 4-column sync bar (`Sync Live SAP Metadata`, `Include 2C* Standard S/4 Queries`, `Keep-Alive: ON / Enable Keep-Alive`, lazy `Export Scenario .zip`), `#EBF3FF` workspace status banner, collapsible `Portable .zip, BWMT XML Importer & Eclipse HANA Dump SQL` expander, fast BW Object selector/table, and bottom SAP blue curved wave SVG.
  - Updated `DESIGN.md` and `test_phase9`/`test_phase10`/`test_phase11`/`test_phase12`/`test_phase13` specs to test the new flow without sidebar assertions.
- **Verification**:
  - `python -m py_compile dashboard/app.py` + AST direct-import check (`DIRECT_ENGINE_IMPORTS: []`): passed.
  - `python -m pytest tests/ -v -p no:cacheprovider`: `50 passed in 17.87s`.
  - Offline/local Playwright E2E suite (10 `.spec.ts` files): `15 passed (34.7s)` + visual screenshot verification (`TEST_PHASE7`/`TEST_PHASE8` live-SAP specs excluded).

## [2026-12-10] Minimal Responsive Single-Screen Landing Page (`BW Morph`)
- **What Changed**:
  - Replaced Page 1 (`render_landing_page` & `landing_css` in `dashboard/app.py`) with a focused, minimal, single-screen entry point centered horizontally and vertically (`min-height: 100dvh`, `max-width: min(45rem, 100%)`, `#F5F8FF` with subtle blue glow) using relative CSS units (`rem`, `%`, `vw`/`dvh`, `clamp()`) and semantic HTML (`<main>`, one `<h1>`, one `<p>`, and native primary `<button>`).
  - Removed landing tabs, architecture flow SVG, wave SVG, pills, 2-column grid, and duplicate top-bar title on Page 1 so only **`BW Morph`**, **`Migrate SAP BW to SAP Datasphere with zero data movement.`**, **`BW Morph reads your BW metadata read-only and builds a ready-to-import Datasphere package.`**, and **`Next: Select BW Objects →`** (`#0B3C9E -> #0A6CFF`, `min-height: 3.25rem`, `border-radius: 0.75rem`, full-width below `37.5rem`, hover/active/focus-visible states, `prefers-reduced-motion` support) are visible.
  - Updated `DESIGN.md` and `test_phase9`/`test_phase10`/`test_phase13` specs to assert semantic HTML, exact palette/dimensions, zero scrollbars across `75%`–`110%` zoom & `1366x768`, and responsive mobile/desktop layout.
- **Verification**:
  - `python -m py_compile dashboard/app.py` + AST direct-import check (`DIRECT_ENGINE_IMPORTS: []`): passed.
  - `python -m pytest tests/ -v -p no:cacheprovider`: `50 passed in 18.38s`.
  - Offline/local Playwright E2E suite (10 `.spec.ts` files): `15 passed (52.1s)` + multi-viewport screenshot review (`TEST_PHASE7`/`TEST_PHASE8` live-SAP specs excluded).

## [2026-12-10] Clean Title-Only Header, Upper Landing Tabs & Single Next CTA
- **What Changed**:
  - **Title-Only Shell Header**: Removed the top-right 3 navigation option buttons (`1. Overview`, `2. Select Objects`, `3. Migration Pipeline`) from the header bar in `dashboard/app.py` (leaving Page 2–3 navigation in the Left Sidebar `BW Morph Navigation`).
  - **Upper Landing Tabs & Single CTA**: Restructured `render_landing_page` into 3 upper informational tabs (`What is BW Morph`, `Walkthrough & Video`, `What Gets Migrated`) directly beneath `BW Morph Migration Suite`, showcasing the SAP Blue hero + architecture SVG + single primary **`Next: Select BW Objects →`** button (removing the secondary `Open Migration Pipeline` button and extra below-the-fold cards). Updated `DESIGN.md` and `test_phase10`/`test_phase12`/`test_phase13` specs to match.
- **Verification**:
  - `python -m py_compile dashboard/app.py` + AST direct-import check (`DIRECT_ENGINE_IMPORTS: []`): passed.
  - `python -m pytest tests/ -v -p no:cacheprovider`: `50 passed in 30.78s`.
  - Offline/local Playwright E2E suite (10 `.spec.ts` files): `15 passed (1.6m)` + visual screenshot verification (`TEST_PHASE7`/`TEST_PHASE8` live-SAP specs excluded).

## [2026-12-10] Vibrant SAP Blue Light-Mode Overhaul, Decluttered Page 3 & Blue Tick Field Tables
- **What Changed**:
  - **Clean Big-Title Shell & Vibrant SAP Blue Light-Mode Palette**: Updated `.streamlit/config.toml`, `DESIGN.md`, and `dashboard/app.py` to `#F4F8FF` icy-azure canvas, `#E6F0FF` sidebar/tints, `#0066FF` primary accent, `#D3F5E0` mint pass badges, and `#003E9C -> #0066FF -> #2589FF` Page 1 hero banner with `_build_landing_wave_svg()` and white 3-column `"Sync, Explore & Export with Ease"` showcase. Simplified the top bar to show only the large `BW Morph Migration Suite` title + 3-page navigation (`1. Overview`, `2. Select Objects`, `3. Migration Pipeline`).
  - **Constrained & Decluttered Page 3 Pipeline (`max-width: 1060px`)**:
    - Step 1 (`BW Explorer & Flow`): Removed `Connected Scenario (...)` summary banner and `Inspect Flow Node / Join / Table` selectbox so the interactive SVG diagram and selected node details display directly.
    - Step 2 (`Base Storage Layer`): Renamed heading to `Base Storage Layer`; removed `Datasphere Local Table Name`, `Business Label`, `Include *1 Inbound (#STAGING)`, and `Include *3 Change Log Audit` inputs (preserving override defaults silently in `unif_adso_overrides`) while keeping the object header + right-aligned `BW Tier / Physical Table / Export` `.ms-table`.
    - Step 3 (`Views (#CUBE)`): Removed `Target Datasphere Space Namespace` input (`space_name = ""`).
    - Step 2 & Step 3 Field Tables (`_render_blue_tick_field_table()`): Replaced gray/black `st.data_editor` canvas ticks with native `[data-testid="stCheckbox"]` rows styled in bright SAP Blue (`#0066FF` fill, white SVG checkmark) plus `Select All` and `Deselect Non-Keys` quick actions.
    - Step 4 (`BEx Analytic Model`): Removed `OLAP Readiness` scorecard box, API compatibility call in the UI view, and `Auto-Converted` table; kept Name/Label, `Measures & CKF/RKF`, `Drilldown Rows`, and `Variables & Filters`.
- **Verification**:
  - `python -m py_compile dashboard/app.py` + AST direct-import check (`DIRECT_ENGINE_IMPORTS: []`): passed.
  - `python -m pytest tests/ -v -p no:cacheprovider`: `50 passed in 20.99s`.
  - Offline/local Playwright E2E suite (10 `.spec.ts` suites): `15 passed (51.6s)`, plus visual screenshot inspection across Pages 1–3 (`TEST_PHASE7`/`TEST_PHASE8` live-SAP specs excluded).

## [2026-12-10] 3-Page Light-Mode Frontend Redesign (`Landing -> Sidebar Selection -> Full-Width Pipeline`)
- **Problem**: The previous single-screen layout crammed the Explorer sidebar, SAP sync/import/keep-alive controls, and 5-step pipeline onto one screen, while ~1,080 lines of unreachable legacy studio code (`dashboard/app.py:1133-2212`) remained in the file.
- **Changed**:
  - [.streamlit/config.toml](file:///C:/Users/Varad/Documents/GitHub/BWHANA-2-datasphere/.streamlit/config.toml), [DESIGN.md](file:///C:/Users/Varad/Documents/GitHub/BWHANA-2-datasphere/DESIGN.md), [PRODUCT.md](file:///C:/Users/Varad/Documents/GitHub/BWHANA-2-datasphere/PRODUCT.md): Locked Light Mode (`base = "light"`) using the approved template palette (`#F5F8FE` canvas, `#FFFFFF` elevated surfaces, `#DCEBFD` sidebar/tints, `#378AFD` primary actions, `#D3F5E0` semantic pass/ready pills) and documented the 3-page navigation flow.
  - [dashboard/app.py](file:///C:/Users/Varad/Documents/GitHub/BWHANA-2-datasphere/dashboard/app.py): Removed ~1,080 lines of unreachable legacy studio code; implemented a 3-page layout (`1. Overview` Persuade Landing Page with video/SVG walkthrough and primary CTAs, `2. Select Objects` with `#DCEBFD` left sidebar for navigation + collapsed SAP Sync/Package Import tools, and `3. Migration Pipeline` full-width 5-step workspace with `← Change BW Object` navigation); rendered `render_sidebar()` after page state updates so active object state stays synchronized. Zero direct engine imports preserved.
  - [clean_code/playwright/](file:///C:/Users/Varad/Documents/GitHub/BWHANA-2-datasphere/clean_code/playwright) (`test_phase9_offline_workspace.spec.ts`, `test_phase10_csn_v2_flow_ui.spec.ts`, `test_phase11_unified_explorer_e2e.spec.ts`, `test_phase12_lineage_scorecard_e2e.spec.ts`, `test_phase13_ms_one_ui_e2e.spec.ts`): Updated UI E2E flows and palette assertions (`rgb(245, 248, 254)`, `rgb(55, 138, 253)`, `rgb(220, 235, 253)`) for the 3-page flow.
- **Verification**:
  - `python -m py_compile dashboard/app.py` + AST import isolation check (`DIRECT_ENGINE_IMPORTS: []`).
  - `python -m pytest tests/ -v -p no:cacheprovider`: `50 passed in 17.88s`.
  - Playwright headless E2E (10 offline/local specs: Phases 1, 3–6, 9–13): `15 passed (46.3s)` against live Uvicorn (`8001`) + Streamlit (`8501`).
  - Visual screenshot verification at `1440×900` (Landing, Object Selection + Sidebar, Pipeline Step 1 & Step 5) and `390×844` (Landing Mobile).
- **SAP/CSN impact**: No — backend FastAPI endpoints, SAP read-only connectors, and CSN v2.0 generators untouched.
- **UX impact**: Yes — clean 3-page Light-Mode flow eliminating crowding and dead UI controls.

## [2026-12-08] Universal `MAIN_VIEW_<OBJECT>` End-to-End Lineage View Across All BW Types
- **Problem**: Because SAP Datasphere Local Tables (`InfoObjects`, `DataSources`, `InfoSources`, `ADSOs`) do not carry inbound `SELECT` links in CSN, no single searchable View exposed the complete multi-hop BW pipeline in Datasphere Impact and Lineage Analysis.
- **Changed**:
  - [generators/base_generator.py](file:///C:/Users/Varad/Documents/GitHub/BWHANA-2-datasphere/generators/base_generator.py): Added `build_main_lineage_view()` and `attach_main_lineage_view()` emitting `MAIN_VIEW_<ROOT>` (`kind: "entity"`, `@Analytics.dataCategory: "#CUBE"`) with a primary data branch and `WHERE 1 = 0` `UNION ALL` lineage branches for every other entity (excluding `analyticModel`), enforcing strict UNION ALL CSN type parity and typed `CAST(NULL AS ...)` padding.
  - [api/routers/generate.py](file:///C:/Users/Varad/Documents/GitHub/BWHANA-2-datasphere/api/routers/generate.py), [generators/bundle_exporter.py](file:///C:/Users/Varad/Documents/GitHub/BWHANA-2-datasphere/generators/bundle_exporter.py), & [extractors/package_archive.py](file:///C:/Users/Varad/Documents/GitHub/BWHANA-2-datasphere/extractors/package_archive.py): Wired `MAIN_VIEW_<OBJECT>` across scenario bundles (`include_main_view: true`), `/object/{tech_name}`, non-strict-mirror flow compilers, `datasphere_master_bundle.csn.json` (`MAIN_VIEW_DATASPHERE_MASTER`), and `.zip` CSN exports.
  - [dashboard/app.py](file:///C:/Users/Varad/Documents/GitHub/BWHANA-2-datasphere/dashboard/app.py): Updated Step 5 Datasphere import caption to display exact `MAIN_VIEW_<OBJECT>` search guidance.
  - [tests/test_bw_explorer_and_unified_pipeline.py](file:///C:/Users/Varad/Documents/GitHub/BWHANA-2-datasphere/tests/test_bw_explorer_and_unified_pipeline.py) & [clean_code/playwright/test_phase11_unified_explorer_e2e.spec.ts](file:///C:/Users/Varad/Documents/GitHub/BWHANA-2-datasphere/clean_code/playwright/test_phase11_unified_explorer_e2e.spec.ts): Verified `MAIN_VIEW_*` across InfoObject, DataSource, InfoSource, Transformation, ADSO, CompositeProvider, BEx Query, Master Bundle, and simulated new SAP pull (`ZNEW_COLLIDE`).
- **Verification**:
  - `python -m pytest tests/ -v -p no:cacheprovider`: `50 passed in 29.51s`.
  - Live repository audit across 33 scenarios (`BEX_QUERY`, `COMPOSITE_PROVIDER`, `ADSO`, `TRANSFORMATION`, `DATASOURCE`, `INFOSOURCE`, `INFOOBJECT`): `AUDITED= 33 FAILS= []` (`MAIN_VIEW_ZAIS_EKPO` with 11 entities, 10 branches).
  - Playwright E2E (Phases 9–13: `test_phase9`–`test_phase13`): `9 passed (1.3m)`.

## [2026-12-08] Numeric Precision/Scale Harmonization & Option B Override Merging
- **Problem**: `ZAIS_ZEKPO` and `ZBW_EKPO` (`fields` with `MENGE`/`KTMNG` `DEC/QUAN(7,2)`) overwrote `ZAIS_EKPO`'s `(8,3)` during Transformation/ADSO resolution, causing SAP Datasphere to block import (`Decimal(8,3)` cannot be modified to `Decimal(7,2)`), and `ZBW_EKPO` missed `AEDAT: DATS(8)` from `datasource_schema`.
- **Changed**:
  - [generators/base_generator.py](file:///C:/Users/Varad/Documents/GitHub/BWHANA-2-datasphere/generators/base_generator.py): Added `merge_field_spec()` to preserve max numeric `DEC`/`CURR`/`QUAN` precision/scale across pipeline layers while honoring explicit Option B string length overrides (`prefer_candidate=True`).
  - [generators/t6_transformation.py](file:///C:/Users/Varad/Documents/GitHub/BWHANA-2-datasphere/generators/t6_transformation.py) & [generators/t7_adso.py](file:///C:/Users/Varad/Documents/GitHub/BWHANA-2-datasphere/generators/t7_adso.py): Used `merge_field_spec()` across `_collect_downstream_field_specs()`, `resolve_staging_fields()`, `_normalize_fields()`, and `convert_adso()`, and enriched missing `fields` (`AEDAT` → `cds.Date`) from `datasource_schema`.
  - [tests/test_bw_explorer_and_unified_pipeline.py](file:///C:/Users/Varad/Documents/GitHub/BWHANA-2-datasphere/tests/test_bw_explorer_and_unified_pipeline.py) & [clean_code/playwright/test_phase11_unified_explorer_e2e.spec.ts](file:///C:/Users/Varad/Documents/GitHub/BWHANA-2-datasphere/clean_code/playwright/test_phase11_unified_explorer_e2e.spec.ts): Added `(8,3)` precision & `AEDAT` `cds.Date` assertions.
- **Verification**:
  - Live `ZAIS_EKPO` (`10 entities`): `ZAIS_ZEKPO`, `ZBW_EKPO`, `ZBW_EKPO1`, `ZAIS_EKPO`, and all Transformation views emit `MENGE=(8,3)` and `KTMNG=(8,3)` (`valid=True`).
  - `python -m pytest tests/ -v -p no:cacheprovider`: `50 passed in 25.73s`.
  - `npx playwright test test_phase11_unified_explorer_e2e.spec.ts`: `2 passed (26.3s)`.

## [2026-12-08] System-Wide CSN Integrity, Colliding ADSO/DataSource Fix & Live Pull Hardening
- **Problem**: `ZAIS_EKPO_scenario_bundle.csn.json` failed SAP Datasphere import (`V_ZBW_EKPO_TO_ZAIS_EKPO` missing `ZBW_EKPO#EBELN..EBELP`) because `ZBW_EKPO` collided as an ADSO/DataSource with empty `fields`/`keys` and `mapped_config.fields: []`, `ADSODataMigrator._normalize_fields()` ignored `datasource_schema` and Transformation lineage, `map_bw_datatype_to_csn()` lacked `INT1`, `t0_bw_scanner.py` dropped HANA `fields`/`keys` on collided objects, and `validate_generated_artifact()` skipped empty entities (`elements == {}`).
- **Changed**:
  - [generators/base_generator.py](file:///C:/Users/Varad/Documents/GitHub/BWHANA-2-datasphere/generators/base_generator.py): Added `INT1`/`INTEGER` → `cds.Integer`, `SSTRING` → `cds.String`, `ensure_primary_key_fields()`, and `collect_connected_key_names()`.
  - [generators/t7_adso.py](file:///C:/Users/Varad/Documents/GitHub/BWHANA-2-datasphere/generators/t7_adso.py): Updated `_normalize_fields()` & `convert_adso()` to fall back to `datasource_schema`, union mapped Transformation fields, infer keys from connected ADSOs/InfoObjects or first non-measure scalar, and ignore empty `mapped_config.fields: []`.
  - [generators/t6_transformation.py](file:///C:/Users/Varad/Documents/GitHub/BWHANA-2-datasphere/generators/t6_transformation.py): Guarded `FORMULA`/`DIRECT` CQN projections against missing source entity columns and reused shared key inference in `resolve_staging_fields()`.
  - [generators/t8_composite_provider.py](file:///C:/Users/Varad/Documents/GitHub/BWHANA-2-datasphere/generators/t8_composite_provider.py) & [generators/t9_analytic_model.py](file:///C:/Users/Varad/Documents/GitHub/BWHANA-2-datasphere/generators/t9_analytic_model.py): Propagated `adso_tech_name`, `resolve_staging_fields()`, and `datasource_schema` across PartProvider/InfoProvider resolvers.
  - [extractors/t0_bw_scanner.py](file:///C:/Users/Varad/Documents/GitHub/BWHANA-2-datasphere/extractors/t0_bw_scanner.py) & [extractors/bw_dict_parser.py](file:///C:/Users/Varad/Documents/GitHub/BWHANA-2-datasphere/extractors/bw_dict_parser.py): Preserved HANA `fields`, `keys`, `adso_type`, and `physical_tables` on ADSO/DataSource collisions and reconstructed `RSOADSO` rows even when `XML_UI` is blank.
  - [api/routers/graph.py](file:///C:/Users/Varad/Documents/GitHub/BWHANA-2-datasphere/api/routers/graph.py) & [api/routers/generate.py](file:///C:/Users/Varad/Documents/GitHub/BWHANA-2-datasphere/api/routers/generate.py): Included `datasource_schema` in `resolve_top_down_scope()` and hardened `validate_generated_artifact()` to reject empty entities (`elements == {}`), keyless `_CHANGELOG`/`#STAGING` entities, and empty Analytic Model sources.
  - [tests/test_bw_explorer_and_unified_pipeline.py](file:///C:/Users/Varad/Documents/GitHub/BWHANA-2-datasphere/tests/test_bw_explorer_and_unified_pipeline.py) & [clean_code/playwright/test_phase11_unified_explorer_e2e.spec.ts](file:///C:/Users/Varad/Documents/GitHub/BWHANA-2-datasphere/clean_code/playwright/test_phase11_unified_explorer_e2e.spec.ts): Added regression tests for `ZBW_EKPO`/`ZAIS_EKPO`, `INT1`, empty `XML_UI` pulls, empty-entity gate rejection, and Step 5 UI verification.
- **Verification**:
  - `python -m pytest tests/ -v -p no:cacheprovider`: `50 passed in 21.58s`.
  - Live repository audit (`POST /api/v1/generate/scenario/bundle` across all 31 ADSOs, CPs, Queries, Transformations, DataSources, InfoSources): `TOTAL_OK= 31, FAILS= []` (`ZAIS_EKPO`, `ZBW_EKPO`, `TR_ZBW_EKPO_ZAIS_EKPO` all `valid: true`).
  - Playwright E2E (10 offline/local specs): `13 passed` (Phase 3, 5, 6, 8 API, 9, 10, 11 incl. `ZAIS_EKPO` Step 5, 12, 13); 2 legacy live-S21 UI checks (`test_phase7_dashboard.spec.ts`, `test_phase8_hybrid_package.spec.ts:82`) failed awaiting live S21 UI banners.
- **SAP/CSN impact**: Yes — fixes Path 1/3/4/5/6 CSN v2.0 bundle integrity for existing and newly synced BW objects.
- **UX impact**: Step 5 for `ZAIS_EKPO` and `ZBW_EKPO` now shows `All Pre-Import Gates PASSED` and exports a Datasphere-ready `.csn.json` / `.zip`.

## [2026-12-07] SAP BTP Cloud Foundry Deployment (`eu30` / `dev` Space, 256M)
- **Problem**: `generators/bundle_exporter.py` omitted `Optional` from `from typing import ...` (masked locally by Python 3.14 deferred annotations, causing `NameError` on CF Python 3.12.16), and no CF deployment manifest/ignore/runtime files existed.
- **Changed**:
  - [generators/bundle_exporter.py](file:///C:/Users/Varad/Documents/GitHub/BWHANA-2-datasphere/generators/bundle_exporter.py): Added `Optional` to `from typing import Any, Dict, List, Optional`.
  - [manifest.yml](file:///C:/Users/Varad/Documents/GitHub/BWHANA-2-datasphere/manifest.yml): Deployed decoupled two-app topology at `256M` each (`bw-morph-api` on `bw-morph-api.cfapps.eu30.hana.ondemand.com` with `SAP_READ_ONLY="true"`, and `bw-morph-ui` on `bw-morph.cfapps.eu30.hana.ondemand.com` wired via `BW_MORPH_API_URL`).
  - [.cfignore](file:///C:/Users/Varad/Documents/GitHub/BWHANA-2-datasphere/.cfignore) & [runtime.txt](file:///C:/Users/Varad/Documents/GitHub/BWHANA-2-datasphere/runtime.txt): Excluded `.env*`, `.git/`, `.agents/`, `clean_code/`, `tests/`, and `docs/`; pinned `python-3.12.x`.
- **Tests / Verification**:
  - `python -m pytest tests/test_bundle_exporter.py -v -p no:cacheprovider` → `2 passed in 1.83s`.
  - Live BTP checks: `GET https://bw-morph-api.cfapps.eu30.hana.ondemand.com/api/v1/health` (`status: ok`, `db_connected: True`, `sap_read_only: True`), `GET /api/v1/repository/stats` (`total_objects: 101`), `GET https://bw-morph.cfapps.eu30.hana.ondemand.com/` → HTTP `200`.
- **SAP/CSN impact**: No — strictly read-only posture preserved; BTP runs on cached `metadata_repo.db` (`101` objects).
- **UX impact**: No layout change; dashboard served over HTTPS on BTP.
- **Known risk/follow-up**: CF container disk is ephemeral across restarts; `cflinuxfs4` stack is deprecated (May 2027) and can be migrated to `cflinuxfs5`; private LAN SAP S21 (`192.168.1.55`) requires Cloud Connector for live BTP extraction.

## [2026-12-04] Customer Presentation Expanded to 10 Slides with Live SAP Datasphere (`AIS_INBOUND`) Proof
- **Live Datasphere Screenshots Embedded (`C:\Users\Varad\Downloads\BW_Morph_Customer_Overview Updated.pptx`, `docs/BW_Morph_Customer_Overview_Updated.pptx`)**:
  - Restored clean unique slide XML structure (`slide1.xml`–`slide10.xml`, `0` duplicate entries) preserving all 4 original overview slides + closing *Contact Us* slide with Abhiyanta India Solutions branding.
  - Added cropped, taskbar-free live SAP Datasphere (`AIS_INBOUND`) screenshots into **Slide 8** (`ZBW_Q001` Impact & Lineage Analysis + Purchase Query SQL & Model Properties alongside BW Morph Step 5 output) and **Slide 9** (`Select Objects to Import` CSN dialog, `ZCP_EKPO` CompositeProvider view, and `EKPO_ITEM -> V_EKPO_ITEM_TO_ZINFO_EKPO` ETL lineage).

## [2026-12-04] Native `kind: "analyticModel"` (`_AM`) Embedded Inside Unified CSN Bundle
- **Unified Single-File CSN Bundle (`generators/t9_analytic_model.py`, `dashboard/app.py`)**:
  - Updated `AnalyticModelMigrator.convert_query()` to embed `{entity_name}_AM` (or `{entity_name}_MODEL` if already suffixed `_AM`) with `"kind": "analyticModel"` and self-contained `source.ref` directly inside the unified `csn.definitions` bundle alongside Dimensions, ADSO Local Tables, Transformation SQL Views, CompositeProvider `#CUBE` views, and `#CUBE` Fact views (while retaining standalone `analytic_model_cli_csn`).
  - Updated Step 5 import guidance caption in `dashboard/app.py` to reflect single-CSN inclusion of Tables, `#CUBE` Views, and Analytic Models (`_AM`).
- **Verification**:
  - Updated `tests/test_lineage_olap_and_language_gate.py` (`ZQ_PO_ANALYSIS_AM`) and `clean_code/playwright/test_phase11_unified_explorer_e2e.spec.ts` (`ZBW_Q001_AM`).
  - `python -m pytest tests/ -v -p no:cacheprovider` → `49 passed in 17.07s`.
  - 10 offline/local Playwright specs (excluding 3 live-SAP-scan specs) → `15 passed (51.9s)`.

## [2026-12-04] MS-One Faint-Blue & White Enterprise Frontend Overhaul (Phases 1–5)
- **Clean Shell Bar & Updated Presentation Deck (`dashboard/app.py`, `docs/BW_Morph_Customer_Overview_Updated.pptx`)**:
  - Removed the top-right shell status pills (`Offline Workspace (... Cached Objects Ready)` and `Progress: ... Validated`) from `dashboard/app.py` and added regression checks in `clean_code/playwright/test_phase13_ms_one_ui_e2e.spec.ts` (`9 passed (39.8s)`).
  - Extended `C:\Users\Varad\Downloads\BW_Morph_Customer_Overview Updated.pptx` (and mirrored to `docs/BW_Morph_Customer_Overview_Updated.pptx`) from 5 to 9 Abhiyanta-branded slides, adding 7-path BW-to-BDC conversion capability matrix, governance/lineage/quality-gate safeguards, 3 live UI workbench screenshots (Step 1, Step 4, Step 5), and an explicit side-by-side SAP Datasphere (`ZBW_Q001` / `ZCP_EKPO` / `ZBW_POIT` / `0UNIT`) proof slide.
- **Context & Design System Baseline (`PRODUCT.md`, `DESIGN.md`, `.streamlit/config.toml`)**:
  - Created `PRODUCT.md` and `DESIGN.md` defining the Microsoft MS-One / SAP Fiori `Operate` design system tokens (soft ice-blue `#F4F8FD` canvas, `#FFFFFF` elevated panels, `#EEF5FD` faint-blue header/table tints, crisp `#0F172A` black ink, single `#0064D9` enterprise blue accent, tabular numbers, zero raster images, zero decorative emojis).
  - Added `.streamlit/config.toml` light theme configuration matching the faint-blue/white/black palette.
- **Enterprise Header, Explorer & Anti-Scroll Pipeline (`dashboard/app.py`)**:
  - Replaced mixed gradients and decorative emojis with a clean shell bar, 1-row SAP Connection & Quick `Export Scenario .zip` action bar, and unclipped 5-step top stepper bar (`_render_top_stepper_bar`).
  - Converted read-only metadata blocks, Node Attributes, 5-Tier BW Architecture Reference, Linked InfoObjects, Scenario Build Order, ADSO `*1/*2/*3` Persistence, Transformation Summaries, BEx OLAP Compatibility Scorecard, Pre-Import Quality Gates, `.zip Manifest`, and Delivery Receipt into semantic HTML `.ms-table` tables (`_render_html_table`).
  - Re-architected Steps 1–4 into tabbed, viewport-fit views with capped-height scrollable grids and added dedicated tables for BEx Variables, Fixed Filters, and Free Characteristics in Step 4.
  - Promoted `Download .zip Package` as the primary blue action (`type="primary"`, `y < 650`) in Step 5 alongside `Complete CSN`, `Pure SELECT SQL`, `Save & Mark Validated`, and the live `.zip Manifest` inspection tab.
- **Verification**:
  - Syntax & Unit/Integration Suite (`python -m py_compile dashboard/app.py; python -m pytest tests/ -v -p no:cacheprovider`): `49 passed in 25.11s`.
  - Playwright E2E Suite (`clean_code/playwright/test_phase13_ms_one_ui_e2e.spec.ts` + 9 offline/local specs; 3 live-SAP-scan specs excluded): `15 passed (1.2m)`.

## [2026-12-04] Column-Level Lineage & Impact Engine, Full BEx OLAP Fidelity, Strict EN Language Gate & Customer Deck
- **Column-Level Lineage, Dependency vs. Data Mode & Persisted SVG Graphs**:
  - Added idempotent `saved_flows` SQLite table and helpers (`save_flow_snapshot()`, `get_flow_snapshot()`, `list_saved_flows()`) in `repository/schema.sql` and `repository/db_manager.py`.
  - Extended `api/routers/graph.py` with `mode` (`full`/`dependency`/`data`), `direction` (`full`/`lineage`/`impact`), `trace_column` path highlighting (`column_lineage_trace`, `impact_summary`), shared SVG renderer (`render_flow_svg()`, `_build_flow_diagram_payload()`), and persistence/export endpoints (`POST /api/v1/graph/flow/{tech_name}/save`, `GET /api/v1/graph/flow/{tech_name}/svg`, `GET /api/v1/graph/flows/saved`).
  - Updated `extractors/package_archive.py` (`export_bwmorph_zip()`) to include `diagrams/{d_name}_flow.svg` and `diagrams/{d_name}_lineage.json` inside every `.zip` export.
- **Full BEx OLAP Fidelity & Pre-Migration Compatibility Scorecard**:
  - Extended read-only HANA dictionary extraction (`api/sap/hana_bw_client.py`, `extractors/bw_dict_parser.py`) to include `RSHIEDIR` directory metadata, `RSZRANGE`/`RSZSELECT` structured `restriction_filters`, `RSZCALC` `AGGREXC`/`AGGRCHA` exception aggregations, and `source_languages`.
  - Updated `generators/t9_analytic_model.py` with `_normalize_rkf_filters()`, `_build_rkf_sql_and_cqn()` (compiling RKF filters to SQL/CQN `CASE WHEN` expressions and preserving exception aggregation semantics), and `build_query_compatibility_scorecard()`.
  - Exposed `GET /api/v1/classify/compatibility/{tech_name}` in `api/routers/classify.py` and attached `compatibility_scorecards` and `source_languages` in `api/routers/generate.py`.
- **Strict EN Source-to-Space Language Validation Gate**:
  - Added `"Source-to-Space Language Compatibility (EN)"` gate inside `validate_generated_artifact()` (`POST /api/v1/generate/validate`).
- **Minimal Functional Dashboard Controls (`dashboard/app.py`)**:
  - Added Step 1 controls (`Analysis Mode`, `Trace Direction`, `Column-Level Trace`, `💾 Save Flow`, `⬇ Export SVG`), Column Trace table, Downstream Impact caption, and Step 4 `OLAP Readiness` scorecard (keeping visual redesign deferred).
- **Non-Technical 4-Slide Customer Presentation Deck**:
  - Generated `docs/BW_Morph_Customer_Overview.pptx` and copied to `C:\Users\Varad\Downloads\BW_Morph_Customer_Overview.pptx`.
- **Verification**:
  - Unit/Integration (`tests/test_lineage_olap_and_language_gate.py` + suite): `python -m pytest tests/ -v -p no:cacheprovider` -> `49 passed in 25.27s`.
  - UI/E2E (`clean_code/playwright/test_phase12_lineage_scorecard_e2e.spec.ts` + 8 offline/local Playwright specs): `14 passed (42.9s)` (3 live-SAP-scan specs excluded).

## [2026-12-04] Team-Shareable Benchmark Document: SAP Query Template Generator (QTG) vs. BW Morph

- **Added**:
  - [docs/BW_Morph_vs_SAP_QTG_Benchmark_Report.md](file:///C:/Users/Varad/Documents/GitHub/BWHANA-2-datasphere/docs/BW_Morph_vs_SAP_QTG_Benchmark_Report.md): Structured team benchmark brief covering SAP session `llTz3dcXgSU`, side-by-side comparison vs. BW Morph, architecture diagram, and prioritized P0–P2 roadmap.
  - [docs/BW_Morph_vs_SAP_QTG_Benchmark_Report.docx](file:///C:/Users/Varad/Documents/GitHub/BWHANA-2-datasphere/docs/BW_Morph_vs_SAP_QTG_Benchmark_Report.docx): Formatted Word deliverable ready to share with stakeholders and engineering teams.

---

## [2026-12-03] 2-Filter Cascading BW Explorer (Removed Downside InfoArea Lists)

- **Problem**: The left Explorer still rendered stacked InfoArea expander boxes and long button lists underneath the type filter, crowding the screen.
- **Changed**:
  - [dashboard/app.py](file:///C:/Users/Varad/Documents/GitHub/BWHANA-2-datasphere/dashboard/app.py): Replaced `Filter Tree Folders` and the downside InfoArea folder button lists with a clean 2-step cascading selector (`Filter by BW Object Type` `exp_type_filter` → `Select BW Object` `exp_object_picker`) plus a compact active-object metadata summary card.
  - [clean_code/playwright/test_phase10_csn_v2_flow_ui.spec.ts](file:///C:/Users/Varad/Documents/GitHub/BWHANA-2-datasphere/clean_code/playwright/test_phase10_csn_v2_flow_ui.spec.ts) & [clean_code/playwright/test_phase11_unified_explorer_e2e.spec.ts](file:///C:/Users/Varad/Documents/GitHub/BWHANA-2-datasphere/clean_code/playwright/test_phase11_unified_explorer_e2e.spec.ts): Updated UI E2E flows to test cascading `Filter by BW Object Type` → `Select BW Object` switching and assert the downside InfoArea folder buttons are absent.
- **Verified**:
  - Playwright E2E (8 specs, excluding 3 live-SAP-scan specs): **12 passed (27.9s)** (on top of the unchanged Python backend/test suite `47 passed in 29.02s`).

---

## [2026-12-03] Streamlined Explorer Sidebar & Deduplicated InfoArea Object Lists

- **Problem**: The Explorer sidebar stacked an extra `Search / Jump to Any BW Object` dropdown above `Filter Tree Folders` and duplicated Scenario objects again under `All Objects in ...`.
- **Changed**:
  - [dashboard/app.py](file:///C:/Users/Varad/Documents/GitHub/BWHANA-2-datasphere/dashboard/app.py): Removed the upper `Search / Jump to Any BW Object` dropdown (`exp_global_dropdown` / `exp_sync_dd`) and changed the per-folder object list to `Supporting Objects in {ia_code}` excluding items already shown under `End-to-End Business Scenarios` (retaining compact `exp_subdd_{ia_code}` dropdown for large folders > 18 items).
  - [clean_code/playwright/test_phase11_unified_explorer_e2e.spec.ts](file:///C:/Users/Varad/Documents/GitHub/BWHANA-2-datasphere/clean_code/playwright/test_phase11_unified_explorer_e2e.spec.ts): Updated UI test to assert direct folder selection on `ZCP_EKPO · COMPOSITE_PROVIDER` and absence of `Search / Jump to Any BW Object`.
- **Verified**:
  - Playwright E2E (8 specs, excluding 3 live-SAP-scan specs): **12 passed (28.3s)** (on top of the unchanged Python backend/test suite `47 passed in 29.02s`).

---

## [2026-12-02] Datasphere CSN Self-Contained Import Repair, Full InfoObject Closure & 1-Screen Step 5 UX

- **Problem**:
  1. `ZSAM_PR_Q01_scenario_bundle.csn.json` failed SAP Datasphere Data Builder import with missing objects (`ZSAM_EBAN_DS`, `ZSAM_PR_IS01`, `#BANFN..#EKGRP`) because `resolve_top_down_scope()` and `compile_unified_scenario_bundle()` skipped `DATASOURCE` and `INFOSOURCE` stages, Transformation Views used hardcoded `cds.String(30)` fallback types, and `/api/v1/generate/validate` did not verify View `query.SELECT` / `SET` source entities or column refs.
  2. BEx Queries exported solely with `"kind": "analyticModel"` were ignored by Datasphere Data Builder's `Import Objects from CSN/JSON File` modal.
  3. BEx Query & scenario bundles missed InfoObjects referenced in `rows`, `free_characteristics`, `fixed_filters`, `variables`, `key_figures`, `attributes`, or field-matching InfoObjects, and Step 5 placed `.zip` / CSN download buttons multiple screens below raw JSON text alongside the unused `Advanced: Individual Object Studios & Full Export` sidebar drawer.
- **Changed**:
  - [api/routers/graph.py](file:///C:/Users/Varad/Documents/GitHub/BWHANA-2-datasphere/api/routers/graph.py): Added `base_datasources` & `base_infosources` stages and full InfoObject discovery across BEx Query sections, Transformation sources, `attributes`, and field-to-InfoObject name matching.
  - [generators/t6_transformation.py](file:///C:/Users/Varad/Documents/GitHub/BWHANA-2-datasphere/generators/t6_transformation.py): Added `resolve_staging_fields()` & `build_staging_entity_definition()` inheriting DDIC field schemas & keys from downstream ADSO/CPs, and resolved exact DDIC types & primary keys inside Transformation Views.
  - [generators/t9_analytic_model.py](file:///C:/Users/Varad/Documents/GitHub/BWHANA-2-datasphere/generators/t9_analytic_model.py): Exported BEx Queries in Data Builder CSN as valid `"kind": "entity"` Consumption `#CUBE` Views (`query.SELECT` over underlying InfoProvider + projectable base columns on empty shells + `@Analytics.analyticModel: True`), retained `analytic_model_cli_csn` separately, and bundled all referenced InfoObjects when `bundle_dependencies=True`.
  - [api/routers/generate.py](file:///C:/Users/Varad/Documents/GitHub/BWHANA-2-datasphere/api/routers/generate.py), [generators/bundle_exporter.py](file:///C:/Users/Varad/Documents/GitHub/BWHANA-2-datasphere/generators/bundle_exporter.py), [extractors/package_archive.py](file:///C:/Users/Varad/Documents/GitHub/BWHANA-2-datasphere/extractors/package_archive.py): Included `base_datasources` & `base_infosources` in scenario bundles, `.zip` exports, and Master Bundles; upgraded `validate_generated_artifact()` to verify every View `query` source entity and `{ref}` column exists in `csn.definitions`.
  - [dashboard/app.py](file:///C:/Users/Varad/Documents/GitHub/BWHANA-2-datasphere/dashboard/app.py): Removed `🛠️ Advanced: Individual Object Studios & Full Export` sidebar drawer; added top-of-Step-5 Download/Action bar (CSN, direct 1-click `.zip`, Pure-SELECT SQL, Save & Mark Validated + Datasphere instructions) and height-bounded tabbed preview fitting cleanly in 1–2 screens.
- **Verified**:
  - `pytest tests/ -v -p no:cacheprovider`: **47 passed in 29.02s**.
  - Playwright E2E (8 specs, excluding 3 live-SAP-scan specs): **12 passed (43.3s)**.

---

## [2026-12-02] Global All-Objects Searchable Dropdown, Full InfoArea Object Listing & Flow SVG Polish

### Added
- **Flat Global Object Catalog (`api/routers/repository.py`)**: Extended `GET /api/v1/repository/explorer-tree` with `total_objects` and sorted `all_objects` index (`tech_name`, `object_type`, `infoarea`, `infoarea_label`, `description`, `status`, `is_empty_shell`, `infoprovider`) covering every active BW object across all InfoAreas.
- **Global BW Object Search & Type Filter (`dashboard/app.py`)**: Added `Filter by BW Object Type` (`exp_type_filter`) and `Search / Jump to Any BW Object` (`exp_global_dropdown`) searchable dropdown in the Explorer sidebar, bidirectionally synchronized (`exp_sync_dd`) with InfoArea sidebar buttons.
- **Full InfoArea Object Listing (`dashboard/app.py`)**: Updated InfoArea expanders to display **both** `End-to-End Business Scenarios` AND `All Objects in {ia_code}` (clickable object buttons up to 18 items, compact searchable sub-dropdown + `Open Selected` above 18).

### Fixed
- **Dynamic Scenario Chain Banner (`dashboard/app.py`)**: `_render_scenario_step1_explorer_flow()` builds chain pills strictly from non-empty populated stages, eliminating literal `-> View -> Consumption` placeholders on ADSO-only flows such as `ZAIS_EKPO`.
- **Flow SVG Card Clipping & Sizing (`dashboard/app.py`)**: Compacted `_build_flow_svg()` cards (`196x70`), added per-card `<clipPath id="bwClip{idx}">` so top accent bars clip cleanly inside `rx="10"` rounded corners, and enabled responsive `viewBox` sizing.

### Verified
- **Unit & API Suite (`tests/`)**: `47 passed in 29.14s` (`pytest tests/ -v -p no:cacheprovider`), including `all_objects` and `total_objects` assertions in `tests/test_bw_explorer_and_unified_pipeline.py`.
- **Playwright E2E Suite (`clean_code/playwright/`)**: `12 passed (28.5s)` across `test_phase1_api.spec.ts`, `test_phase3_repository.spec.ts`, `test_phase4_graph.spec.ts`, `test_phase5_classify.spec.ts`, `test_phase6_generators.spec.ts`, `test_phase9_offline_workspace.spec.ts`, `test_phase10_csn_v2_flow_ui.spec.ts`, and `test_phase11_unified_explorer_e2e.spec.ts`.

---

## [2026-12-02] Enterprise Live BW InfoArea Explorer & Unified 5-Step Connected Scenario Pipeline
- Problem: BW Morph split connected BW modeling layers (`InfoObject`, `ADSO`, `CompositeProvider`, `BEx Query`) into 4 disconnected studios, matched `xsi:type="BwCore:BwElement"` inside `bwmt_xml_parser.py` (turning InfoObject-backed columns such as `0UNIT` / `0CURRENCY` into `BWCORE:BWELEMENT(30)`), missed live `SAPHANADB` `RSDAREA`/`RSDAREAT` InfoAreas, `RSDSSEGFD` schemas (`ZSAM_VBAP_DS`), `RSBKDTP` DTP links, and `RSPCCHAIN`, and did not inherit primary keys from underlying ADSOs (`ZBW_POIT.EBELN -> ZCP_EKPO.EBELN`).
- Changed:
  - `extractors/bwmt_xml_parser.py`: Excluded `xsi:type` when reading column data types in `_parse_bwelement()` so InfoObject-backed elements resolve to real types (`0UNIT -> UNIT(3)`, `0CURRENCY -> CUKY(5)`).
  - `api/sap/hana_bw_client.py` & `extractors/bw_dict_parser.py` & `extractors/t0_bw_scanner.py` & `api/routers/scan.py`: Added allowlisted read-only `SELECT`s for `RSDAREA`, `RSDAREAT`, `RSDS`, `RSDST`, `RSDSSEGFD`, `RSBKDTP`, `RSBKDTPT`, `RSPCCHAIN`, and `RSPCCHAINT`; added `include_standard` toggle for `2C*` standard S/4HANA queries; inherited ADSO primary keys onto CompositeProviders; synced referenced `0*` InfoObjects (`0UNIT`, `0CURRENCY`). Verified live extraction against `SAP HANA HDD (31015)` + `S21 HTTP (8000)`.
  - `api/routers/repository.py`, `api/routers/graph.py`, `api/routers/generate.py`: Added `GET /api/v1/repository/explorer-tree`, bridged `TRANSFORMATION` nodes in `GET /api/v1/graph/flow/{tech_name}`, and added `POST /api/v1/generate/scenario/bundle` to persist Option B overrides and compile/validate an entire connected chain into one CSN v2.0 CQN bundle + Pure-`SELECT` SQL.
  - `dashboard/app.py`: Reshaped the default workspace into a 2-pane Enterprise Live SAP BW Explorer (`ZAIS_BW`, `ZSAM_MM_PR`, `ZSAM_SO_IA`, `ZSAM_SD`, referenced InfoObjects) + Unified 5-Step Connected Pipeline (`1. BW Explorer & Flow`, `2. Sources & ADSOs`, `3. Views (#CUBE)`, `4. BEx Analytic Model`, `5. Validate & Deliver`), keeping standalone studios accessible under `Advanced`.
- Tests added/updated: `tests/test_bw_explorer_and_unified_pipeline.py`, `clean_code/playwright/test_phase11_unified_explorer_e2e.spec.ts`, updated `test_phase9_offline_workspace.spec.ts` and `test_phase10_csn_v2_flow_ui.spec.ts`.
- Verified: Live S21/HANA read-only sync (`102` objects across InfoAreas, DataSources, InfoSources, ADSOs, Transformations, CompositeProviders, BEx Queries, and InfoObjects); `pytest tests/ -v`: `47 passed in 31.01s`; Playwright (`test_phase1_api`, `test_phase3_repository`, `test_phase4_graph`, `test_phase5_classify`, `test_phase6_generators`, `test_phase9_offline_workspace`, `test_phase10_csn_v2_flow_ui`, `test_phase11_unified_explorer_e2e`): `12 passed (45.2s)`.

## [2026-12-01] Datasphere CSN v2.0 CQN Parity, Interactive Flow Visualizer, Complete Mapping Matrix & Non-Blur Switching
- Problem: SAP Datasphere showed a blank SQL View editor (`1 |`) and orphan Impact & Lineage (`AIS_INBOUND (1)`) because BW Morph emitted legacy `$schema` v1.0 raw SQL strings (`WITH ...`) in view `"query"` fields and entity-style `@Analytics.analyticModel` instead of Datasphere CSN v2.0 structured CQN AST, `kind: "analyticModel"`, and Pure-`SELECT` SQL without `WITH` CTEs. Additionally, Streamlit dimmed/blurred switching objects (`ZSAM_SO_CP -> ZCP_EKPO`), retained stale compiled DOM across reruns, lacked Calculation-View-style interactive DAG diagrams and complete end-to-end table/column mapping matrices, and needed clear empty-draft badging for BW shell queries such as `ZSAM_PR_Q02`.
- Changed:
  - `generators/base_generator.py`: Switched `create_csn_document()` to emit Datasphere CSN `"$version": "2.0"` and added `ensure_cube_requirements()` (`key` + `@Analytics.measure` / `RECORD_COUNT`), `build_cqn_col()`, `build_cqn_join_on()`, `build_cqn_select()`, `build_cqn_union()`, and `split_entity_ref()`.
  - `generators/t6_transformation.py`: Emits structured CQN `SELECT` AST in CSN `"query"` alongside pure `SELECT` SQL.
  - `generators/t8_composite_provider.py`: Emits structured CQN `SELECT` / `JOIN` / `SET` (`op: "union", all: true`) AST in CSN `"query"` across single-layer, multi-view, and 30+ layer DAGs, enforces `#CUBE` key + measure annotations, and outputs Pure-`SELECT` SQL (zero `WITH` CTEs) in `sql` while preserving CTE breakdown in `cte_sql_preview` and per-tier SQLs in `tier_sqls`.
  - `generators/t9_analytic_model.py`: Emits Datasphere-native `kind: "analyticModel"` with `source: {"ref": [...]}` and `@Analytics.dimension` / `@Analytics.measure` / `@Aggregation.default: "#SUM"`, plus `is_empty_shell` detection for draft BW shells.
  - `api/routers/generate.py`: Updated `/api/v1/generate/validate` (structured CQN AST, Pure-`SELECT` zero-`WITH` SQL check, `kind="analyticModel"` `source.ref` check, and `#CUBE` primary key check), updated `/api/v1/generate/compile`, and added `is_empty_shell` to `/api/v1/generate/flow/bex-query/{tech_name}`.
  - `api/routers/graph.py`: Added `GET /api/v1/graph/flow/{tech_name}` returning Calculation-View-style topological DAG `nodes`, typed `edges`, complete end-to-end `field_mappings`, and linked `infoobjects_summary`.
  - `dashboard/app.py`: Overrode `[data-stale="true"]` opacity/blur with a Fiori top badge, added stale-object compile guards (`compiled.tech_name == tech_name`), built `_build_flow_svg()` and `_render_interactive_flow_panel()` across InfoObjects, ADSO, CompositeProvider, BEx Query, and Foundation Studios (Interactive Flow SVG + Clickable Node Inspector + Searchable End-to-End Table & Column Mapping Matrix + Unified BW Architecture Guide), separated Pure-`SELECT` vs CTE tabs, and added explicit `Empty Draft Query Shell in SAP BW` warning banners.
- Tests added/updated: `tests/test_datasphere_csn_v2_and_flow.py`, `clean_code/playwright/test_phase10_csn_v2_flow_ui.spec.ts`, and updated schema/pure-SELECT assertions in `tests/test_accelerator.py`, `tests/test_bundle_exporter.py`, `tests/test_phases_2_to_6.py`, `tests/test_object_flows.py`, `tests/test_t8_composite_provider.py`, `tests/test_t8_30layer_dag.py`, and `clean_code/playwright/test_phase6_generators.spec.ts`.
- Verified: Full `pytest` suite (`45 passed in 25.59s`); Playwright offline + Phase 10 UI/API suites (`10 passed (1.3m)` across `test_phase1_api`, `test_phase3_repository`, `test_phase4_graph`, `test_phase5_classify`, `test_phase6_generators`, `test_phase9_offline_workspace`, `test_phase10_csn_v2_flow_ui`; live-S21 `test_phase2`, `test_phase7`, `test_phase8` excluded while SAP `192.168.1.55` is unreachable).

## [2026-12-01] Fast Concurrent Health Check, Read-Only Keep-Alive Heartbeat & Offline Workspace Fix
- Problem: When `192.168.1.55` was unreachable, `/api/v1/health` blocked `4s+` probing SAP HTTP & HANA ports sequentially (and unqualified fallback host `aissapsrv` added NetBIOS lookup latency). Additionally, `TransformationTranslator` (`Path 3`) raised a 500 when translating HANA-extracted `RSTRAN` objects re-imported via `.zip` because `import_bwmorph_zip` only populated `objects` and omitted the `transformations` table.
- Changed:
  - `api/config.py`, `api/routers/health.py`, `api/main.py`, `api/sap/keepalive.py`: Added concurrent `0.5s` TCP reachability checks in `/api/v1/health` (`~0.57s` response offline), added `SAPReadOnlyKeepAlive` background read-only heartbeat (`GET`/`HEAD` + `SELECT 1 FROM DUMMY`) with clean shutdown lifespan cleanup, and exposed `GET /api/v1/scan/connectivity-check` and `POST /api/v1/scan/keepalive/toggle` in `api/routers/scan.py`.
  - `generators/t6_transformation.py` & `extractors/package_archive.py`: Updated `translate_transformation()` to fall back to `objects` (`object_type == "TRANSFORMATION"`) and support HANA `RSTRAN` `{source_fields, target_fields, rule_type}` mappings + empty-column `SELECT *` guard; synced `insert_transformation()` during `.zip` import.
  - `dashboard/app.py`: Displayed `Offline Workspace (<N> Cached Objects Ready)` pill, clear VPN/offline banner keeping all Studios usable offline, and toggleable Read-Only Keep-Alive button.
- Tests added: `tests/test_api_phase1.py` (`test_health_endpoint` `< 1.5s`, `test_connectivity_check_and_keepalive_read_only`), `clean_code/playwright/test_phase1_api.spec.ts`, and `clean_code/playwright/test_phase9_offline_workspace.spec.ts`.
- Verified: Offline backend `pytest` (`28 passed in 15.22s`); Playwright filtered offline & API suites (`8 passed in 28.5s` across `test_phase1_api`, `test_phase3_repository`, `test_phase4_graph`, `test_phase5_classify`, `test_phase6_generators`, `test_phase9_offline_workspace`; live-S21 suites `test_phase2`, `test_phase7`, `test_phase8` skipped/excluded while `192.168.1.55` is unreachable).

## [2026-12-01] BW Morph v3: Live HANA (HDD/SAPHANADB) Extraction, Top-Down Scope, Option B Column Propagation, 30+ Layer HCPR Compiler & Portable .zip Package
- Problem: HTTP `/sap/bw/modeling/*` returned `403 ("Service cannot be reached")` on SAP S21 (`SAP_BW 750`) due to deactivated ICF node, blocking live CompositeProviders (`ZCP_EKPO`), BEx Queries (`ZBW_Q001`), and Transformations; `t8_composite_provider.py` capped recursion at depth 25 and lacked nested HCPR resolution, UNION branch NULL padding, Multi-View CSN export, and Option B base-column edit propagation; no portable `.zip` package format existed for sharing across laptops/customers.
- Changed:
  - `.env`, `.agents/rules/bw-morph-senior-dev-prompt.md`, `requirements.txt`, `api/config.py`, `api/routers/health.py`: Configured `INT_VARAD` (S21 HTTP GET-only) and `DINESH_S` (SAP HANA `HDD` Instance `10` ports `31015`/`31013` `SELECT`-only) exclusively via `.env`; added `hdbcli` and HANA reachability telemetry cleanly.
  - `api/sap/hana_bw_client.py`: Built strictly `SELECT`-only `HANABWClient` with SQL keyword/statement barrier and metadata dictionary allowlist reading `SAPHANADB` (`RSOHCPR*`, `RSOADSO*`, `RSZELT*`, `RSRREPDIR`, `RSZ*`, `RSTRAN*`, `RSDIOBJ*`).
  - `extractors/bwmt_xml_parser.py` & `extractors/bw_dict_parser.py`: Added real SAP BW 7.5 `Composite:compositeView` (`CompositeModel.ecore`) and `adso:dataStore` (`adso.ecore`) XML parsers, isolated per-`COMPUID` `RSZELTXREF` query reconstruction, and Eclipse/HANA read-only Dump SQL generator.
  - `extractors/package_archive.py` & `api/routers/scan.py` & `api/routers/generate.py`: Added `.zip` portable export (`export_bwmorph_zip` / `GET /api/v1/generate/export-package`) and offline multi-mode import (`import_bwmorph_zip` / `POST /api/v1/scan/import-package` supporting BW Morph snapshots, Eclipse BWMT XML zips, and `SAPHANADB` JSON/CSV dumps), plus `GET /api/v1/scan/hana-status` and `GET /api/v1/scan/dump-helper-sql`.
  - `extractors/t0_bw_scanner.py`, `api/routers/repository.py`, `api/routers/graph.py`: Integrated HANA `SAPHANADB` live discovery into `scan_live_s21()`, added `GET/POST /api/v1/repository/mapped-config/{tech_name}`, and added Top-Down closure resolver `GET /api/v1/graph/scope/{tech_name}`.
  - `generators/t8_composite_provider.py` & `generators/t9_analytic_model.py`: Raised depth cap to `MAX_RECURSION_DEPTH = 64` with diamond-DAG memoization, nested reusable HCPR expansion, Join `L`/`R` schema disambiguation, `UNION ALL` `CAST(NULL AS ...)` alignment, Option B `mapped_config` column-rename/exclusion propagation up to BEx Queries, and `flattened_cte` vs `multi_view` CSN modes.
  - `dashboard/app.py`: Added SAP HTTP + HANA Dictionary read-only status pill (zero exposed credentials), `.zip` package upload/download + Eclipse SQL Dump helper, Top-Down Scope Selector, Layer-by-Layer DAG inspector, and Multi-View CSN export toggle.
- Tests added: `tests/test_hana_bw_client.py`, `tests/test_bw_dict_parser.py`, `tests/test_package_archive.py`, `tests/test_t8_30layer_dag.py`, `clean_code/playwright/test_phase8_hybrid_package.spec.ts` (plus updated `test_phase7_dashboard.spec.ts` for live HANA CPs/Queries). Verified: `41 passed in 12.50s` (`pytest`) and `10 passed (2.4m)` (`Playwright`).
- SAP/CSN impact: Yes — Paths 1–6 fully extracted live from S21 + HDD without mocks; 30+ layer CSN Views and Option B propagated models verified valid against Pre-Import Quality Gates.
- UX impact: Home cockpit & CompositeProvider Studio upgraded via FastAPI (`localhost:8001`) only.
- Known risk/follow-up: None.

---

## [2026-12-01] Phase 2: Real CompositeProviders & BEx Queries (Zero Mock, Self-Contained Datasphere CSN)

### Added & Upgraded
- **Real BWMT XML Parsers (`extractors/bwmt_xml_parser.py`):** Added `parse_hcpr_xml()`, `parse_bex_query_xml()`, and `detect_and_parse_bwmt_xml()` to parse genuine Eclipse BWMT `.hcpr` and Query `.ele` XML definitions with zero mock fallbacks.
- **Live HTTP BWMT Channel (`api/sap/adt_bw_client.py`, `extractors/t0_bw_scanner.py`):** Added read-only `GET /sap/bw/modeling/repo/is/search`, `/hcpr/{name}`, and `/ele/{name}` extraction inside `discover_live_bwmt_objects()` (reports `403` honestly when ICF is inactive without falling back to synthetic blueprints).
- **XML Import & Live-S21-Backed Authoring APIs (`api/routers/scan.py`, `api/routers/generate.py`):** Added `GET /api/v1/scan/bwmt-status`, `POST /api/v1/scan/import-bwmt-xml`, `POST /api/v1/generate/flow/composite-provider/create`, and `POST /api/v1/generate/flow/bex-query/create` validating against existing live repository objects.
- **100% Accuracy & Self-Contained CSN Bundling (`generators/t8_composite_provider.py`, `generators/t9_analytic_model.py`, `api/routers/generate.py`):**
  - Resolved exact S21 field types, precision/scale, lengths, labels, and unit/currency semantics directly from repository ADSOs/InfoObjects/CompositeProviders; removed hardcoded `["0CUSTOMER", "0CALDAY"]` / `HCPR_DEFAULT` fallbacks.
  - Enabled `bundle_dependencies` (including referenced PartProviders and `@Analytics.baseModel` definitions inside exported `.csn.json` files) + `_update_status: False` during read-only inspection/dependency bundling so previously `VALIDATED` dependencies are preserved.
  - Extended `POST /api/v1/generate/validate` to verify `@Analytics.baseModel` presence inside `csn["definitions"]`.
- **CompositeProvider & BEx Query Studios (`dashboard/app.py`):** Added Eclipse BWMT XML upload/paste + live S21 ADSO/Provider authoring panels, Step 2 column/measure filter & rename `st.data_editor` grids, and removed default mock variable rows.

### Verified (Phase 2)
- `python -m pytest tests/ -v -p no:cacheprovider`: **31 passed in 10.58s** (`0` failures, including `test_phase2_bwmt_xml_import_for_hcpr_and_bex_query` and `test_phase2_live_backed_hcpr_and_bex_self_contained_csn`).
- Playwright E2E (`npx playwright test` across Phases 1–7): **8 passed (1.6m)** verifying Live S21 Sync, InfoObjects Studio, ADSO Studio, CompositeProvider creation/compile/deliver (`Progress: 3 /`), and BEx Query creation/compile/deliver (`Progress: 4 /`).

---

## [2026-12-01] Phase 1: InfoObject Compounding Precision, Linked Hierarchies, P-Table Dates & UI Validation Sync

### Fixed
- **Credential-Free Home UI (`dashboard/app.py`):** Removed all exposed SAP host/SID/client/user inputs (`192.168.1.55`, `INT_SAMARTH`) from Home Step 1.
- **Compounded Key S21 Sizing & Labels (`generators/t5_master_data.py`, `dashboard/app.py`):** Resolved compounded key metadata from live S21 `P`/`Q` DDIC fields (`meta["fields"]`) and `0`-prefixed lookups so `FISCVARNT` on `0FISCQRT` emits exact `CHAR(2)` (`"Fiscal Year Variant"`) instead of fallback `String(10)`.
- **Linked `#HIERARCHY` & Opt-In 1-Table Control (`generators/t5_master_data.py`, `dashboard/app.py`):** Defaulted `_HIER` generation to OFF (1 Dimension table unless `RSH1` hierarchy exists and is opted in). When enabled, emits `_Hierarchy` `cds.Association` linking Dimension ↔ `_HIER`, `@Hierarchy.parentChild` annotations, and explicit labels (`Valid From Date`, `Valid To Date`) on `VALID_FROM`/`VALID_TO`.
- **`P`-Table `DATEFROM`/`DATETO` & `H`-Table Inspection (`api/sap/adt_bw_client.py`, `api/routers/generate.py`):** Kept `DATEFROM`/`DATETO` attributes on `P`-tables (while excluding validity keys on `Q`-tables), extracted `hier_fields` from `/BI0/H*` DDLs, and added an `RSD1`/`RSH1`/`SE11` SAP GUI verification guide in InfoObjects Studio Step 1.
- **Validation Progress Sync (`dashboard/app.py`):** Downloading `.csn.json` or clicking `Save to Output & Mark Validated` in Step 5 updates `VALIDATED` status and refreshes `Progress: X / Y Validated`.

### Verified (Phase 1)
- `python -m pytest tests/ -v -p no:cacheprovider`: **29 passed in 16.08s** (including `test_fiscqrt_compounding_sizing_p_table_dates_and_hierarchy_link`).
- Playwright E2E (`npx playwright test` across Phases 1–7): **8 passed (1.6m)** verifying no exposed credentials, 1-table vs linked hierarchy behavior, and Step 5 `Progress: 1 /` → `2 /` delivery updates.

---

## [2026-12-01] 100% Live SAP S21 Sync (Zero Mock), CSN Dependency Bundling & Exact BW Mirror Mode

### Removed — All Mock & Offline Fallback Injection
- Removed the Offline Blueprint button and silent offline fallback in `dashboard/app.py`, and restricted `GET /api/v1/scan/start` (`api/routers/scan.py`) and `scan_live_s21()` (`extractors/t0_bw_scanner.py`) strictly to live read-only SAP S21 extraction (`BW_DICTIONARY_REF` and `S21_BWMT_BLUEPRINT` sample injection removed completely).
- Live repository scan now holds 100% `S21_ADT_LIVE` metadata (`67` InfoObjects, `4` ADSOs, `1` DataSource, `1` Source System) with honest `0`-object notices for CompositeProviders and BEx Queries when S21 `/sap/bw/modeling` ICF returns `403`.

### Added & Fixed — Full `P`/`T`/`Q`/`H` S21 Extraction, Self-Contained CSN & Exact Mirror Filtering/Renaming
- **Complete S21 DDIC Discovery (`api/sap/adt_bw_client.py`):** Extended `discover_live_infoobjects()` to inspect `/BIC/P|T|Q|H*` and `/BI0/P|T|Q|H*` physical tables with cached `/BI0/OI*` & `/BIC/OI*` data-element resolution across primary keys, `P`-table attributes (`fields`), and `Q`-table time-dependent attributes (`td_fields`). Fixed `discover_live_adsos()` so key fields (`EBELN`, `EBELP`) retain their real S21 DDIC types/lengths instead of defaulting to `CHAR(30)`.
- **Self-Contained CSN Bundling & Integrity Gate (`generators/t5_master_data.py`, `api/routers/generate.py`):** Recursively bundles referenced Attribute Dimension definitions into `.csn.json` exports and suppresses dangling `cds.Association` targets when a target entity does not exist. Added `Self-Contained Association Integrity` validation inside `POST /api/v1/generate/validate`.
- **Exact BW Mirror Mode & Column Filtering/Renaming (`dashboard/app.py`, `generators/t5_master_data.py`, `generators/t7_adso.py`):** Locked `_TEXT`, `_ATTR_TD`, and `_HIER` switches OFF whenever S21 lacks a corresponding `T`/`Q`/`H` table, fixed `text_fields` fallback on empty S21 arrays, and added editable `Include`, `Datasphere Column Name`, and `Business Label` tables (`st.data_editor`) in InfoObjects Studio and ADSO Studio while locking S21 data types/lengths.

### Verified
- `python -m pytest tests/ -v -p no:cacheprovider`: **28 passed in 9.69s** (0 failures, including self-contained bundling, dangling-association validation rejection, exact mirror locks/filter/rename, and ADSO column rename/filter).
- Playwright E2E (`npx playwright test` across Phases 1–7): **8 passed (1.4m)** verifying zero Offline/mock controls, real S21 InfoObject & ADSO flows, and honest empty states for CompositeProvider & BEx Query studios.

---

## [2026-12-01] InfoObject S21 Data Element Precision, Text Association & Intern-Friendly Full-Screen UX

### Fixed — Live SAP S21 Metadata & Datasphere CSN Generation
- **Data Element Length Resolution (`api/sap/adt_bw_client.py`):** Added `parse_data_element_xml()` and `fetch_data_element_type()` querying read-only `GET /sap/bc/adt/ddic/dataelements/{name}` so `/BI0/OI*` and `/BIC/OI*` data elements resolve exact BW lengths and types (e.g., `0BPCDRVMBR` resolves to `CHAR(32)` instead of fallback `CHAR(30)`). Separated pattern discovery (`P`/`T` merge) from DDL inspection in `discover_live_infoobjects()` so both `P`-table attributes and `T`-table text fields are inspected consistently.
- **Duplicate Key & Internal Technical Field Suppression (`api/sap/adt_bw_client.py`, `generators/t5_master_data.py`):** Filtered out the BW P-table zero-stripped self-key alias (e.g., `BPCDRVMBR` on `0BPCDRVMBR`) plus `OBJVERS` and `CHANGED`.
- **Actual S21 Text Column Matching (`api/sap/adt_bw_client.py`, `generators/t5_master_data.py`, `api/routers/generate.py`):** Replaced hardcoded `TXTSH`/`TXTMD`/`TXTLG` output with actual S21 T-table text columns (e.g., `0BPCDRVMBR_TEXT` emits `0BPCDRVMBR`, `LANGUAGE_CODE`, `TXTLG` matching `/BI0/TBPCDRVMBR`) and exposed an editable Text Fields multiselect in InfoObjects Studio Step 3.
- **Dimension-to-Text Association (`generators/t5_master_data.py`):** Added `cds.Association` `_Text` targeting `<TARGET>_TEXT` and `@Common.Text` on the Dimension key so SAP Datasphere links Dimension and Text local tables in Impact & Lineage Analysis.

### Changed — Laptop Full-Screen & Intern-Friendly Studio UI (`dashboard/app.py`)
- Switched layout to full viewport width (`max-width: 100%`) with bold SAP Fiori Horizon typography, high-contrast cards, and aligned top-bar `← Prev` / `Step Pill` / `Next →` navigation so no vertical scrolling is required to advance steps.
- Replaced cryptic abbreviations (`Has Texts / TD / Hier = T / - / -`) with plain-English badges and learner explanations, plus an explicit BW Physical Dictionary Family table (`P-Table`, `T-Table`, `S-Table / SID` suppression) in InfoObjects Studio and guided walkthrough boxes across ADSO, CompositeProvider, and BEx Query studios.

### Verified
- `python -m pytest tests/ -v -p no:cacheprovider`: **25 passed in 8.07s** (0 failures, including `test_adt_data_element_xml_parser` and `test_infoobject_no_duplicate_zero_stripped_key_and_has_text_association`).
- Playwright E2E (`npx playwright test` across Phases 1–7): **8 passed (52.9s)** verifying live S21 sync, CSN generation, and top-bar step flows across all 4 object studios.
- Live `0BPCDRVMBR` verification against `metadata_repo.db` (`S21_ADT_LIVE`): confirmed `CHAR(32)` (`length: 32`), `text_fields: ["TXTLG"]`, `_Text` association on `0BPCDRVMBR`, and zero duplicate `BPCDRVMBR` non-key attribute.

---

## [2026-12-01] Object-Separated Migration Studios & Live S21 ADT BW Metadata Extractor
- **Problem:** Live S21 scanning previously inspected generic Fiori Gateway OData services instead of real BW objects (`ZBW_POIT`, `ZBW_EKPO`, `ZAIS_EKPO`, `/BI0/P*`, `/BI0/T*`), and the Streamlit Studio routed all object types through one generic flat column editor (`/generate/compile`) bypassing `t5_master_data.py`, `t7_adso.py`, `t8_composite_provider.py`, and `t9_analytic_model.py`.
- **Changed:**
  - `api/sap/adt_bw_client.py`: Added strictly read-only (`GET`/`HEAD`) ADT DDIC/BW metadata client parsing `/BIC/A*1/*2/*3` ADSOs, `/BI0/P*` & `/BI0/T*` InfoObjects, and DataSources/Views (`ZBW_EKPO`) with zero row data fetched.
  - `extractors/t0_bw_scanner.py` & `extractors/sample_data.py`: Upgraded `scan_live_s21` and `SAMPLE_BW_METADATA` to extract live S21 ADSOs/InfoObjects/DataSources plus `ZNS_BW` upper-layer objects (`ZBW_EKPO_ITEM`, `ZCP_EKPO`, `ZBW_Q001`).
  - `repository/schema.sql` & `repository/db_manager.py`: Added idempotent `mapped_config` persistence, `save_object_mapping()`, `get_object_mapping()`, `get_transformations_for_target()`, and `clear_inventory()`.
  - `generators/t5_master_data.py`, `t7_adso.py`, `t8_composite_provider.py`, `t9_analytic_model.py`: Added per-object overrides, compounding key preservation when also listed as attribute, `#HIERARCHY` entity support, `*1` Inbound / `*2` Active / `*3` ChangeLog ADSO support, Scenario tree metadata, and BEx Query Sheet Definition + `COMPLEX_BEX_EXIT` warning flagging.
  - `api/routers/generate.py`: Added dedicated flow endpoints (`/flow/infoobject/*`, `/flow/adso/*`, `/flow/composite-provider/*`, `/flow/bex-query/*`) calling object-specific generators.
  - `dashboard/app.py`: Replaced the single generic studio with **4 Dedicated Object Studios** (`InfoObjects Studio`, `ADSO Studio`, `CompositeProvider Studio`, `BEx Query Studio`) + `Foundation & Orchestration Studio`.
  - `tests/test_object_flows.py` & `clean_code/playwright/test_phase7_dashboard.spec.ts`: Added unit/API integration tests and full E2E Playwright coverage across all 4 object studios.
- **Tests added:** `pytest` (23/23 passed) and headless Playwright (`8/8 passed` across Phases 1–7 against live FastAPI, Streamlit, and S21).
- **SAP/CSN impact:** Pure metadata & structure replication; zero row data fetched; SAP S21 remains 100% strict read-only `GET`/`HEAD`.
- **UX impact:** Each BW object type now has its own dedicated multi-step studio aligned with SAP `RSA1` / Eclipse BWMT anatomy.
- **Known risk/follow-up:** `/sap/bw/modeling/discovery` ICF node on S21 returns HTTP 403, so upper-layer `ZCP_EKPO` and `ZBW_Q001` use the `ZNS_BW` BWMT blueprint until RFC (`pyrfc`) or `/sap/bw/modeling` ICF activation is provisioned.

---

## [2026-11-27] Deep 20-Layer CompositeProvider Compiler, Analytic Models & Master CSN Exporter
- **Problem:** Needed end-to-end multi-layer recursive transpilation for CompositeProviders (HCPR) with up to 20 layers of Joins, Unions, and Projections; mapping of BEx queries to Datasphere Analytic Models; and an All-in-One Master CSN Package (`datasphere_master_bundle.csn.json`) resolving all dimensions, texts, local tables, views, and models in a single self-contained file for 1-click manual upload into SAP Datasphere Spaces without broken reference errors.
- **Changed:**
  - `generators/t8_composite_provider.py`: Implemented `CompositeProviderCompiler` capable of recursive 20+ layer Join/Union/Projection resolution into optimized CTEs and CSN `#CUBE` definitions.
  - `generators/t9_analytic_model.py`: Implemented `AnalyticModelMigrator` converting BEx queries (RSZELTDIR) into native Datasphere Analytic Model CSN with Restricted/Calculated measures and Input Parameters.
  - `generators/bundle_exporter.py`: Implemented `DatasphereBundleExporter` aggregating Paths 1, 2, 3, 4, 5, and 6 into `datasphere_master_bundle.csn.json`.
  - `api/routers/generate.py`: Added endpoints `GET /api/v1/generate/path5`, `GET /api/v1/generate/path6`, and `GET /api/v1/generate/bundle`.
  - `dashboard/app.py`: Added 1-click "Export Master Datasphere Bundle (.csn.json)" on Home Launchpad and Stage 8 (Deliver).
  - `tests/test_t8_composite_provider.py`, `tests/test_bundle_exporter.py`: Added unit test suites verifying flat and 20-layer recursive trees and master bundle generation.
- **Tests added:** `pytest` (8/8 passed across `test_t8_composite_provider.py`, `test_bundle_exporter.py`, and `test_accelerator.py`).
- **SAP/CSN impact:** Full end-to-end CSN v1.0 coverage across Paths 1–6; zero mutating network calls to SAP S21.
- **UX impact:** Added 1-click download of the complete dependency-resolved master CSN bundle for direct manual upload into Datasphere.
- **Known risk/follow-up:** None.

---

## [2026-11-26] BW Morph Home Launchpad -> S21 Sync -> Clean Single-Row 8-Stage Studio
- **Problem:** Duplicate 8-stage stepper bars, an empty white HTML wrapper div above the Object Selector, and missing Launchpad Home -> S21 Connection & Sync acceptance flow.
- **Changed:**
  - `dashboard/app.py`: Added BW Morph Home Launchpad with SAP S21 Connection & Live Sync Acceptance card (`✓ Accept Details & Sync Live S21`) and Fiori Launchpad Box (`Open BW Migration Studio`); replaced raw HTML wrapper divs with native `st.container(border=True)` and removed the duplicate HTML stage bar so only 1 clean row of 8 stage buttons renders.
  - `clean_code/playwright/test_phase7_dashboard.spec.ts`: Verified full Home -> Accept & Sync -> Open Studio Box -> Single-row 8-stage stepper (`count() == 1`) -> Stage 1..8 E2E flow.
- **Tests added:** Playwright `test_phase7_dashboard.spec.ts` (`1/1 passed` in `14.7s`).
- **SAP/CSN impact:** None — SAP S21 remains 100% strict read-only `GET`/`HEAD`.
- **UX impact:** Clean Launchpad Box entry, persisted sync confirmation banner, zero duplicate bars, zero empty divs.
- **Known risk/follow-up:** None.

---

## [2026-11-26] Unified 8-Stage BW Migration Studio (Single Centralized Page)
- **Problem:** Users previously had to switch between separate Launchpad studio pages for different BW object types, and lacked per-object lineage, assessment, validation, and delivery stages inside a single workflow.
- **Changed:**
  - `api/routers/graph.py`: Added `GET /api/v1/graph/lineage/{tech_name}` for upstream/downstream dependencies, wave assignment, and cycle status.
  - `api/routers/classify.py`: Added `GET /api/v1/classify/assess/{tech_name}` for compatibility, risk flags, and recommended Datasphere target pattern.
  - `api/routers/generate.py`: Expanded `GET /api/v1/generate/object/{tech_name}` to support all 7 Paths (1–7), and added `POST /api/v1/generate/validate` and `POST /api/v1/generate/deliver`.
  - `dashboard/app.py`: Consolidated into a single unified **SAP Fiori Horizon** BW Migration Studio with centralized object selector (all BW object types) and integrated 8-stage workflow (`1. Discover` -> `2. Analyze` -> `3. Explore Lineage` -> `4. Assess` -> `5. Map` -> `6. Transform` -> `7. Validate` -> `8. Deliver`).
  - `tests/test_phases_2_to_6.py` & `clean_code/playwright/test_phase7_dashboard.spec.ts`: Added unit tests and full 8-stage unified E2E Playwright test.
- **Tests added:** `pytest` (`13/13 passed`) and Playwright headless (`8/8 passed` in `16.6s`).
- **SAP/CSN impact:** Full Path 1–7 coverage; SAP S21 remains 100% strict read-only `GET`/`HEAD`.
- **UX impact:** Single centralized page — zero studio/page switching required.
- **Known risk/follow-up:** None.

---

## [2026-11-26] Remove Reserved SAP_* Namespace & Fix Transformation CSN Import
- **Problem:** SAP Datasphere rejected CSN import (`You do not have permission to create, update or delete objects in the "SAP_BW_MIGRATION" namespace`) because `SAP_*` namespaces are reserved, and Transformation `#CUBE` CSN views lacked explicit `elements` alongside `query`.
- **Changed:**
  - `generators/base_generator.py`: Changed default `space_name` to `""` (unprefixed active Space import), added `validate_namespace()` rejecting `SAP_*` prefixes, and added `qualify_name()`.
  - `generators/t5_master_data.py`, `generators/t7_adso.py`: Defaulted `space_name=""` and used `qualify_name()` for all entity keys and associations.
  - `generators/t6_transformation.py`: Defaulted `space_name=""`, emitted unprefixed `FROM "<source>"` SQL queries, and included explicit `elements` dictionary alongside `query` in `#CUBE` view definitions.
  - `api/routers/generate.py` & `dashboard/app.py`: Defaulted namespace to `""` (Active Space), returned HTTP 400 on `SAP_*` namespaces, and updated UI hints.
  - `tests/test_phases_2_to_6.py`: Added `test_reserved_sap_namespace_rejected` and `test_transformation_csn_has_elements_and_unprefixed_query`.
- **Tests added:** `pytest` (12/12 passed) and Playwright headless (`8/8 passed`).
- **SAP/CSN impact:** CSN artifacts now import directly into any customer Datasphere Space without `SAP_*` namespace permission errors.
- **UX impact:** Step 4 and Cockpit default to blank (Active Space) namespace.
- **Known risk/follow-up:** None.

---

## [2026-11-26] SAP Fiori Horizon Cockpit & 5-Step Editable Studio Frontend
- **Problem:** Initial wizard frontend lacked SAP Fiori Horizon polish, launchpad studio tiles, and inline editable schema/naming controls. Also resolved `pyarrow`/`numpy 1.26.4` runtime ImportError in `st.dataframe`.
- **Changed:**
  - `.agents/rules/bw-morph-frontend-prompt.md`: Added comprehensive SAP Fiori Horizon (`sap_horizon`) frontend architecture & UX specification.
  - `api/routers/generate.py` & `api/main.py`: Added `POST /api/v1/generate/compile` local endpoint to compile user-edited columns, types, keys, naming, and SQL filters into SAP CSN v1.0 JSON + Pure SQL View.
  - `dashboard/app.py`: Rebuilt frontend to match SAP Fiori Horizon (`#F5F6F7` canvas, `#FFFFFF` `16px` launchpad tiles, `#0070F2` primary buttons, `72` font stack), 5 studio tiles, and 5-step editable studio (`Select -> Artifacts -> Editable Columns Grid -> Editable Object Naming -> Live CSN & SQL Downloads`).
  - `clean_code/playwright/test_phase7_dashboard.spec.ts`: Expanded E2E test verifying launchpad tiles, 5-step navigation, and live edit propagation (`Z_EDITED_E2E_ADSO`) into Step 5 CSN output.
- **Tests added:** `pytest` (10/10 passed) and Playwright headless (`8/8 passed` across Phases 1–7).
- **SAP/CSN impact:** Local-only CSN compilation endpoint added; SAP S21 remains 100% strict read-only `GET`/`HEAD`.
- **UX impact:** Full SAP Fiori Horizon cockpit with editable `st.data_editor` column grid, editable naming/SQL inputs, and live downloadable `.csn.json`/`.sql` artifacts.
- **Known risk/follow-up:** None.

---

## [2026-11-26] Phases 2–7 — Live S21 OData Extractor, Repository, Graph, Classifier, CSN Generators & Streamlit Wizard
- **Problem:** Needed end-to-end live SAP S21 OData extraction, production repository persistence, Tarjan's SCC dependency planning, 7-path classification, CSN v1.0 generators (with SID suppression & ABAP rework flagging), and a decoupled Design Thinking Streamlit Wizard UI.
- **Changed:**
  - `api/sap/odata_client.py` & `api/sap/catalog_extractor.py`: Thread-safe OData HTTP client (GET/HEAD-only enforced via `SAPReadOnlyViolationError`) and live Gateway Catalog + EDMX `$metadata` extractor.
  - `extractors/t0_bw_scanner.py` & `api/routers/scan.py`: Live S21 OData inventory scanner (`scan_live_s21`) and `/api/v1/scan/*` endpoints.
  - `repository/schema.sql`, `repository/db_manager.py`, `api/routers/repository.py`: Idempotent column migrations, `phase_status` persistence table, `save_wave_schedule`, and `/api/v1/repository/*` endpoints.
  - `graph/t1_dependency_builder.py` & `api/routers/graph.py`: Tarjan's SCC cycle detection (`detect_cycles`), non-fatal back-edge severing, topological waves, and `/api/v1/graph/*` endpoints.
  - `graph/t2_classifier.py` & `api/routers/classify.py`: 7-Path heuristic scorer (1–5) covering `INFOCUBE`, `MULTIPROVIDER`, `ANALYSIS_AUTH`, and `/api/v1/classify/*` endpoints.
  - `generators/base_generator.py`, `t5_master_data.py`, `t6_transformation.py`, `t7_adso.py`, `api/routers/generate.py`: SID suppression, compounding composite keys, time-dependent attributes, `CONCATENATE`/`DATE_DIFF` transpilation, `COMPLEX_ABAP_ROUTINE` DB flagging, `*1`/`*2`/`*3` ADSO partitions, and `/api/v1/generate/*` endpoints.
  - `dashboard/app.py`: Decoupled Streamlit Wizard UI (zero direct engine imports; FastAPI-only via HTTP GET) with progressive disclosure, status-gated `→ Next Step` buttons, and CSN syntax-highlighted viewer + download.
  - `tests/test_phases_2_to_6.py` & `clean_code/playwright/test_phase2..7*.spec.ts`: Full pytest and headless Playwright E2E test suites.
- **Tests added:** `pytest` (10/10 passed) and Playwright headless (`8/8 passed` across Phases 1–7).
- **SAP/CSN impact:** Live S21 OData extraction (strictly read-only GET) generating valid CSN v1.0 artifacts in `output/`.
- **UX impact:** Full 6-step guided wizard UI with persisted DB progress and disabled-until-complete navigation gates.
- **Known risk/follow-up:** None for F1/F2/T12; ready for interactive use or F3 Task Chain / DAC / Reconciliation extensions.

---

## [2026-11-26] Phase 1 — API Foundation & Infrastructure
- **Problem:** Needed a decoupled FastAPI REST backend on port 8001 with typed `.env` configuration, strict `SAP_READ_ONLY` enforcement, shared DB dependency injection, and health verification against SQLite and live SAP S21.
- **Changed:**
  - `requirements.txt`: Added locked dependency manifest.
  - `api/__init__.py`, `api/routers/__init__.py`: Initialized API package structure.
  - `api/config.py`: Added pydantic-settings `Settings` with validator enforcing `sap_read_only=True`.
  - `api/dependencies.py`: Added cached `RepositoryManager` singleton dependency provider.
  - `api/routers/health.py`: Added `GET /api/v1/health` checking DB (`SELECT 1`) and SAP S21 TCP reachability (`192.168.1.55:8000`).
  - `api/main.py`: Configured FastAPI app, localhost CORS, global structured JSON exception handler, and Uvicorn runner.
  - `tests/test_api_phase1.py`: Added unit/integration tests for settings safety validator and `/api/v1/health`.
  - `clean_code/playwright/playwright.config.ts`, `clean_code/playwright/package.json`, `clean_code/playwright/test_phase1_api.spec.ts`: Added Playwright API test suite.
- **Tests added:** `pytest` (6/6 passed) and Playwright headless (`2/2 passed` against live Uvicorn on `127.0.0.1:8001`).
- **SAP/CSN impact:** No — read-only TCP reachability check only.
- **UX impact:** No — backend foundation for upcoming Streamlit wizard integration.
- **Known risk/follow-up:** Ready to proceed to Phase 2 (SAP S21 Live OData Extractor).

---

## [2026-11-26] Foundation Table Mapping Excel Workbook & Live SAP S21 Read-Only Verification
- **Problem:** Need for an authoritative technical mapping workbook bridging demo video actions to F1/F2/F3 SOP layers, listing all source SAP metadata tables, retrieval rationale, extraction protocols, downstream lineage, and Datasphere CSN / OData endpoints. Also required live connection verification against SAP system S21 under strict read-only safety guardrails.
- **Changed:**
  - `docs/BW_Morph_Foundation_Table_Mapping.xlsx`: Comprehensive 4-tab enterprise Excel workbook containing Architecture Alignment (Tab 1), Foundation Table Mapping (Tab 2: RSD*, RSO*, RSTRAN*, /BIC/A* physical tables to CSN categories), OData & Ingestion API Catalog (Tab 3: RFC, ADT, Gateway, and Datasphere REST/CLI endpoints), and S21 Live Verification Checklist (Tab 4).
  - `.env`: Configured local environment variables for SAP system S21 (`192.168.1.55`, SID `S21`, Client `200`, User `INT_SAMARTH`, ports 3200/3300/8000) with mandatory `SAP_READ_ONLY=TRUE` enforcement.
  - `clean_code/build_mapping_excel.py`: OpenPyXL script generating the formatted, styled 4-tab Excel workbook.
  - `extractors/s21_live_verifier.py`: Strictly read-only Python verifier probing SAP ICF, ADT, and OData Gateway Catalog service (`/sap/opu/odata/IWFND/CATALOGSERVICE;v=2/`), successfully returning HTTP 200 OK.
- **Tests added:** Executed `clean_code/build_mapping_excel.py` to compile the 4-tab Excel workbook; executed `extractors/s21_live_verifier.py` against live SAP host `192.168.1.55:8000`, confirming authentication and read-only access.
- **SAP/CSN impact:** Maps all 7 migration paths to CSN v1.0 data categories (`#DIMENSION`, `#FACT`, `#STAGING`, `#CUBE`, `#TEXT`), Task Chains, and Data Access Controls (DAC).
- **Known risk/follow-up:** System user `INT_SAMARTH` has full administrative authorization (`SAP_ALL`) on S21; strict read-only policy must remain permanently enabled across all extractor tools.

---

## [2026-11-26] Baseline Solution Architecture, Enterprise Diagrams & SOP Suite
- **Problem:** Need for an authoritative architectural blueprint, standard operating procedures (SOPs) across tiers F1, F2, and F3, an enterprise horizontal pipeline diagram with multi-format exports, and a senior developer rule hook for team collaboration and agent governance.
- **Changed:**
  - `clean_code/BW_Morph_Architecture_Horizontal.drawio`: Complete 5-swimlane horizontal architecture diagram (Source, F1, F2, F3, Target) with right-hand notes panel and legend on a 1920×1080 canvas.
  - `clean_code/BW_Morph_Architecture_Horizontal.svg`: High-resolution vector export with crisp typography (Segoe UI/Inter).
  - `clean_code/BW_Morph_Architecture_Horizontal.png`: 2x scale (3840×2160) ultra-high-definition rendered PNG via Chrome headless.
  - `docs/SOP_OVERVIEW.md`: Master SOP governance, roles, architectural hierarchy, and phase-gating exit criteria.
  - `docs/F1_FOUNDATION_LAYER_SOP.md`: Detailed SOP for T0 scanner, DuckDB metadata repository, T1 graph analysis, T2 complexity heuristics, and T3 wave traffic control (covering both BW/4HANA and BW 7.x).
  - `docs/F2_GENERATOR_TRANSLATOR_SOP.md`: Detailed SOP for T4 source systems, T5 InfoObjects (attributes, texts, surrogate SIDs, compounding), T6 transformations & ABAP AST transpiler, T7 ADSOs (inbound, active, change log), T8 CompositeProviders, and T9 BEx queries.
  - `docs/F3_GOVERNANCE_CONTROL_SOP.md`: Detailed SOP for T10 process/task chains & DAC, T11 reconciliation engine (row counts & SHA-256 metric sums), T12 Streamlit dashboard, and `@sap/datasphere-cli` deployment.
  - `.agents/rules/bw-morph-senior-dev-prompt.md`: Senior Migration Architect Hook & System Prompt modeled on the Transporter Portal rule, enforcing no unapproved Git pushes, plan-approval-execute-log discipline, and CSN v1.0 validation.
  - `TEMP_FILES.md`: Initialized scratch manifest tracking clean code and temporary files.
- **Tests added:** Validated diagram generation and Playwright headless 2x screenshot rendering; verified Markdown cross-links across all SOPs.
- **SAP/CSN impact:** Full architectural mapping established for Paths 1 through 7, covering SAP BW dictionary extraction to Datasphere CSN JSON models.
- **Known risk/follow-up:** Live SAP RFC connectivity tests to be conducted once on-premise connection parameters are provisioned.
