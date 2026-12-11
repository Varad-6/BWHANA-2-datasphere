"""F2 CSN Generators Router (Paths 2, 3, 4) + Custom Editable CSN/SQL Compiler."""

import json
import os
import re
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel

from api.dependencies import get_db
from extractors.package_archive import export_bwmorph_zip
from generators.base_generator import BaseCSNGenerator
from generators.t5_master_data import MasterDataMigrator
from generators.t6_transformation import TransformationTranslator
from generators.t7_adso import ADSODataMigrator
from generators.t8_composite_provider import CompositeProviderCompiler
from generators.t9_analytic_model import AnalyticModelMigrator
from generators.bundle_exporter import DatasphereBundleExporter
from repository.db_manager import RepositoryManager

router = APIRouter(prefix="/generate", tags=["T5-T7: CSN Generators"])


class EditableColumn(BaseModel):
    include: bool = True
    source_field: str
    target_column: str
    csn_type: str = "cds.String"
    length: int = 30
    scale: int = 0
    is_key: bool = False
    label: str = ""


class CompileCustomRequest(BaseModel):
    space_name: str = ""
    target_name: str
    source_name: str = ""
    description: str = ""
    analytics_category: str = "#DIMENSION"
    include_text_entity: bool = False
    include_changelog_entity: bool = False
    sql_where: str = ""
    columns: List[EditableColumn]


def _save_csn_output(filename: str, payload: Any) -> str:
    os.makedirs("output", exist_ok=True)
    path = os.path.join("output", filename)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
    return path


@router.get("/path2")
def generate_path2_infoobjects(db: RepositoryManager = Depends(get_db)) -> Dict[str, Any]:
    """Generate CSN v1.0 document for all Path 2 (InfoObject) objects."""
    db.set_phase_status("T5", "RUNNING")
    try:
        migrator = MasterDataMigrator(db)
        csn = migrator.convert_all_path2_objects()
        out_path = _save_csn_output("path2_infoobjects_csn.json", csn)
        summary = {"entities_count": len(csn.get("definitions", {})), "output_file": out_path}
        db.set_phase_status("T5", "COMPLETED", summary=summary)
        return {"phase": "T5", "status": "completed", **summary, "csn": csn}
    except Exception as exc:
        db.set_phase_status("T5", "ERROR", summary={"error": str(exc)})
        raise


@router.get("/path3")
def generate_path3_transformations(db: RepositoryManager = Depends(get_db)) -> Dict[str, Any]:
    """Transpile all Path 3 Transformations and ABAP routines to Datasphere SQL Views."""
    db.set_phase_status("T6", "RUNNING")
    try:
        translator = TransformationTranslator(db)
        tr_objs = db.get_objects_by_path("Path 3")
        results: List[Dict[str, Any]] = []
        warnings_total = 0
        for tr in tr_objs:
            res = translator.translate_transformation(tr["tech_name"])
            warnings_total += len(res["warnings"])
            results.append({"tran_id": tr["tech_name"], **res})

        out_path = _save_csn_output("path3_transformations_csn.json", [r["csn"] for r in results])
        summary = {
            "transformations_count": len(results),
            "warnings_count": warnings_total,
            "output_file": out_path,
        }
        db.set_phase_status("T6", "COMPLETED", summary=summary)
        return {"phase": "T6", "status": "completed", **summary, "results": results}
    except Exception as exc:
        db.set_phase_status("T6", "ERROR", summary={"error": str(exc)})
        raise


@router.get("/path4")
def generate_path4_adsos(db: RepositoryManager = Depends(get_db)) -> Dict[str, Any]:
    """Generate CSN Local Table definitions for all Path 4 (ADSO) objects."""
    db.set_phase_status("T7", "RUNNING")
    try:
        migrator = ADSODataMigrator(db)
        adso_objs = db.get_objects_by_path("Path 4")
        csns = [migrator.convert_adso(a["tech_name"]) for a in adso_objs]
        out_path = _save_csn_output("path4_adsos_csn.json", csns)
        summary = {"adsos_count": len(csns), "output_file": out_path}
        db.set_phase_status("T7", "COMPLETED", summary=summary)
        return {"phase": "T7", "status": "completed", **summary, "csns": csns}
    except Exception as exc:
        db.set_phase_status("T7", "ERROR", summary={"error": str(exc)})
        raise


@router.get("/path5")
def generate_path5_composite_providers(db: RepositoryManager = Depends(get_db)) -> Dict[str, Any]:
    """Compile all Path 5 (CompositeProvider / HCPR) multi-layer Join/Union trees into CSN."""
    compiler = CompositeProviderCompiler(db)
    hcpr_objs = db.get_objects_by_path("Path 5")
    results: List[Dict[str, Any]] = []
    for h in hcpr_objs:
        try:
            res = compiler.compile_composite_provider(h["tech_name"])
            results.append(res)
        except Exception as exc:
            results.append({"tech_name": h["tech_name"], "error": str(exc)})

    out_path = _save_csn_output("path5_hcprs_csn.json", [r.get("csn") for r in results if "csn" in r])
    return {
        "phase": "Path 5",
        "status": "completed",
        "composite_providers_count": len(results),
        "output_file": out_path,
        "results": results,
    }


@router.get("/path6")
def generate_path6_analytic_models(db: RepositoryManager = Depends(get_db)) -> Dict[str, Any]:
    """Compile all Path 6 (BEx Query / HANA View) objects into Datasphere Analytic Models."""
    migrator = AnalyticModelMigrator(db)
    csn = migrator.convert_all_path6_queries()
    out_path = _save_csn_output("path6_analytic_models_csn.json", csn)
    return {
        "phase": "Path 6",
        "status": "completed",
        "analytic_models_count": len(csn.get("definitions", {})),
        "output_file": out_path,
        "csn": csn,
    }


@router.get("/bundle")
def generate_master_csn_bundle(db: RepositoryManager = Depends(get_db)) -> Dict[str, Any]:
    """Generate self-contained All-in-One Master CSN Package (.csn.json) containing all paths."""
    exporter = DatasphereBundleExporter(db)
    bundle_res = exporter.build_master_bundle()
    return {
        "status": "completed",
        "bundle_file": bundle_res["output_file"],
        "total_entities": bundle_res["total_entities"],
        "breakdown": bundle_res["breakdown"],
        "csn": bundle_res["csn"],
    }


