# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

- **SAP BW & Datasphere Architects / Migration Engineers:** Discover legacy SAP BW flows, inspect table-to-report column lineage, customize target names/filters, validate OLAP readiness, and export verified CSN/SQL/package bundles.
- **Enterprise Delivery & Governance Teams:** Review dependency impact, read-only SAP safety posture, pre-import quality gates, and audit-ready flow diagrams before importing into SAP Datasphere.

## Product Purpose

BW Morph automates end-to-end metadata discovery, lineage inspection, modeling review, quality validation, and cloud-ready CSN v2.0 / Pure-SELECT SQL / `.zip` bundle delivery from SAP BW 7.x / BW on HANA / BW/4HANA into SAP Datasphere — without modifying live SAP systems or extracting business row data.

## Positioning

Unlike shell-only migration utilities that decouple BEx queries from upstream ETL and require manual re-wiring, BW Morph wires the entire BW stack (`DataSource -> Transformation -> InfoSource -> ADSO -> CompositeProvider -> BEx Query -> Analytic Model`) into a single pre-validated, self-contained `.csn.json` and `.zip` deliverable.

## Operating Context

- **Decoupled Architecture:** Streamlit frontend (`dashboard/app.py` on port `8501`) communicates exclusively via REST with FastAPI (`api/main.py` on port `8001`). Zero direct imports from `extractors/`, `generators/`, `graph/`, or `repository/` in UI code.
- **Strictly Read-Only SAP Posture:** Live SAP OData/ADT (`api/sap/odata_client.py`) permits only HTTP `GET`/`HEAD`, and SAP HANA dictionary queries (`api/sap/hana_bw_client.py`) permit only `SELECT`/`WITH` metadata reads. Offline `.zip` and Eclipse BWMT `.hcpr`/`.ele` import are supported when SAP LAN/VPN is unavailable.
- **Target Import Model:** Customers import exported `.csn.json` or `.zip` packages manually in SAP Datasphere Data Builder (no direct Datasphere CLI deployment push from the UI).

## Capabilities and Constraints

- **3-Page Guided Flow & 5-Step Connected Pipeline:**
  - **Page 1 (`Overview` / Landing):** Introduces BW Morph, shows the SAP BW-to-Datasphere migration walkthrough/video showcase, and routes cleanly to Object Selection.
  - **Page 2 (`Select Objects`):** Left sidebar houses SAP Sync / `.zip` & BWMT XML tools and navigation; main workspace filters by BW Object Type, lists repository objects cleanly, and opens the selected scenario in Page 3.
  - **Page 3 (`Migration Pipeline`):** Full-width 5-step connected pipeline (`1. BW Explorer & Flow` → `2. Sources & ADSOs` → `3. Views (#CUBE)` → `4. BEx Analytic Model` → `5. Validate & Deliver`) with persistent left-sidebar navigation back to Object Selection:
    1. `1. BW Explorer & Flow` (SVG flow diagram, Dependency vs. Data mode, Upstream Lineage vs. Downstream Impact, column-level trace, Save Flow, Export SVG, field matrix, build order, architecture mapping)
    2. `2. Sources & ADSOs` (ADSO `*1`/`*2`/`*3` topology, column inclusion/rename propagation, linked InfoObjects & DataSources)
    3. `3. Views (#CUBE)` (feeding Transformations and CompositeProvider `flattened_cte` / `multi_view` virtual views inheriting Step 2 edits)
    4. `4. BEx Analytic Model` (`kind: "analyticModel"`, OLAP Readiness compatibility scorecard, rows, CKF/RKF measures, variables/filters)
    5. `5. Validate & Deliver` (Primary `.zip` package download, complete CSN bundle download, Pure SELECT SQL download, pre-import quality gates including strict `EN` language compatibility, entity summary, delivery confirmation)
- **Strict Constraints:** Zero leaked SAP credentials in UI/logs; zero raster/decorative images; zero direct pipeline imports in `dashboard/app.py`; maintain full compatibility with FastAPI contracts and Playwright E2E test suites in `clean_code/playwright/`.

## Product Principles

1. **Zero Live-SAP Risk:** Every scan, inspect, and validation step is read-only and non-destructive.
2. **Table-First Clarity:** Metadata, schemas, quality gates, compatibility breakdowns, and lineage traces belong in structured scannable tables rather than prose paragraphs or raw JSON dumps.
3. **Viewport-Fit Flow:** Multi-tier scenarios stay scannable via tabs, compact strips, and capped scrollable tables instead of long vertical page stacks.
4. **Evidence-Backed Delivery:** Pre-import quality gates and readiness scores visibly prove package integrity before download.
