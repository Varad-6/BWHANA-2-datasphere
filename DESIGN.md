# Design System — BW Morph (Vibrant SAP Light-Mode Theme)

## Visitor Mode & Surface Ethos
- **Modes:**
  - **Page 1 (`Overview` / Landing):** `Persuade` — minimal single-screen entry point (`min-height: 100dvh`, centered `max-width: 45rem` / `720px`, `#F5F8FF` background with soft radial blue glow) showing only **`BW Morph`**, **`<h1>` Migrate SAP BW to SAP Datasphere with zero data movement.**, **`<p>` BW Morph reads your BW metadata read-only and builds a ready-to-import Datasphere package.**, and primary gradient **`Next: Select BW Objects →`** button (`#0B3C9E → #0A6CFF`, `min-height: 3.25rem`, `border-radius: 0.75rem`), fluid `clamp()` typography, zero scrollbar at `1366x768` and `75%–110%` zoom, and full-width mobile CTA (`< 37.5rem`).
  - **Page 2 (`Select Objects`) & Page 3 (`Migration Pipeline`):** `Operate` — fluid, 100%-screen-adaptive light-mode workspace without any sidebar clutter (`max-width: min(95vw, 82rem)` on Page 2, `min(95vw, 76rem)` on Page 3, `clamp()` spacing and table heights, and automatic `@media (max-width: 48rem)` column wrapping); each sub-page opens with a top-left **`← Back`** button. Page 2 places **`← Back`**, **`Sync, Explore & Export with Ease`**, and **`Next: Migration Pipeline →`** across the top bar so Sync, Filter, Search, and `Select BW Object` stay cleanly above the fold on `1366x768` laptops.
- **Light Mode Only:** Enforced across `.streamlit/config.toml` (`base = "light"`) and CSS tokens. Zero raster `<img>` assets and zero decorative emojis.

## Color Tokens (Vibrant SAP Fiori / Datasphere Light Palette)
- **Canvas (`--bg-canvas`):** `#F4F8FF` (bright ice-white/blue background)
- **Elevated Surface (`--bg-surface`):** `#FFFFFF` (cards, tables, code panes, dropdowns)
- **Tinted Control & Sidebar Surface (`--bg-tint`):** `#E6F0FF` (left sidebar, secondary buttons, sticky table headers, tab rails)
- **Primary Accent (`--accent`):** `#0066FF` (primary CTAs, active navigation, active tab underline, **blue field-selection checkboxes**); hover `#0052CC`; deep sapphire gradient `#003E9C → #0066FF → #2589FF`
- **Semantic Success (`--ok-bg`):** `#D3F5E0` (verified / PASS / read-only ready status badges), border `#8FDCAE`, text `#0D542B`
- **Semantic Warning (`--warn-bg`):** `#FFF8EB`, border `#F3D19E`, text `#7C4A03`
- **Semantic Fail:** `#FEF2F2`, border `#FECACA`, text `#991B1B`
- **Borders:** `#C7DCF8` (`--border`) & `#96BDF2` (`--border-strong`)
- **Primary Ink (`--ink`):** `#0F172A`; secondary `#334155`

## 3-Page Layout & Anti-Clutter Architecture
- **Navigation & Top Header:** Minimalist linear flow with no persistent sidebar and no multi-page header bars — **Page 1** (`Next: Select BW Objects →`) → **Page 2** (`← Back` top-left ... `Next: Migration Pipeline →`) → **Page 3** (`← Back` top-left ... Steps 1–5).
- **Page 1 (`Overview`):** Sidebar and top chrome hidden; single centered viewport (`100dvh`, `max-width: 45rem`, relative units & `clamp()` only), `BW Morph` brand mark, `<h1>` headline (`#0B1F44`), `<p>` description (`#5B6B82`), and **`Next: Select BW Objects →`** CTA.
- **Page 2 (`Select Objects`):** Centered `min(95vw, 82rem)` adaptive layout with top bar (`← Back` | `Sync, Explore & Export with Ease` | `Next: Migration Pipeline →`), 4-column Sync bar, `@st.cache_data` metadata filtering, fluid-height `.ms-table`, and bottom SAP blue wave.
- **Page 3 (`Migration Pipeline`):** Top-left `← Back` + adaptive **`min(95vw, 76rem)`** 5-step connected pipeline (Step 1 direct SVG flow without node-picker/banner clutter; Step 2 `Base Storage Layer` with object title + physical table + blue-tick column selector; Step 3 `#CUBE` views without target-namespace input; Step 4 BEx Query Measures/Rows/Variables without OLAP scorecard; Step 5 Validate & Deliver).