@router.get("/object/{tech_name}")
def generate_single_object(
    tech_name: str,
    db: RepositoryManager = Depends(get_db),
) -> Dict[str, Any]:
    """Generate CSN / SQL / Task Chain artifact for any BW object (Paths 1-7)."""
    obj = db.get_object(tech_name)
    if not obj:
        raise HTTPException(status_code=404, detail=f"Object '{tech_name}' not found")

    path = obj.get("migration_path")
    meta = obj.get("raw_metadata", {})
    base = BaseCSNGenerator(space_name="")

    if path == "Path 2":
        csn_doc = MasterDataMigrator(db).convert_infoobject(tech_name)
        base.attach_main_lineage_view(csn_doc, tech_name)
        return {"tech_name": tech_name, "csn": csn_doc}
    if path == "Path 3":
        res = TransformationTranslator(db).translate_transformation(tech_name)
        base.attach_main_lineage_view(res["csn"], tech_name)
        return {"tech_name": tech_name, **res}
    if path == "Path 4":
        csn_doc = ADSODataMigrator(db).convert_adso(tech_name)
        base.attach_main_lineage_view(csn_doc, tech_name)
        return {"tech_name": tech_name, "csn": csn_doc}

    if path == "Path 1":
        translator = TransformationTranslator(db)
        csn = translator.create_csn_document(translator.build_staging_entity_definition(obj))
        base.attach_main_lineage_view(csn, tech_name)
        db.update_status(tech_name, "GENERATED")
        return {"tech_name": tech_name, "csn": csn}

    if path == "Path 5":
        compiler = CompositeProviderCompiler(db)
        res = compiler.compile_composite_provider(tech_name)
        base.attach_main_lineage_view(res["csn"], tech_name)
        db.update_status(tech_name, "GENERATED")
        return res

    if path == "Path 6":
        migrator = AnalyticModelMigrator(db)
        res = migrator.convert_query(tech_name)
        base.attach_main_lineage_view(res["csn"], tech_name)
        db.update_status(tech_name, "GENERATED")
        return res

    if path == "Path 7":
        task_chain = {
            "name": tech_name,
            "description": obj.get("description", tech_name),
            "tasks": meta.get("steps", [{"step_id": 1, "task_type": "DATA_FLOW", "task_name": f"RUN_{tech_name}"}]),
        }
        db.update_status(tech_name, "GENERATED")
        return {"tech_name": tech_name, "csn": task_chain}

    raise HTTPException(status_code=400, detail=f"Unsupported migration path '{path}' for {tech_name}")


class ValidateArtifactRequest(BaseModel):
    tech_name: str
    csn: Dict[str, Any]
    sql: str = ""
    source_languages: List[str] = []


class DeliverArtifactRequest(BaseModel):
    tech_name: str
    target_name: str
    csn: Dict[str, Any]
    sql: str = ""


