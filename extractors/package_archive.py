"""
Portable BW Morph Package (.zip) Importer & Exporter
Enables 1-click export of a complete BW workspace (metadata snapshot + Option B column edits
+ generated Datasphere CSN JSONs + per-layer SQL views + manifest) and zero-SAP offline import
from:
  1. BW Morph Portable Packages (bwmorph_package.zip with metadata_snapshot.json)
  2. Eclipse BWMT XML collections (.hcpr / .ele / .adso / .xml) inside a .zip
  3. SAP BW 7.5 SAPHANADB dictionary table dumps (JSON/CSV files e.g. RSOHCPR.json, RSRREPDIR.json)
"""

import csv
import io
import json
import zipfile
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from extractors.bw_dict_parser import reconstruct_from_dictionary_snapshot
from extractors.bwmt_xml_parser import detect_and_parse_bwmt_xml


_KNOWN_DICT_TABLES = {
    "RSOHCPR",
    "RSOHCPRT",
    "RSOADSO",
    "RSOADSOT",
    "RSRREPDIR",
    "RSZELTDIR",
    "RSZELTXREF",
    "RSZELTTXT",
    "RSZCALC",
    "RSZRANGE",
    "RSZSELECT",
    "RSZGLOBV",
    "RSTRAN",
    "RSTRANRULE",
    "RSTRANFIELD",
    "RSDIOBJ",
    "RSDIOBJT",
}


