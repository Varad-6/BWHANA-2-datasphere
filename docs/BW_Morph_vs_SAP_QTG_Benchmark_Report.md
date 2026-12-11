# Competitive Architecture Benchmark: SAP Query Template Generator (QTG) vs. BW Morph

**Document Type:** Architecture & Product Benchmark Brief (Team Shareable)  
**Date:** December 4, 2026  
**Reference Session:** [Query Template Generator for SAP Business Data Cloud — Accelerating Your BW Query Migration](https://www.youtube.com/live/llTz3dcXgSU) (`llTz3dcXgSU`, Dec 3, 2026, 52:30)  
**Presenters:** Sandy Tran (Product Manager, SAP) & Tania Dinnendahl (SAP Global User Groups)  
**Project Scope:** BW Morph — SAP BW / BW/4HANA to SAP Datasphere Automated Migration Accelerator  

---

## Executive Summary

SAP's **Query Template Generator (QTG)** focuses on translating individual BW Queries into **Analytic Model, Fact View, and Dimension templates** for SAP Business Data Cloud / Datasphere. While strong on BEx OLAP semantics and native OAuth space deployment, QTG **stops at query metadata shells** — requiring separate Data Product Generator (`DPG`) pipelines, manual model relinking in Data Builder, and newer BW 7.5 SP26+ / BW/4HANA Private Cloud Edition baselines with TCI `4.0+` SAP Notes.

By contrast, **BW Morph** already automates the **entire upstream BW stack** (`DataSource -> Transformation -> InfoSource -> Transformation -> ADSO -> CompositeProvider -> BEx Consumption View`) into **one pre-wired, self-contained CSN v2.0 package** using strictly read-only metadata access (HTTP `GET`, HANA `SELECT`, and offline `.zip`/BWMT XML).

Adopting four targeted enhancements inspired by SAP QTG and Datasphere Impact & Lineage Analysis — **Column-Level Lineage & Impact Graphs (with saved SVG/JSON)**, **Deep RKF/Exception-Aggregation/Hierarchy compilation**, **Target Space Dimension Reuse**, and **Wave-Ordered `@sap/datasphere-cli` Deployment Scripts** — positions BW Morph ahead of SAP's native tooling for end-to-end BW modernization.

---

## 1. What SAP Demonstrated (`llTz3dcXgSU` / `RSDWCTG_ADMIN`)

### 1.1 Architecture & Workflow of SAP Query Template Generator (QTG)
1. **Query-Centric Metadata Translation (No Data Movement)**:
   - Runs via SAP GUI transaction **`RSDWCTG_ADMIN`** or Eclipse **BW Modeling Tools (BWMT 1.27+)**.
   - Requires **SAP BW 7.5 SP26+** or **BW/4HANA 2021 SP04+ / 2023+ (Private Cloud Edition)**, SAP Note **`3590400`** / TCI `4.0+`, `S_ADT_RES` authorizations, and task list **`SAP_BW_BDC_CONFIGURATION`** for OAuth 2.0 connectivity to a Datasphere HANA Space.
2. **Constellation Generated in SAP Datasphere**:
   - **Dimensions (`#DIMENSION` + Texts + Hierarchies)** from InfoObjects — checks the target Datasphere Space and **reuses compatible existing Dimensions** instead of duplicating them.
   - **Fact View** representing the underlying InfoProvider.
   - **Analytic Model (`@Analytics`)** mapping Rows, Key Figures, Calculated/Restricted Key Figures, Exception Aggregations, Structures, and Variables.
   - Enforces **language matching (`LANGU`)** between source BW metadata and the target Datasphere Space.
3. **Known SAP QTG Gaps & Limitations**:
   - **No Upstream ETL / Transformations**: QTG produces disconnected query/fact templates only; customers must separately configure **Data Product Generator (DPG)** and **manually relink** generated models in Datasphere Data Builder.
   - **Naming Collisions & GUIDs**: Combining QTG and DPG causes mismatches between leading-zero Dimensions (`0CUSTOMER`) and unprefixed/`/BIC/` tables, and missing technical names can surface raw **GUIDs** in columns.
   - **Unsupported Complex Features**: Advanced **Cell References** and custom **Customer Exit variables** still require manual rework.
4. **How SAP Datasphere Visualizes Lineage (*Impact and Lineage Analysis*)**:
   - **Two Analysis Modes**: *Dependency Analysis* (structural links, Dimensions, Associations, Data Access Controls) vs. *Data Analysis* (physical data flow and transformations).
   - **Bidirectional Tracing**: *Upstream Lineage* (data provenance to base tables) vs. *Downstream Impact* (identifying views/Analytic Models impacted by a table or column edit).
   - **Column-Level Lineage**: Selecting an individual field highlights its exact column-by-column transformation path end-to-end.

---

## 2. Side-by-Side Comparison: SAP QTG vs. BW Morph

| Capability | SAP Query Template Generator (`QTG`) | BW Morph Current State (`api/`, `generators/`, `dashboard/app.py`) |
| :--- | :--- | :--- |
| **Upstream ETL & Transformations** | **None** (Query -> Fact shell only; requires DPG + manual relinking) | **Full stack wired automatically**: `DataSource` → `TRFN` → `InfoSource` → `TRFN` → `ADSO` (`*1/*2/*3`) → `HCPR` → `BEx View` |
| **BW Prerequisites** | Needs BW 7.5 SP26+ / BW/4HANA PCE + TCI 4.0 notes | **Zero BW transports/notes needed**: strictly read-only HTTP `GET` + HANA `SELECT` + `.zip` / BWMT XML |
| **Zero Manual Relinking** | Manual relinking required in Data Builder | **Self-contained CSN v2.0 bundle** validated by `/api/v1/generate/validate` for missing tables & columns |
| **Dimension Reuse Check in Space** | Checks target Datasphere Space and reuses existing Dimensions | Always emits all scoped InfoObjects in CSN (no target-Space inventory check yet) |
| **BEx Query Advanced OLAP** | Structures, Exception Aggregation, RKF filters, Hierarchies | Basic CKF (`transpile_bex_formula`), Variables (`CUSTOMER_EXIT` warning), base columns; **RKF `CASE WHEN`, dual structures, and Hierarchy views are not yet compiled into SQL/CSN** |
| **Graph & Column Lineage in UI** | Dependency vs. Data mode, Upstream vs. Downstream Impact, **interactive Column-Level Lineage** | Object-level SVG flow (`_build_flow_svg`) + flat Field Matrix tab; **no clickable column trace, no Impact toggle, no persisted graph export** |
| **Deployment Push to Datasphere** | Direct OAuth push (`RSDWCTG_ADMIN`) + Language check | Manual CSN/SQL/`.zip` download (no wave-ordered `@sap/datasphere-cli` push script yet) |

---

## 3. Architectural Diagram: End-to-End Scope Comparison

```mermaid
flowchart LR
    subgraph BW["SAP BW / BW/4HANA Source Landscape"]
        DS["DataSource (RSDS)"] --> TR1["Transformation 1"] --> IS["InfoSource (TRCS)"] --> TR2["Transformation 2"] --> ADSO["ADSO (*1/*2/*3)"] --> HCPR["CompositeProvider (HCPR)"] --> BEX["BEx Query + InfoObjects"]
    end

    QTG["SAP QTG Covers Only BEx + Fact Shell + Dimensions"] -.-> HCPR
    QTG -.-> BEX

    BWM["BW Morph Covers Complete Stack + Zero-Gap CSN + Validation"] ==> DS
    BWM ==> BEX
```

---

## 4. Recommended Implementation Roadmap for BW Morph

| Priority | Enhancement | What It Adds to BW Morph | Target Modules |
| :--- | :--- | :--- | :--- |
| **P0 (UX & Lineage)** | **Interactive Column-Level Lineage, Impact Mode & Saved Flows** | Add *Dependency vs. Data* toggle, *Upstream vs. Downstream Impact* view, clickable column path highlighting inside the SVG flow, and 1-click **Save/Export Flow SVG & Lineage JSON** (persisted in `metadata_repo.db` and `.zip`). | [api/routers/graph.py](file:///C:/Users/Varad/Documents/GitHub/BWHANA-2-datasphere/api/routers/graph.py), [dashboard/app.py](file:///C:/Users/Varad/Documents/GitHub/BWHANA-2-datasphere/dashboard/app.py), [extractors/package_archive.py](file:///C:/Users/Varad/Documents/GitHub/BWHANA-2-datasphere/extractors/package_archive.py) |
| **P1 (OLAP Fidelity)** | **RKF `CASE WHEN`, Exception Agg & Query Compatibility Scorecard** | Compile `RSZRANGE`/`RSZSELECT` Restricted Key Figures to `CASE WHEN`, map `AGGREXC`/`AGGRCHA` in Analytic Model CLI CSN, add `#HIERARCHY` entities, and display a pre-migration feature compatibility scorecard. | [extractors/bw_dict_parser.py](file:///C:/Users/Varad/Documents/GitHub/BWHANA-2-datasphere/extractors/bw_dict_parser.py), [generators/t9_analytic_model.py](file:///C:/Users/Varad/Documents/GitHub/BWHANA-2-datasphere/generators/t9_analytic_model.py), [generators/t5_master_data.py](file:///C:/Users/Varad/Documents/GitHub/BWHANA-2-datasphere/generators/t5_master_data.py) |
| **P2 (Governance)** | **Target Space Reuse & Naming Harmonizer** | Let users supply existing Space Dimension names to skip re-import collisions, plus a consistent `0*`/`/BIC/*` prefix normalizer across Dimensions, ADSOs, and Views. | [api/routers/generate.py](file:///C:/Users/Varad/Documents/GitHub/BWHANA-2-datasphere/api/routers/generate.py), [generators/base_generator.py](file:///C:/Users/Varad/Documents/GitHub/BWHANA-2-datasphere/generators/base_generator.py) |
| **P2 (Automation)** | **Language Gate & `@sap/datasphere-cli` Wave Deploy Script** | Add BW-to-Space language check (`LANGUAGE_CODE`) in Step 5 Validation and bundle a wave-ordered `deploy_datasphere.ps1` / `.sh` script inside `.zip` exports. | [api/routers/generate.py](file:///C:/Users/Varad/Documents/GitHub/BWHANA-2-datasphere/api/routers/generate.py), [extractors/package_archive.py](file:///C:/Users/Varad/Documents/GitHub/BWHANA-2-datasphere/extractors/package_archive.py) |