@router.post("/validate")
def validate_generated_artifact(req: ValidateArtifactRequest) -> Dict[str, Any]:
    """Validate Datasphere CSN v2.0 schema, CQN queries, namespace safety, SID suppression, keys, and Pure-SELECT SQL."""
    checks: List[Dict[str, Any]] = []
    csn = req.csn or {}
    defs = csn.get("definitions", {})

    has_v2 = str(csn.get("$version", "")).strip() == "2.0"
    has_v1 = csn.get("$schema") == "https://sap.com/csn/v1"
    checks.append({
        "name": "SAP Datasphere CSN v2.0 Envelope",
        "passed": (has_v2 or has_v1) and bool(defs),
        "message": (
            "Valid Datasphere CSN v2.0 envelope and non-empty definitions."
            if (has_v2 and defs)
            else ("Valid legacy CSN v1 envelope and definitions." if (has_v1 and defs) else "Missing $version='2.0' (or $schema) or definitions.")
        ),
    })

    sap_ns_bad = [k for k in defs.keys() if k.upper().startswith("SAP_")]
    checks.append({
        "name": "No Reserved SAP_* Namespace",
        "passed": len(sap_ns_bad) == 0,
        "message": "Clean Active Space naming." if not sap_ns_bad else f"Blocked reserved namespace: {sap_ns_bad}",
    })

    sid_hits: List[str] = []
    missing_pk: List[str] = []
    empty_entities: List[str] = []
    dangling_refs: List[str] = []
    bad_queries: List[str] = []
    for ent_name, ent in defs.items():
        if not isinstance(ent, dict):
            continue
        elems = ent.get("elements", {})
        kind = ent.get("kind", "entity")
        if kind != "analyticModel" and not elems:
            empty_entities.append(ent_name)
        for fname, fdef in elems.items():
            if BaseCSNGenerator.is_sid_field(fname):
                sid_hits.append(f"{ent_name}.{fname}")
            if isinstance(fdef, dict):
                if fdef.get("type") == "cds.Association":
                    tgt = fdef.get("target")
                    if not tgt or tgt not in defs:
                        dangling_refs.append(f"{ent_name}.{fname} -> missing target '{tgt}'")
                comm_txt = fdef.get("@Common.Text")
                if isinstance(comm_txt, dict) and "=" in comm_txt:
                    ref_path = str(comm_txt["="]).split(".")
                    if len(ref_path) == 2 and ref_path[0] in elems:
                        assoc_tgt = elems[ref_path[0]].get("target")
                        tgt_elems = defs.get(assoc_tgt, {}).get("elements", {})
                        if assoc_tgt not in defs or ref_path[1] not in tgt_elems:
                            dangling_refs.append(f"{ent_name}.{fname} @Common.Text -> missing '{assoc_tgt}.{ref_path[1]}'")
        cat = ent.get("@Analytics.dataCategory", "")
        if cat in ("#DIMENSION", "#FACT", "#CUBE", "#STAGING") or ent_name.upper().endswith("_CHANGELOG"):
            if elems and not any(isinstance(v, dict) and v.get("key") is True for v in elems.values()):
                missing_pk.append(ent_name)
        if "query" in ent:
            q_obj = ent["query"]
            if not isinstance(q_obj, dict) or not any(k in q_obj for k in ("SELECT", "SET")):
                bad_queries.append(ent_name)
            else:
                def _extract_from_sources(frm: Any, src_out: List[str], alias_out: Dict[str, str]) -> None:
                    if not isinstance(frm, dict):
                        return
                    if "ref" in frm:
                        sname = ".".join(frm["ref"]) if isinstance(frm["ref"], list) else str(frm["ref"])
                        if sname:
                            src_out.append(sname)
                            if frm.get("as"):
                                alias_out[str(frm["as"])] = sname
                    elif "join" in frm:
                        for arg in frm.get("args", []):
                            _extract_from_sources(arg, src_out, alias_out)
                    elif "SELECT" in frm or "SET" in frm:
                        _validate_cqn_node(frm)

                def _validate_cqn_node(qnode: Any) -> None:
                    if not isinstance(qnode, dict):
                        return
                    if "SET" in qnode:
                        for arg in qnode["SET"].get("args", []):
                            _validate_cqn_node(arg)
                        return
                    if "SELECT" in qnode:
                        sel = qnode["SELECT"]
                        sources: List[str] = []
                        alias_map: Dict[str, str] = {}
                        _extract_from_sources(sel.get("from"), sources, alias_map)
                        for s_ent in sources:
                            if s_ent not in defs:
                                dangling_refs.append(f"{ent_name} query.from -> missing entity '{s_ent}'")
                        for col in sel.get("columns", []) or []:
                            if not isinstance(col, dict) or "ref" not in col:
                                continue
                            ref_arr = col.get("ref") or []
                            if len(ref_arr) == 1 and len(sources) == 1 and sources[0] in defs:
                                tgt_elems = defs[sources[0]].get("elements", {})
                                if ref_arr[0] not in tgt_elems:
                                    dangling_refs.append(f"{ent_name} query.column -> missing '{sources[0]}#{ref_arr[0]}'")
                            elif len(ref_arr) == 2 and ref_arr[0] in alias_map and alias_map[ref_arr[0]] in defs:
                                s_target = alias_map[ref_arr[0]]
                                tgt_elems = defs[s_target].get("elements", {})
                                if ref_arr[1] not in tgt_elems:
                                    dangling_refs.append(f"{ent_name} query.column -> missing '{s_target}#{ref_arr[1]}'")

                _validate_cqn_node(q_obj)

        # Datasphere v2.0 kind="analyticModel" source.ref OR legacy @Analytics.baseModel check
        if kind == "analyticModel":
            src_ref = ((ent.get("source") or {}).get("ref") or [])
            src_target = ".".join(src_ref) if isinstance(src_ref, list) and src_ref else None
            if src_target and src_target not in defs:
                dangling_refs.append(f"{ent_name} source.ref -> missing '{src_target}'")
            elif src_target and src_target in defs:
                src_elems = defs[src_target].get("elements", {})
                if not src_elems:
                    dangling_refs.append(f"{ent_name} source.ref -> empty source entity '{src_target}'")
        base_model = ent.get("@Analytics.baseModel")
        if ent.get("@Analytics.analyticModel") and base_model and base_model not in defs:
            dangling_refs.append(f"{ent_name} @Analytics.baseModel -> missing '{base_model}'")

    checks.append({
        "name": "Structured CQN Query AST",
        "passed": len(bad_queries) == 0,
        "message": (
            "All view entities use structured CSN CQN (SELECT/SET) AST."
            if not bad_queries
            else f"View entities have non-CQN raw string query: {bad_queries}"
        ),
    })
    checks.append({
        "name": "Zero Surrogate SID Propagation",
        "passed": len(sid_hits) == 0,
        "message": "Natural business keys only." if not sid_hits else f"SID fields found: {sid_hits}",
    })
    pk_issues = []
    if empty_entities:
        pk_issues.append(f"Empty entities with 0 elements: {empty_entities}")
    if missing_pk:
        pk_issues.append(f"Missing key in: {missing_pk}")
    checks.append({
        "name": "Primary Key Integrity",
        "passed": len(empty_entities) == 0 and len(missing_pk) == 0,
        "message": "All entities are non-empty and Dimension/Fact/Cube/Staging/ChangeLog entities define primary keys." if not pk_issues else "; ".join(pk_issues),
    })
    checks.append({
        "name": "Self-Contained Association Integrity",
        "passed": len(dangling_refs) == 0,
        "message": "All cds.Association, @Common.Text, and Analytic Model source references exist inside CSN." if not dangling_refs else f"Dangling references: {dangling_refs}",
    })

    sql_text = req.sql or ""
    manual_rework = "MANUAL REWORK REQUIRED" in sql_text
    has_cte_with = bool(re.match(r"^\s*WITH\b", sql_text, re.IGNORECASE))
    checks.append({
        "name": "SQL & ABAP Readiness",
        "passed": (not manual_rework) and (not has_cte_with),
        "message": (
            "Clean Pure SELECT SQL View (Zero WITH CTEs)."
            if (not manual_rework and not has_cte_with)
            else ("Contains /* MANUAL REWORK REQUIRED */ block needing review." if manual_rework else "Contains WITH CTE clause rejected by Datasphere SQL View Editor.")
        ),
    })

    # Strict EN Source-to-Space Language Compatibility Gate
    bad_text_lang_entities: List[str] = []
    for dk, dv in defs.items():
        if isinstance(dv, dict) and dv.get("@Analytics.dataCategory") == "#TEXT":
            elems = dv.get("elements", {})
            if "LANGUAGE_CODE" not in elems and "LANGU" not in elems:
                bad_text_lang_entities.append(dk)
    src_langs = [str(lg).upper().strip() for lg in (req.source_languages or []) if str(lg).strip()]
    has_english = (not src_langs) or any(lg in ("E", "EN") for lg in src_langs)
    lang_passed = has_english and (len(bad_text_lang_entities) == 0)
    checks.append({
        "name": "Source-to-Space Language Compatibility (EN)",
        "passed": lang_passed,
        "message": (
            "Strict EN target Space compatibility verified (English labels & LANGUAGE_CODE key enforced)."
            if lang_passed
            else (
                f"Source BW languages {src_langs} lack English ('E'/'EN') required by target Datasphere Space."
                if not has_english
                else f"Text entities missing LANGUAGE_CODE key: {bad_text_lang_entities}"
            )
        ),
    })

    all_passed = all(c["passed"] for c in checks)
    return {"valid": all_passed, "checks": checks}


@router.post("/deliver")
def deliver_generated_artifact(
    req: DeliverArtifactRequest,
    db: RepositoryManager = Depends(get_db),
) -> Dict[str, Any]:
    """Save validated CSN & SQL artifacts to output/ and mark object VALIDATED in repository."""
    csn_file = _save_csn_output(f"{req.target_name}.csn.json", req.csn)
    sql_file = ""
    if req.sql.strip():
        os.makedirs("output", exist_ok=True)
        sql_file = os.path.join("output", f"{req.target_name}.sql")
        with open(sql_file, "w", encoding="utf-8") as f:
            f.write(req.sql)

    if db.get_object(req.tech_name):
        db.update_status(req.tech_name, "VALIDATED")

    return {
        "status": "delivered",
        "tech_name": req.tech_name,
        "repo_status": "VALIDATED",
        "csn_file": csn_file,
        "sql_file": sql_file,
    }