def export_bwmorph_zip(
    repo_manager: Any,
    space_name: str = "",
    scope_objects: Optional[List[str]] = None,
) -> Tuple[bytes, Dict[str, Any]]:
    """
    Build a portable, shareable .zip package containing:
      - package_manifest.json
      - metadata_snapshot.json (full objects + raw_metadata + mapped_config + dependencies + transformations)
      - csn/datasphere_master_bundle.csn.json (+ individual object CSNs)
      - sql/ (<object>.sql view & CTE scripts)
    """
    from generators.bundle_exporter import DatasphereBundleExporter
    from generators.t5_master_data import MasterDataMigrator
    from generators.t7_adso import ADSODataMigrator
    from generators.t8_composite_provider import CompositeProviderCompiler
    from generators.t9_analytic_model import AnalyticModelMigrator

    all_objects = repo_manager.get_all_objects()
    scope_set = {s.upper().strip() for s in scope_objects} if scope_objects else None
    selected_objs = [
        o for o in all_objects
        if scope_set is None or o["tech_name"].upper() in scope_set
    ]
    selected_names = {o["tech_name"] for o in selected_objs}

    for o in selected_objs:
        if hasattr(repo_manager, "get_object_mapping"):
            o["mapped_config"] = repo_manager.get_object_mapping(o["tech_name"])

    raw_deps = repo_manager.get_all_dependencies()
    deps = [
        {"source_obj": d[0], "target_obj": d[1], "dependency_type": d[2]}
        for d in raw_deps
    ]
    scoped_deps = [
        d for d in deps
        if scope_set is None or (d["source_obj"] in selected_names and d["target_obj"] in selected_names)
    ]

    snapshot_payload = {
        "schema_version": "bwmorph-package-1.0",
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "space_name": space_name,
        "objects": selected_objs,
        "dependencies": scoped_deps,
    }

    exporter = DatasphereBundleExporter(repo_manager, space_name=space_name)
    bundle_res = exporter.build_master_bundle(output_file=None)

    manifest = {
        "format": "bwmorph_portable_package",
        "version": "1.0",
        "created_at": snapshot_payload["exported_at"],
        "objects_count": len(selected_objs),
        "dependencies_count": len(scoped_deps),
        "csn_definitions_count": len(bundle_res["csn"].get("definitions", {})),
        "object_types": {},
    }
    for o in selected_objs:
        ot = o.get("object_type", "UNKNOWN")
        manifest["object_types"][ot] = manifest["object_types"].get(ot, 0) + 1

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("package_manifest.json", json.dumps(manifest, indent=2))
        zf.writestr("metadata_snapshot.json", json.dumps(snapshot_payload, indent=2, default=str))
        zf.writestr("csn/datasphere_master_bundle.csn.json", json.dumps(bundle_res["csn"], indent=2))

        p2 = MasterDataMigrator(repo_manager, space_name=space_name)
        p4 = ADSODataMigrator(repo_manager, space_name=space_name)
        p5 = CompositeProviderCompiler(repo_manager, space_name=space_name)
        p6 = AnalyticModelMigrator(repo_manager, space_name=space_name)

        for obj in selected_objs:
            tname = obj["tech_name"]
            otype = obj.get("object_type", "")
            mapped = obj.get("mapped_config") or {}
            try:
                if otype == "INFOOBJECT":
                    csn = p2.convert_infoobject(tname, overrides=mapped or None)
                    exporter.attach_main_lineage_view(csn, tname)
                    zf.writestr(f"csn/{tname}.csn.json", json.dumps(csn, indent=2))
                elif otype in ("DATASOURCE", "INFOSOURCE"):
                    from generators.t6_transformation import TransformationTranslator
                    p3 = TransformationTranslator(repo_manager, space_name=space_name)
                    csn = p3.create_csn_document(p3.build_staging_entity_definition(obj))
                    exporter.attach_main_lineage_view(csn, tname)
                    zf.writestr(f"csn/{tname}.csn.json", json.dumps(csn, indent=2))
                elif otype == "TRANSFORMATION":
                    from generators.t6_transformation import TransformationTranslator
                    p3 = TransformationTranslator(repo_manager, space_name=space_name)
                    res = p3.translate_transformation(tname, overrides={"_update_status": False})
                    exporter.attach_main_lineage_view(res["csn"], tname)
                    zf.writestr(f"csn/{tname}.csn.json", json.dumps(res["csn"], indent=2))
                    if res.get("sql"):
                        zf.writestr(f"sql/{tname}.sql", res["sql"])
                elif otype == "ADSO":
                    csn = p4.convert_adso(tname, overrides=mapped or None)
                    exporter.attach_main_lineage_view(csn, tname)
                    zf.writestr(f"csn/{tname}.csn.json", json.dumps(csn, indent=2))
                elif otype == "COMPOSITE_PROVIDER":
                    res = p5.compile_composite_provider(tname, overrides={**mapped, "_update_status": False})
                    exporter.attach_main_lineage_view(res["csn"], tname)
                    zf.writestr(f"csn/{tname}.csn.json", json.dumps(res["csn"], indent=2))
                    if res.get("sql"):
                        zf.writestr(f"sql/{tname}.sql", res["sql"])
                elif otype == "BEX_QUERY":
                    res = p6.convert_query(tname, overrides={**mapped, "_update_status": False})
                    exporter.attach_main_lineage_view(res["csn"], tname)
                    zf.writestr(f"csn/{tname}_AM.csn.json", json.dumps(res["csn"], indent=2))
                    if res.get("analytic_model_cli_csn"):
                        zf.writestr(f"cli_analytic_models/{tname}.analyticmodel.json", json.dumps(res["analytic_model_cli_csn"], indent=2))
            except Exception:
                continue

        # Bundle Flow & Lineage SVG + JSON diagrams for scenario/root models (no CLI deploy scripts)
        from api.routers.graph import _build_flow_diagram_payload

        diag_targets = [
            o["tech_name"]
            for o in selected_objs
            if o.get("object_type") in ("BEX_QUERY", "COMPOSITE_PROVIDER")
        ] or ([selected_objs[0]["tech_name"]] if selected_objs else [])
        for d_name in diag_targets[:15]:
            try:
                fl = _build_flow_diagram_payload(d_name, repo_manager)
                if fl.get("flow_svg"):
                    zf.writestr(f"diagrams/{d_name}_flow.svg", fl["flow_svg"])
                zf.writestr(f"diagrams/{d_name}_lineage.json", json.dumps(fl, indent=2))
            except Exception:
                continue

    return buf.getvalue(), manifest