@router.post("/compile")
def compile_custom_csn(req: CompileCustomRequest) -> Dict[str, Any]:
    """Compile user-edited columns, naming, and SQL into SAP CSN v1.0 JSON + Pure SQL View."""
    try:
        base = BaseCSNGenerator(space_name=req.space_name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    elements: Dict[str, Any] = {}
    select_cols: List[str] = []
    sid_warnings: List[str] = []

    for col in req.columns:
        if not col.include or not col.target_column.strip():
            continue
        tgt = col.target_column.strip()
        src = col.source_field.strip() or tgt
        if base.is_sid_field(tgt) or base.is_sid_field(src):
            sid_warnings.append(f"Suppressed BW surrogate SID field '{src}' per Datasphere natural-key policy.")
            continue

        elem_def: Dict[str, Any] = {"type": col.csn_type}
        if col.is_key:
            elem_def["key"] = True
        if col.csn_type == "cds.String":
            elem_def["length"] = col.length if col.length > 0 else 30
        elif col.csn_type == "cds.Decimal":
            elem_def["precision"] = col.length if col.length > 0 else 17
            elem_def["scale"] = col.scale
        elem_def["@EndUserText.label"] = col.label or tgt

        elements[tgt] = elem_def
        if src == tgt:
            select_cols.append(f'    "{src}"')
        else:
            select_cols.append(f'    "{src}" AS "{tgt}"')

    entity_fqn = base.qualify_name(req.target_name)
    definitions: Dict[str, Any] = {
        entity_fqn: {
            "kind": "entity",
            "@EndUserText.label": req.description or req.target_name,
            "@Analytics.dataCategory": req.analytics_category,
            "elements": elements,
        }
    }

    if req.include_text_entity:
        definitions[base.qualify_name(f"{req.target_name}_TEXT")] = {
            "kind": "entity",
            "@EndUserText.label": f"Text for {req.description or req.target_name}",
            "@Analytics.dataCategory": "#TEXT",
            "elements": {
                req.target_name: {"key": True, "type": "cds.String", "length": 30},
                "LANGUAGE_CODE": {"key": True, "type": "cds.String", "length": 2},
                "TXTSH": {"type": "cds.String", "length": 20},
                "TXTMD": {"type": "cds.String", "length": 60},
                "TXTLG": {"type": "cds.String", "length": 100},
            },
        }

    if req.include_changelog_entity:
        cl_elems = dict(elements)
        cl_elems["RECORDMODE"] = {"type": "cds.String", "length": 1, "@EndUserText.label": "BW Delta Record Mode"}
        definitions[base.qualify_name(f"{req.target_name}_CHANGELOG")] = {
            "kind": "entity",
            "@EndUserText.label": f"Change Log Audit for {req.description or req.target_name}",
            "elements": cl_elems,
        }

    source_ref = req.source_name.strip() or req.target_name
    from_target = f'"{base.space_name}"."{source_ref}"' if base.space_name else f'"{source_ref}"'
    sql_lines = ["SELECT", ",\n".join(select_cols) if select_cols else "    *", f"FROM {from_target}"]
    if req.sql_where.strip():
        where_clause = req.sql_where.strip()
        if not where_clause.upper().startswith("WHERE"):
            where_clause = f"WHERE {where_clause}"
        sql_lines.append(where_clause)
    pure_sql = "\n".join(sql_lines)

    if req.analytics_category == "#CUBE":
        cqn_cols = [
            base.build_cqn_col(col.source_field.strip() or col.target_column.strip(), col.target_column.strip())
            for col in req.columns
            if col.include and col.target_column.strip() and not (base.is_sid_field(col.target_column) or base.is_sid_field(col.source_field))
        ]
        src_qual = base.qualify_name(source_ref)
        base.ensure_cube_requirements(elements, add_record_count=True)
        if "RECORD_COUNT" in elements and not any(isinstance(c, dict) and c.get("as") == "RECORD_COUNT" for c in cqn_cols):
            cqn_cols.append({"val": 1, "as": "RECORD_COUNT"})
        definitions[entity_fqn]["query"] = base.build_cqn_select({"ref": base.split_entity_ref(src_qual)}, cqn_cols or ["*"])

    csn_doc = base.create_csn_document(definitions)
    return {
        "status": "valid",
        "csn": csn_doc,
        "sql": pure_sql,
        "warnings": sid_warnings,
    }


@router.get("/status")
def get_generator_status(db: RepositoryManager = Depends(get_db)) -> Dict[str, Any]:
    """Return persisted T5, T6, T7 generator phase statuses."""
    return {
        "T5": db.get_phase_status("T5"),
        "T6": db.get_phase_status("T6"),
        "T7": db.get_phase_status("T7"),
    }


# ------------------------------------------------------------------------------
# Separated Object-Specific Migration Flows (InfoObject, ADSO, HCPR, BEx Query)
# ------------------------------------------------------------------------------


class InfoObjectFlowRequest(BaseModel):
    tech_name: str
    space_name: str = ""
    target_name: str = ""
    description: str = ""
    datatype: str = "CHAR"
    length: int = 10
    decimals: int = 0
    compounding: List[str] = []
    attributes: List[str] = []
    include_texts: bool = True
    include_time_dependent: bool = False
    include_hierarchy: bool = False
    strict_mirror: bool = False
    key_target_name: Optional[str] = None
    text_fields: Optional[List[str]] = None
    text_columns: Optional[List[Dict[str, Any]]] = None
    columns: Optional[List[Dict[str, Any]]] = None


class ADSOFieldSpec(BaseModel):
    include: bool = True
    source_name: Optional[str] = None
    name: str
    type: str = "CHAR"
    length: int = 30
    decimals: int = 0
    is_key: bool = False
    label: str = ""
    unit_ref: Optional[str] = None
    curr_ref: Optional[str] = None


class ADSOFlowRequest(BaseModel):
    tech_name: str
    space_name: str = ""
    target_name: str = ""
    description: str = ""
    adso_type: str = "STANDARD"
    include_inbound: bool = False
    include_changelog: bool = True
    fields: List[ADSOFieldSpec] = []


class CompositeProviderFlowRequest(BaseModel):
    tech_name: str
    space_name: str = ""
    target_name: str = ""
    description: str = ""
    external_hana_view: bool = False
    reusable_in_cp: bool = True
    bundle_dependencies: bool = True
    strict_associations: bool = True
    view_mode: str = "flattened_cte"
    tree: Optional[Dict[str, Any]] = None
    sources: Optional[List[str]] = None
    joins: Optional[List[Dict[str, Any]]] = None
    fields: Optional[List[Dict[str, Any]]] = None
    associations: Optional[List[Dict[str, Any]]] = None


class BExQueryFlowRequest(BaseModel):
    tech_name: str
    space_name: str = ""
    target_name: str = ""
    description: str = ""
    infoprovider: str = ""
    bundle_dependencies: bool = True
    rows: List[Dict[str, Any]] = []
    free_characteristics: List[str] = []
    fixed_filters: List[Dict[str, Any]] = []
    key_figures: List[Dict[str, Any]] = []
    variables: List[Dict[str, Any]] = []


class CreateHCPRFromS21Request(BaseModel):
    tech_name: str
    description: str = ""
    operation: str = "PROJECTION"
    sources: List[str]
    join_type: str = "LEFT OUTER"
    join_conditions: List[Dict[str, str]] = []
    external_hana_view: bool = False
    reusable_in_cp: bool = True


class CreateBExFromS21Request(BaseModel):
    tech_name: str
    description: str = ""
    infoprovider: str
    rows: List[Dict[str, Any]] = []
    free_characteristics: List[str] = []
    key_figures: List[Dict[str, Any]] = []
    variables: List[Dict[str, Any]] = []


def _require_object(db: RepositoryManager, tech_name: str, expected_type: Optional[str] = None) -> Dict[str, Any]:
    obj = db.get_object(tech_name)
    if not obj:
        raise HTTPException(status_code=404, detail=f"Object '{tech_name}' not found")
    if expected_type and obj.get("object_type") != expected_type:
        raise HTTPException(
            status_code=400,
            detail=f"Object '{tech_name}' is '{obj.get('object_type')}', expected '{expected_type}'",
        )
    return obj


@router.get("/flow/infoobject/{tech_name}")
def get_infoobject_flow_anatomy(tech_name: str, db: RepositoryManager = Depends(get_db)) -> Dict[str, Any]:
    """Return BW InfoObject anatomy (CHA/KYF, compounding, attributes, texts, SID audit, saved overrides)."""
    obj = _require_object(db, tech_name, "INFOOBJECT")
    meta = obj.get("raw_metadata", {})
    saved = db.get_object_mapping(tech_name) if hasattr(db, "get_object_mapping") else {}

    sid_candidates = [
        f.get("name") for f in meta.get("fields", [])
        if f.get("name") and BaseCSNGenerator.is_sid_field(f["name"])
    ]
    if meta.get("io_type", "CHA") == "CHA":
        raw_sid_tbl = f"/BI0/S{tech_name[1:]}" if tech_name.startswith("0") else f"/BIC/S{tech_name}"
        sid_candidates.append(raw_sid_tbl)

    is_live = meta.get("metadata_source") == "S21_ADT_LIVE"
    has_texts = bool(meta.get("has_texts", False))
    if not has_texts:
        tfields: List[str] = []
    elif is_live:
        tfields = meta.get("text_fields", [])
    else:
        tfields = meta.get("text_fields") or ["TXTSH", "TXTMD", "TXTLG"]

    return {
        "tech_name": tech_name,
        "description": obj.get("description", tech_name),
        "status": obj.get("status", "PENDING"),
        "io_type": meta.get("io_type", "CHA"),
        "datatype": meta.get("datatype", "CHAR"),
        "length": int(meta.get("length", 10) or 10),
        "decimals": int(meta.get("decimals", 0) or 0),
        "compounding": meta.get("compounding", []),
        "attributes": meta.get("attributes", []),
        "has_texts": has_texts,
        "has_time_dependent": bool(meta.get("has_time_dependent", False)),
        "has_hierarchies": bool(meta.get("has_hierarchies", False)),
        "text_fields": tfields,
        "physical_tables": meta.get("physical_tables", {}),
        "suppressed_sids": sorted(set(sid_candidates)),
        "fields": meta.get("fields", []),
        "td_fields": meta.get("td_fields", []),
        "hier_fields": meta.get("hier_fields", []),
        "metadata_source": meta.get("metadata_source", "BW_DICTIONARY"),
        "saved_mapping": saved,
    }


@router.post("/flow/infoobject/compile")
def compile_infoobject_flow(req: InfoObjectFlowRequest, db: RepositoryManager = Depends(get_db)) -> Dict[str, Any]:
    """Compile InfoObject into Datasphere #DIMENSION / #TEXT / #HIERARCHY CSN via MasterDataMigrator."""
    _require_object(db, req.tech_name, "INFOOBJECT")
    try:
        migrator = MasterDataMigrator(db, space_name=req.space_name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    overrides = req.model_dump()
    if hasattr(db, "save_object_mapping"):
        db.save_object_mapping(req.tech_name, overrides)

    csn = migrator.convert_infoobject(req.tech_name, overrides=overrides)
    if not overrides.get("strict_mirror") and len(csn.get("definitions", {})) > 1:
        migrator.attach_main_lineage_view(csn, req.target_name or req.tech_name)
    return {
        "flow": "INFOOBJECT",
        "tech_name": req.tech_name,
        "csn": csn,
        "sql": "",
        "entities_count": len(csn.get("definitions", {})),
    }


@router.get("/flow/adso/{tech_name}")
def get_adso_flow_anatomy(tech_name: str, db: RepositoryManager = Depends(get_db)) -> Dict[str, Any]:
    """Return BW ADSO anatomy (*1/*2/*3 tables, normalized fields, upstream RSDS->TRCS->TRFN lineage)."""
    _require_object(db, tech_name, "ADSO")
    migrator = ADSODataMigrator(db)
    anatomy = migrator.get_adso_anatomy(tech_name)
    saved = db.get_object_mapping(tech_name) if hasattr(db, "get_object_mapping") else {}
    return {**anatomy, "saved_mapping": saved}


@router.post("/flow/adso/compile")
def compile_adso_flow(req: ADSOFlowRequest, db: RepositoryManager = Depends(get_db)) -> Dict[str, Any]:
    """Compile ADSO into Datasphere Local Tables (*1 Inbound / *2 Active / *3 Change Log) via ADSODataMigrator."""
    _require_object(db, req.tech_name, "ADSO")
    try:
        migrator = ADSODataMigrator(db, space_name=req.space_name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    overrides = req.model_dump()
    overrides["fields"] = [f.model_dump() for f in req.fields]
    if hasattr(db, "save_object_mapping"):
        db.save_object_mapping(req.tech_name, overrides)

    csn = migrator.convert_adso(req.tech_name, overrides=overrides)
    if len(csn.get("definitions", {})) > 1:
        migrator.attach_main_lineage_view(csn, req.target_name or req.tech_name)
    tgt = migrator.qualify_name(req.target_name or req.tech_name)
    cols = []
    for f in req.fields:
        if not f.include:
            continue
        src = (f.source_name or f.name).strip()
        cols.append(f'    "{src}"' if src == f.name else f'    "{src}" AS "{f.name}"')
    if not cols:
        cols = ["    *"]
    sql_preview = 'SELECT\n' + ",\n".join(cols) + f'\nFROM "{tgt}"'
    return {
        "flow": "ADSO",
        "tech_name": req.tech_name,
        "csn": csn,
        "sql": sql_preview,
        "entities_count": len(csn.get("definitions", {})),
    }


@router.get("/flow/composite-provider/{tech_name}")
def get_composite_provider_flow_anatomy(tech_name: str, db: RepositoryManager = Depends(get_db)) -> Dict[str, Any]:
    """Return BW CompositeProvider Eclipse-style Scenario DAG, PartProviders, and properties."""
    obj = _require_object(db, tech_name, "COMPOSITE_PROVIDER")
    compiler = CompositeProviderCompiler(db)
    res = compiler.compile_composite_provider(tech_name, overrides={"_update_status": False})
    saved = db.get_object_mapping(tech_name) if hasattr(db, "get_object_mapping") else {}
    meta = obj.get("raw_metadata", {})
    return {
        "tech_name": tech_name,
        "description": obj.get("description", tech_name),
        "status": obj.get("status", "PENDING"),
        "tree": res.get("tree", {}),
        "layers": res.get("layers", []),
        "part_providers": res.get("part_providers", []),
        "external_hana_view": res.get("external_hana_view", False),
        "reusable_in_cp": res.get("reusable_in_cp", True),
        "layers_resolved": res.get("layers_resolved", 1),
        "associations": meta.get("associations", []),
        "warnings": res.get("warnings", []),
        "metadata_source": meta.get("metadata_source", "BW_DICTIONARY"),
        "saved_mapping": saved,
    }


@router.post("/flow/composite-provider/compile")
def compile_composite_provider_flow(
    req: CompositeProviderFlowRequest,
    db: RepositoryManager = Depends(get_db),
) -> Dict[str, Any]:
    """Compile CompositeProvider Scenario DAG into Datasphere #CUBE SQL View via CompositeProviderCompiler."""
    _require_object(db, req.tech_name, "COMPOSITE_PROVIDER")
    try:
        compiler = CompositeProviderCompiler(db, space_name=req.space_name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    overrides = req.model_dump()
    if hasattr(db, "save_object_mapping"):
        db.save_object_mapping(req.tech_name, overrides)

    res = compiler.compile_composite_provider(req.tech_name, overrides=overrides)
    if len(res.get("csn", {}).get("definitions", {})) > 1:
        compiler.attach_main_lineage_view(res["csn"], req.target_name or req.tech_name)
    return {"flow": "COMPOSITE_PROVIDER", **res}


@router.post("/flow/composite-provider/create")
def create_composite_provider_from_s21(
    req: CreateHCPRFromS21Request,
    db: RepositoryManager = Depends(get_db),
) -> Dict[str, Any]:
    """Create a CompositeProvider backed strictly by existing live ADSOs/InfoObjects in repository (zero mock)."""
    tname = req.tech_name.strip().upper()
    if not tname or BaseCSNGenerator.is_sid_field(tname) or tname.startswith("SAP_"):
        raise HTTPException(status_code=400, detail=f"Invalid CompositeProvider name '{tname}'.")
    if not req.sources:
        raise HTTPException(status_code=400, detail="Select at least one real PartProvider from the repository.")

    compiler = CompositeProviderCompiler(db)
    valid_sources: List[str] = []
    for src in req.sources:
        obj = db.get_object(src)
        if not obj or obj.get("object_type") not in ("ADSO", "COMPOSITE_PROVIDER", "INFOOBJECT"):
            raise HTTPException(status_code=400, detail=f"PartProvider '{src}' does not exist in live repository.")
        valid_sources.append(src)

    field_map = compiler._collect_repo_field_specs(valid_sources)
    projected_fields: List[Dict[str, Any]] = []
    seen_f: set[str] = set()
    for src_idx, src in enumerate(valid_sources):
        alias = "L" if src_idx == 0 else "R"
        src_obj = db.get_object(src)
        s_fields = (
            ADSODataMigrator(db)._normalize_fields(src_obj.get("raw_metadata", {}))
            if src_obj.get("object_type") == "ADSO"
            else src_obj.get("raw_metadata", {}).get("fields", [])
        )
        for f in s_fields:
            fn = str(f.get("name", "")).upper().strip()
            if not fn or fn in seen_f or BaseCSNGenerator.is_sid_field(fn):
                continue
            seen_f.add(fn)
            spec = field_map.get(fn, f)
            projected_fields.append({
                "include": True,
                "name": fn,
                "target_column": fn,
                "source_alias": alias,
                "type": spec.get("type", "CHAR"),
                "length": int(spec.get("length", 30) or 30),
                "decimals": int(spec.get("decimals", 0) or 0),
                "is_key": bool(spec.get("is_key", False)),
                "label": spec.get("label", fn),
                "unit_ref": spec.get("unit_ref"),
                "curr_ref": spec.get("curr_ref"),
            })

    op = req.operation.upper().strip()
    if op == "JOIN" and len(valid_sources) >= 2:
        tree: Dict[str, Any] = {
            "id": f"ROOT_{tname}",
            "operation": "JOIN",
            "join_type": req.join_type.upper(),
            "left": {"id": "SRC_L", "operation": "SOURCE", "source": valid_sources[0]},
            "right": {"id": "SRC_R", "operation": "SOURCE", "source": valid_sources[1]},
            "conditions": req.join_conditions,
            "fields": projected_fields,
        }
    elif op == "UNION" and len(valid_sources) >= 2:
        tree = {
            "id": f"ROOT_{tname}",
            "operation": "UNION",
            "branches": [{"id": f"SRC_{i+1}", "operation": "SOURCE", "source": s} for i, s in enumerate(valid_sources)],
            "fields": projected_fields,
        }
    else:
        tree = {
            "id": f"ROOT_{tname}",
            "operation": "PROJECTION",
            "source": valid_sources[0],
            "fields": projected_fields,
        }

    desc = req.description.strip() or f"CompositeProvider over {', '.join(valid_sources)}"
    raw_meta = {
        "tech_name": tname,
        "object_type": "COMPOSITE_PROVIDER",
        "description": desc,
        "sources": valid_sources,
        "tree": tree,
        "fields": projected_fields,
        "external_hana_view": req.external_hana_view,
        "reusable_in_cp": req.reusable_in_cp,
        "metadata_source": "S21_LIVE_AUTHORED",
    }
    db.insert_object(
        tech_name=tname,
        object_type="COMPOSITE_PROVIDER",
        description=desc,
        complexity_score=3 if len(valid_sources) > 1 else 2,
        migration_path="Path 5",
        raw_metadata=raw_meta,
    )
    for src in valid_sources:
        db.insert_dependency(src, tname, "PROVIDES_DATA_TO")
    return get_composite_provider_flow_anatomy(tname, db)


@router.get("/flow/bex-query/{tech_name}")
def get_bex_query_flow_anatomy(tech_name: str, db: RepositoryManager = Depends(get_db)) -> Dict[str, Any]:
    """Return BEx Query Sheet Definition (InfoProvider, Rows, Free Chars, Key Figures/CKF/RKF, Variables)."""
    obj = _require_object(db, tech_name, "BEX_QUERY")
    meta = obj.get("raw_metadata", {})
    saved = db.get_object_mapping(tech_name) if hasattr(db, "get_object_mapping") else {}

    rows = meta.get("rows")
    if rows is None:
        rows = [
            d if isinstance(d, dict) else {"name": str(d), "label": str(d)}
            for d in meta.get("dimensions", [])
        ]

    return {
        "tech_name": tech_name,
        "description": obj.get("description", tech_name),
        "status": obj.get("status", "PENDING"),
        "infoprovider": meta.get("infoprovider") or meta.get("source_provider") or "",
        "rows": rows,
        "free_characteristics": meta.get("free_characteristics", []),
        "fixed_filters": meta.get("fixed_filters", []),
        "key_figures": meta.get("key_figures", []),
        "variables": meta.get("variables", []),
        "is_empty_shell": not (rows or meta.get("free_characteristics") or meta.get("key_figures") or meta.get("variables")),
        "metadata_source": meta.get("metadata_source", "S21_ADT_LIVE"),
        "saved_mapping": saved,
    }


@router.post("/flow/bex-query/create")
def create_bex_query_from_s21(
    req: CreateBExFromS21Request,
    db: RepositoryManager = Depends(get_db),
) -> Dict[str, Any]:
    """Create a BEx Query strictly over a real CompositeProvider or ADSO in repository (zero mock)."""
    qname = req.tech_name.strip().upper()
    if not qname or BaseCSNGenerator.is_sid_field(qname) or qname.startswith("SAP_"):
        raise HTTPException(status_code=400, detail=f"Invalid BEx Query name '{qname}'.")

    prov = db.get_object(req.infoprovider)
    if not prov or prov.get("object_type") not in ("COMPOSITE_PROVIDER", "ADSO"):
        raise HTTPException(status_code=400, detail=f"Base InfoProvider '{req.infoprovider}' not found (must be a CompositeProvider or ADSO in repository).")

    migrator = AnalyticModelMigrator(db)
    prov_fields = migrator._resolve_provider_fields(req.infoprovider)
    measure_types = {"CURR", "QUAN", "DEC", "FLTP", "INT2", "INT4", "INT8", "cds.Decimal", "cds.Integer", "cds.Double"}

    rows = list(req.rows)
    kfs = list(req.key_figures)
    if not rows and not kfs:
        for fname_up, fspec in prov_fields.items():
            celem = fspec.get("csn_elem", fspec)
            ftype = str(celem.get("type", "CHAR"))
            lbl = celem.get("@EndUserText.label") or fspec.get("label") or fname_up
            if ftype in measure_types:
                kfs.append({"tech_name": fname_up, "label": lbl, "kf_type": "BASE"})
            else:
                rows.append({"name": fname_up, "label": lbl})

    desc = req.description.strip() or f"BEx Query on {req.infoprovider}"
    raw_meta = {
        "tech_name": qname,
        "object_type": "BEX_QUERY",
        "description": desc,
        "infoprovider": req.infoprovider,
        "rows": rows,
        "free_characteristics": req.free_characteristics,
        "fixed_filters": [],
        "key_figures": kfs,
        "variables": req.variables,
        "metadata_source": "S21_LIVE_AUTHORED",
    }
    db.insert_object(
        tech_name=qname,
        object_type="BEX_QUERY",
        description=desc,
        complexity_score=3 if req.variables else 2,
        migration_path="Path 6",
        raw_metadata=raw_meta,
    )
    db.insert_dependency(req.infoprovider, qname, "QUERIED_BY")
    return get_bex_query_flow_anatomy(qname, db)


@router.post("/flow/bex-query/compile")
def compile_bex_query_flow(req: BExQueryFlowRequest, db: RepositoryManager = Depends(get_db)) -> Dict[str, Any]:
    """Compile BEx Query Sheet into Datasphere Analytic Model CSN via AnalyticModelMigrator."""
    _require_object(db, req.tech_name, "BEX_QUERY")
    try:
        migrator = AnalyticModelMigrator(db, space_name=req.space_name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    overrides = req.model_dump()
    if hasattr(db, "save_object_mapping"):
        db.save_object_mapping(req.tech_name, overrides)

    res = migrator.convert_query(req.tech_name, overrides=overrides)
    if len(res.get("csn", {}).get("definitions", {})) > 1:
        migrator.attach_main_lineage_view(res["csn"], req.target_name or req.tech_name)
    return {"flow": "BEX_QUERY", "sql": "", **res}


@router.get("/export-package")
def export_portable_package(
    space_name: str = Query(""),
    scope: Optional[str] = Query(None, description="Comma-separated list of tech_names to include"),
    db: RepositoryManager = Depends(get_db),
) -> Response:
    """Download a complete shareable bwmorph_package.zip (metadata snapshot + Option B edits + CSNs + SQLs)."""
    if space_name:
        try:
            BaseCSNGenerator.validate_namespace(space_name)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
    scope_list = [s.strip() for s in scope.split(",") if s.strip()] if scope else None
    zip_bytes, _ = export_bwmorph_zip(db, space_name=space_name, scope_objects=scope_list)
    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="bwmorph_package.zip"'},
    )


class ScenarioBundleRequest(BaseModel):
    root_tech_name: str
    space_name: str = ""
    view_mode: str = "flattened_cte"
    save_mappings: bool = True
    include_main_view: bool = True
    io_overrides: Dict[str, Dict[str, Any]] = {}
    adso_overrides: Dict[str, Dict[str, Any]] = {}
    hcpr_overrides: Dict[str, Dict[str, Any]] = {}
    bex_overrides: Dict[str, Dict[str, Any]] = {}


@router.post("/scenario/bundle")
def compile_unified_scenario_bundle(
    req: ScenarioBundleRequest,
    db: RepositoryManager = Depends(get_db),
) -> Dict[str, Any]:
    """
    Compile & validate an entire connected BW Scenario end-to-end (InfoObjects + DataSources +
    Transformations + ADSOs + CompositeProviders + BEx Queries) into ONE self-contained
    Datasphere CSN v2.0 CQN bundle and Pure-SELECT SQL set with zero broken cross-links.
    """
    from api.routers.graph import resolve_top_down_scope

    try:
        base = BaseCSNGenerator(space_name=req.space_name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    scope = resolve_top_down_scope(req.root_tech_name, db)
    stages = scope.get("stages", {})

    # 1. Persist any inline Option B edits bottom-up so downstream layers inherit immediately
    if req.save_mappings and hasattr(db, "save_object_mapping"):
        for bucket in (req.io_overrides, req.adso_overrides, req.hcpr_overrides, req.bex_overrides):
            for obj_name, cfg in bucket.items():
                if db.get_object(obj_name) and isinstance(cfg, dict):
                    db.save_object_mapping(obj_name, cfg)

    all_definitions: Dict[str, Any] = {}
    warnings: List[str] = []
    tier_sqls: List[Dict[str, Any]] = []
    cp_sql_blocks: List[str] = []
    trfn_sql_blocks: List[str] = []
    cte_blocks: List[str] = []
    entities_summary: List[Dict[str, Any]] = []

    io_mig = MasterDataMigrator(db, space_name=req.space_name)
    adso_mig = ADSODataMigrator(db, space_name=req.space_name)
    tr_mig = TransformationTranslator(db, space_name=req.space_name)
    cp_compiler = CompositeProviderCompiler(db, space_name=req.space_name)
    am_migrator = AnalyticModelMigrator(db, space_name=req.space_name)

    def _collect_defs(layer_label: str, src_name: str, sub_defs: Dict[str, Any]) -> None:
        for dk, dv in (sub_defs or {}).items():
            if dk not in all_definitions:
                all_definitions[dk] = dv
                entities_summary.append({
                    "entity": dk,
                    "source_bw": src_name,
                    "layer": layer_label,
                    "kind": dv.get("kind", "entity"),
                    "category": dv.get("@Analytics.dataCategory", "analyticModel" if dv.get("kind") == "analyticModel" else ""),
                    "elements": len(dv.get("elements", {})),
                })

    # Stage 1: Base InfoObjects (#DIMENSION / #TEXT / #HIER)
    for io_name in stages.get("base_infoobjects", []):
        ov = req.io_overrides.get(io_name) or db.get_object_mapping(io_name) or {}
        csn_doc = io_mig.convert_infoobject(io_name, overrides={**ov, "_update_status": False})
        _collect_defs("InfoObject", io_name, csn_doc.get("definitions", {}))

    # Stage 1b/1c: DataSources & InfoSources (Local Staging Tables with complete fields)
    for ds_name in stages.get("base_datasources", []):
        ds_obj = db.get_object(ds_name)
        if ds_obj:
            _collect_defs("DataSource", ds_name, tr_mig.build_staging_entity_definition(ds_obj))

    for is_name in stages.get("base_infosources", []):
        is_obj = db.get_object(is_name)
        if is_obj:
            _collect_defs("InfoSource", is_name, tr_mig.build_staging_entity_definition(is_obj))

    # Stage 2: Base ADSOs (*1/*2/*3 Local Tables)
    for adso_name in stages.get("base_adsos", []):
        ov = req.adso_overrides.get(adso_name) or db.get_object_mapping(adso_name) or {}
        csn_doc = adso_mig.convert_adso(adso_name, overrides={**ov, "_update_status": False})
        _collect_defs("ADSO", adso_name, csn_doc.get("definitions", {}))

    # Stage 3: Transformations (Pure-SELECT SQL Views) + guarantee source entity presence
    for tr_name in stages.get("transformations", []):
        tr_obj = db.get_object(tr_name)
        if tr_obj:
            trm = tr_obj.get("raw_metadata", {})
            src_prov = str(trm.get("source_provider") or trm.get("source_obj") or "").strip()
            if src_prov and base.qualify_name(src_prov) not in all_definitions:
                sp_obj = db.get_object(src_prov)
                if sp_obj and sp_obj.get("object_type") in ("DATASOURCE", "INFOSOURCE"):
                    _collect_defs(sp_obj.get("object_type", "STAGING"), src_prov, tr_mig.build_staging_entity_definition(sp_obj))
        res = tr_mig.translate_transformation(tr_name, overrides={"_update_status": False})
        warnings.extend(res.get("warnings", []))
        _collect_defs("Transformation", tr_name, res.get("csn", {}).get("definitions", {}))
        if res.get("sql"):
            trfn_sql_blocks.append(f"-- Transformation: {tr_name}\n{res['sql']}")

    # Stage 4: CompositeProviders (#CUBE / Multi-Tier CQN Views)
    for cp_name in stages.get("views_ordered", []):
        saved_cp = req.hcpr_overrides.get(cp_name) or db.get_object_mapping(cp_name) or {}
        ov = {
            **saved_cp,
            "view_mode": saved_cp.get("view_mode") or req.view_mode,
            "bundle_dependencies": True,
            "strict_associations": True,
            "_update_status": False,
        }
        res = cp_compiler.compile_composite_provider(cp_name, overrides=ov)
        warnings.extend(res.get("warnings", []))
        _collect_defs("CompositeProvider", cp_name, res.get("csn", {}).get("definitions", {}))
        if res.get("sql"):
            cp_sql_blocks.append(res["sql"])
        if res.get("cte_sql_preview"):
            cte_blocks.append(res["cte_sql_preview"])
        tier_sqls.extend(res.get("tier_sqls", []))

    # Stage 5: BEx Queries (Datasphere Importable Consumption #CUBE View + CLI JSON)
    cli_analytic_models: Dict[str, Any] = {}
    compatibility_scorecards: List[Dict[str, Any]] = []
    detected_langs: List[str] = []
    for q_name in stages.get("queries", []):
        saved_q = req.bex_overrides.get(q_name) or db.get_object_mapping(q_name) or {}
        res = am_migrator.convert_query(q_name, overrides={**saved_q, "bundle_dependencies": True, "_update_status": False})
        warnings.extend(res.get("warnings", []))
        _collect_defs("BEx Query", q_name, res.get("csn", {}).get("definitions", {}))
        cli_analytic_models.update(res.get("analytic_model_cli_csn", {}).get("definitions", {}))
        if res.get("compatibility_scorecard"):
            compatibility_scorecards.append(res["compatibility_scorecard"])
        q_obj = db.get_object(q_name)
        if q_obj:
            for lg in q_obj.get("raw_metadata", {}).get("source_languages", []) or []:
                if lg not in detected_langs:
                    detected_langs.append(lg)

    # Also handle single DATASOURCE / INFOSOURCE / INFOOBJECT / TRANSFORMATION root
    root_obj = db.get_object(req.root_tech_name)
    if root_obj and not all_definitions:
        single = generate_single_object(req.root_tech_name, db)
        _collect_defs(root_obj.get("object_type", "OBJECT"), req.root_tech_name, single.get("csn", {}).get("definitions", {}))
        if single.get("sql"):
            cp_sql_blocks.append(single["sql"])
    if not compatibility_scorecards and root_obj:
        compatibility_scorecards.append(am_migrator.build_query_compatibility_scorecard(req.root_tech_name))

    main_view_name: Optional[str] = None
    if req.include_main_view:
        built_mv = base.build_main_lineage_view(all_definitions, req.root_tech_name)
        if built_mv:
            main_view_name, mv_def, mv_sql = built_mv
            _collect_defs("Main Lineage View", req.root_tech_name, {main_view_name: mv_def})
            if not cp_sql_blocks and not trfn_sql_blocks and mv_sql:
                cp_sql_blocks.append(mv_sql)
        else:
            existing_mv = base.qualify_name(f"MAIN_VIEW_{req.root_tech_name.upper()}")
            if existing_mv in all_definitions:
                main_view_name = existing_mv

    bundle_csn = base.create_csn_document(all_definitions)
    primary_sql = "\n\n".join(cp_sql_blocks or trfn_sql_blocks).strip()
    cte_preview = "\n\n".join(cte_blocks).strip()
    validation = validate_generated_artifact(
        ValidateArtifactRequest(
            tech_name=req.root_tech_name,
            csn=bundle_csn,
            sql=primary_sql,
            source_languages=detected_langs,
        )
    )

    return {
        "tech_name": req.root_tech_name,
        "root_object": scope.get("root_object", req.root_tech_name),
        "root_type": scope.get("root_type", ""),
        "main_view_name": main_view_name,
        "scope": scope,
        "csn": bundle_csn,
        "analytic_model_cli_csn": base.create_csn_document(cli_analytic_models) if cli_analytic_models else {},
        "compatibility_scorecards": compatibility_scorecards,
        "sql": primary_sql,
        "transformation_sql": "\n\n".join(trfn_sql_blocks).strip(),
        "cte_sql_preview": cte_preview,
        "tier_sqls": tier_sqls,
        "validation": validation,
        "entities_summary": entities_summary,
        "warnings": list(dict.fromkeys(warnings)),
    }