def _parse_table_dump_bytes(filename: str, raw_bytes: bytes) -> Optional[Tuple[str, List[Dict[str, Any]]]]:
    """Detect whether an archive entry is a SAPHANADB dictionary dump (JSON or CSV)."""
    stem = filename.rsplit("/", 1)[-1].rsplit("\\", 1)[-1].rsplit(".", 1)[0].upper().strip()
    if stem not in _KNOWN_DICT_TABLES:
        return None

    text = raw_bytes.decode("utf-8", errors="replace").strip()
    if not text:
        return (stem, [])

    if filename.lower().endswith(".json"):
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            rows = parsed.get("rows") or parsed.get("data") or parsed.get("results") or []
        elif isinstance(parsed, list):
            rows = parsed
        else:
            rows = []
        return (stem, [r for r in rows if isinstance(r, dict)])

    if filename.lower().endswith(".csv"):
        reader = csv.DictReader(io.StringIO(text))
        return (stem, [dict(r) for r in reader])

    return None


def import_bwmorph_zip(
    zip_bytes: bytes,
    repo_manager: Any,
    replace_existing: bool = True,
) -> Dict[str, Any]:
    """
    Import a .zip package into `repo_manager`:
      1. Native BW Morph `metadata_snapshot.json`
      2. Eclipse BWMT XML files (.hcpr, .ele, .adso, .xml)
      3. SAPHANADB dictionary dumps (RSOHCPR.json/csv, RSRREPDIR.json/csv, etc.)
    """
    if not zip_bytes:
        raise ValueError("Uploaded archive is empty.")

    try:
        zf = zipfile.ZipFile(io.BytesIO(zip_bytes), "r")
    except zipfile.BadZipFile as exc:
        raise ValueError(f"Invalid .zip package archive: {exc}") from exc

    if replace_existing and hasattr(repo_manager, "clear_inventory"):
        repo_manager.clear_inventory()

    imported_counts: Dict[str, int] = {}
    errors: List[str] = []
    dict_snapshot: Dict[str, List[Dict[str, Any]]] = {}
    pending_deps: List[Tuple[str, str, str]] = []
    source_kind = "UNKNOWN"

    with zf:
        names = [n for n in zf.namelist() if not n.endswith("/")]

        # Mode 1: Native BW Morph snapshot inside zip
        snapshot_entry = next((n for n in names if n.endswith("metadata_snapshot.json")), None)
        if snapshot_entry:
            source_kind = "BWMORPH_PORTABLE_ZIP"
            snap = json.loads(zf.read(snapshot_entry).decode("utf-8", errors="replace"))
            for obj in snap.get("objects", []):
                tname = obj.get("tech_name")
                otype = obj.get("object_type", "UNKNOWN")
                if not tname:
                    continue
                repo_manager.insert_object(
                    tech_name=tname,
                    object_type=otype,
                    description=obj.get("description", tname),
                    complexity_score=int(obj.get("complexity_score", 1) or 1),
                    migration_path=obj.get("migration_path", "Path 4"),
                    raw_metadata=obj.get("raw_metadata") or {},
                    status=obj.get("status", "PENDING"),
                )
                if obj.get("mapped_config") and hasattr(repo_manager, "save_object_mapping"):
                    repo_manager.save_object_mapping(tname, obj["mapped_config"])
                if otype == "TRANSFORMATION" and hasattr(repo_manager, "insert_transformation"):
                    rm = obj.get("raw_metadata") or {}
                    repo_manager.insert_transformation(
                        tran_id=tname,
                        source_obj=rm.get("source_provider") or rm.get("source_obj") or tname,
                        target_obj=rm.get("target_provider") or rm.get("target_obj") or tname,
                        rule_type=rm.get("rule_type") or ("ROUTINE" if (rm.get("routines") or rm.get("routines_abap")) else "DIRECT"),
                        field_mappings=rm.get("field_mappings") or rm.get("mappings") or [],
                        routines_abap=rm.get("routines") or rm.get("routines_abap") or [],
                    )
                imported_counts[otype] = imported_counts.get(otype, 0) + 1
            known_names = {o["tech_name"].upper() for o in repo_manager.get_all_objects()}
            for dep in snap.get("dependencies", []):
                src = dep.get("source_obj", "")
                tgt = dep.get("target_obj", "")
                if src.upper() in known_names and tgt.upper() in known_names:
                    repo_manager.insert_dependency(
                        src,
                        tgt,
                        dep.get("dependency_type", "DATA_FLOW"),
                    )
            return {
                "source_kind": source_kind,
                "imported_counts": imported_counts,
                "total_imported": sum(imported_counts.values()),
                "errors": errors,
            }

        # Mode 2 & 3: Eclipse BWMT XML files & SAPHANADB JSON/CSV table dumps
        for fname in names:
            raw = zf.read(fname)
            lower = fname.lower()
            dump_res = _parse_table_dump_bytes(fname, raw)
            if dump_res is not None:
                tbl, rows = dump_res
                dict_snapshot[tbl] = rows
                continue

            if lower.endswith((".xml", ".hcpr", ".ele", ".adso")):
                source_kind = "ECLIPSE_BWMT_ARCHIVE"
                base_stem = fname.rsplit("/", 1)[-1].rsplit("\\", 1)[-1].rsplit(".", 1)[0].upper()
                try:
                    parsed = detect_and_parse_bwmt_xml(
                        raw.decode("utf-8", errors="replace"),
                        object_type="AUTO",
                        fallback_name=base_stem,
                    )
                    parsed["metadata_source"] = "ECLIPSE_ZIP_PACKAGE"
                    otype = parsed["object_type"]
                    path = "Path 5" if otype == "COMPOSITE_PROVIDER" else ("Path 6" if otype == "BEX_QUERY" else "Path 4")
                    repo_manager.insert_object(
                        tech_name=parsed["tech_name"],
                        object_type=otype,
                        description=parsed.get("description", parsed["tech_name"]),
                        complexity_score=3,
                        migration_path=path,
                        raw_metadata=parsed,
                    )
                    if otype == "COMPOSITE_PROVIDER":
                        for src in parsed.get("sources", []):
                            pending_deps.append((src, parsed["tech_name"], "PROVIDES_DATA_TO"))
                    elif otype == "BEX_QUERY" and parsed.get("infoprovider"):
                        pending_deps.append((parsed["infoprovider"], parsed["tech_name"], "QUERIED_BY"))
                    imported_counts[otype] = imported_counts.get(otype, 0) + 1
                except Exception as exc:
                    errors.append(f"{fname}: {exc}")

        if dict_snapshot:
            source_kind = "SAPHANADB_DUMP_ZIP" if source_kind == "UNKNOWN" else f"{source_kind}+DICT_DUMP"
            reconstructed = reconstruct_from_dictionary_snapshot(dict_snapshot)
            for obj in reconstructed.get("objects", []):
                otype = obj["object_type"]
                repo_manager.insert_object(
                    tech_name=obj["tech_name"],
                    object_type=otype,
                    description=obj["description"],
                    complexity_score=obj["complexity_score"],
                    migration_path=obj["migration_path"],
                    raw_metadata=obj["raw_metadata"],
                )
                imported_counts[otype] = imported_counts.get(otype, 0) + 1
            pending_deps.extend(reconstructed.get("dependencies", []))

        known_names = {o["tech_name"].upper() for o in repo_manager.get_all_objects()}
        for src, tgt, dtype in pending_deps:
            if src.upper() in known_names and tgt.upper() in known_names:
                repo_manager.insert_dependency(src, tgt, dtype)

    if not imported_counts and not errors:
        raise ValueError("No supported BW Morph snapshot, Eclipse BWMT XMLs, or SAPHANADB dictionary dumps found in .zip.")

    return {
        "source_kind": source_kind,
        "imported_counts": imported_counts,
        "total_imported": sum(imported_counts.values()),
        "errors": errors,
    }
