"""
T6: Transformation Translator (Path 3)
Converts BW Transformations (Direct, Constant, Formula rules) to Datasphere SQL Views,
and analyzes/transpiles ABAP Start, End, and Field routines into equivalent SQL expressions.
Flags complex unparsed ABAP routines in metadata_repo.db without silent failure.
"""

import json
import re
from typing import Any, Dict, List, Optional
from generators.base_generator import BaseCSNGenerator


class TransformationTranslator(BaseCSNGenerator):
    """Transpiles Path 3 BW Transformations and ABAP routines to Datasphere SQL Views."""

    COMPLEX_ABAP_PATTERNS = ("SELECT ", "LOOP AT ", "READ TABLE ", "CALL FUNCTION ", "CALL METHOD ")

    def __init__(self, repo_manager: Any, space_name: str = "") -> None:
        super().__init__(space_name)
        self.repo = repo_manager

    def _lookup_obj(self, tech_name: str) -> Optional[Dict[str, Any]]:
        if hasattr(self.repo, "get_object"):
            return self.repo.get_object(tech_name)
        if hasattr(self.repo, "get_all_objects"):
            return next((o for o in self.repo.get_all_objects() if str(o.get("tech_name", "")).upper() == tech_name.upper()), None)
        return None

    def _collect_downstream_field_specs(self, root_name: str) -> Dict[str, Dict[str, Any]]:
        """
        Walk DataSource -> Transformation -> InfoSource -> Transformation -> ADSO/CP
        to resolve exact BW DDIC field definitions (type, length, decimals, is_key, infoobject).
        """
        specs: Dict[str, Dict[str, Any]] = {}
        if not root_name or not hasattr(self.repo, "get_all_objects"):
            return specs

        all_objs = {str(o["tech_name"]).upper(): o for o in self.repo.get_all_objects()}
        visited: set[str] = set()
        queue: List[str] = [root_name.upper().strip()]

        def _ingest_fields(raw_fields: List[Dict[str, Any]], overwrite: bool = False) -> None:
            for f in raw_fields or []:
                if not isinstance(f, dict):
                    continue
                fn = str(f.get("name", "")).upper().strip()
                if not fn or self.is_sid_field(fn):
                    continue
                if fn not in specs:
                    specs[fn] = dict(f)
                else:
                    specs[fn] = self.merge_field_spec(specs[fn], f, prefer_candidate=overwrite)

        # Traverse downstream from root_name (with bounded BFS depth)
        for _ in range(16):
            if not queue:
                break
            cur = queue.pop(0)
            if cur in visited or cur not in all_objs:
                continue
            visited.add(cur)
            obj = all_objs[cur]
            rm = obj.get("raw_metadata", {})
            otype = obj.get("object_type", "")

            if otype == "ADSO":
                from generators.t7_adso import ADSODataMigrator
                _ingest_fields(ADSODataMigrator(self.repo, self.space_name)._normalize_fields(rm, adso_tech_name=cur), overwrite=True)
            else:
                _ingest_fields(rm.get("fields") or rm.get("datasource_schema") or [], overwrite=False)

            for _, cand in all_objs.items():
                crm = cand.get("raw_metadata", {})
                ctype = cand.get("object_type", "")
                if ctype == "TRANSFORMATION":
                    if str(crm.get("source_provider") or crm.get("source_obj") or "").upper() == cur:
                        tgt = str(crm.get("target_provider") or crm.get("target_obj") or "").upper()
                        if tgt and tgt not in visited:
                            queue.append(tgt)
                elif ctype == "COMPOSITE_PROVIDER":
                    if cur in [str(s).upper() for s in crm.get("sources", [])]:
                        _ingest_fields(crm.get("fields", []), overwrite=False)

        return specs

    def resolve_staging_fields(self, tech_name: str) -> List[Dict[str, Any]]:
        """
        Return ordered schema fields for a DATASOURCE or INFOSOURCE, inferring missing
        columns & keys from outgoing/incoming Transformations and downstream ADSOs/CPs.
        """
        obj = self._lookup_obj(tech_name)
        if not obj:
            return []
        rm = obj.get("raw_metadata", {})
        base_fields = list(rm.get("fields") or rm.get("datasource_schema") or [])
        downstream_specs = self._collect_downstream_field_specs(tech_name)

        ordered_names: List[str] = []
        by_name: Dict[str, Dict[str, Any]] = {}
        for f in base_fields:
            fn = str(f.get("name", "")).upper().strip()
            if fn and not self.is_sid_field(fn) and fn not in by_name:
                ordered_names.append(fn)
                by_name[fn] = self.merge_field_spec(downstream_specs.get(fn, {}), f, prefer_candidate=True)

        # Include any column referenced by Transformations sourcing from or targeting tech_name
        if hasattr(self.repo, "get_all_objects"):
            up_name = tech_name.upper().strip()
            for o in self.repo.get_all_objects():
                if o.get("object_type") != "TRANSFORMATION":
                    continue
                trm = o.get("raw_metadata", {})
                src_p = str(trm.get("source_provider") or trm.get("source_obj") or "").upper()
                tgt_p = str(trm.get("target_provider") or trm.get("target_obj") or "").upper()
                if src_p == up_name or tgt_p == up_name:
                    for m in trm.get("mappings") or trm.get("field_mappings") or []:
                        cols = (m.get("source_fields") or []) if src_p == up_name else (m.get("target_fields") or [])
                        if not cols and m.get("source"):
                            cols = [m.get("source")]
                        for col in cols:
                            cn = str(col).upper().strip()
                            if cn and not self.is_sid_field(cn) and cn not in by_name:
                                ordered_names.append(cn)
                                by_name[cn] = dict(downstream_specs.get(cn, {"name": cn, "type": "CHAR", "length": 30}))

        resolved: List[Dict[str, Any]] = []
        for fn in ordered_names:
            spec = dict(by_name[fn])
            spec.setdefault("name", fn)
            resolved.append(spec)
        if not resolved:
            resolved = [{"name": "OBJECT_ID", "type": "CHAR", "length": 30, "is_key": True, "label": "Object Key"}]
        elif not any(bool(f.get("is_key")) for f in resolved):
            conn_keys = self.collect_connected_key_names(self.repo, tech_name)
            if conn_keys:
                for f in resolved:
                    if str(f.get("name", "")).upper() in conn_keys:
                        f["is_key"] = True
            self.ensure_primary_key_fields(resolved)
        return resolved

    def build_staging_entity_definition(self, obj: Dict[str, Any]) -> Dict[str, Any]:
        """Build Datasphere CSN Local Table entity for a DataSource or InfoSource (0 missing refs)."""
        tech_name = obj["tech_name"]
        fields = self.resolve_staging_fields(tech_name)
        elements: Dict[str, Any] = {}
        for f in fields:
            fn = f["name"]
            csn_t = self.map_bw_datatype_to_csn(
                f.get("type", "CHAR"),
                int(f.get("length", 30) or 30),
                int(f.get("decimals", 0) or 0),
            )
            elem: Dict[str, Any] = {
                **csn_t,
                "@EndUserText.label": f.get("label") or fn,
            }
            if f.get("is_key"):
                elem["key"] = True
            elements[fn] = elem
        return {
            self.qualify_name(tech_name): {
                "kind": "entity",
                "@EndUserText.label": obj.get("description") or tech_name,
                "elements": elements,
            }
        }

    def transpile_abap_to_sql(self, abap_code: str, routine_type: str = "START_ROUTINE") -> Dict[str, Any]:
        """Analyze and transpile common ABAP routine patterns to SQL expressions."""
        sql_clauses: List[str] = []
        warnings: List[str] = []

        if not abap_code:
            return {"sql": "", "warnings": []}

        clean_abap = abap_code.strip()
        upper_abap = clean_abap.upper()

        if any(pat in upper_abap for pat in self.COMPLEX_ABAP_PATTERNS):
            warnings.append(f"Complex ABAP in {routine_type} requiring human review: {clean_abap[:80]}...")
            return {
                "sql": f"/* MANUAL REWORK REQUIRED: {clean_abap} */",
                "warnings": warnings,
            }

        delete_match = re.search(r"DELETE\s+SOURCE_PACKAGE\s+WHERE\s+(.*?)\.", clean_abap, re.IGNORECASE | re.DOTALL)
        if delete_match:
            abap_cond = delete_match.group(1).strip()
            sql_cond = re.sub(r"(\w+)\s+IS\s+INITIAL", r"(\1 IS NULL OR \1 = '')", abap_cond, flags=re.IGNORECASE)
            sql_clauses.append(f"WHERE NOT ({sql_cond})")

        result_match = re.search(r"RESULT\s*=\s*SOURCE_FIELDS-(\w+)\s*(.*?)\.", clean_abap, re.IGNORECASE)
        if result_match:
            field = result_match.group(1)
            expr = result_match.group(2).strip()
            sql_clauses.append(f'("{field}" {expr})' if expr else f'"{field}"')

        if not sql_clauses:
            warnings.append(f"Complex ABAP in {routine_type} requiring human review: {clean_abap[:80]}...")
            sql_clauses.append(f"/* MANUAL REWORK REQUIRED: {clean_abap} */")

        return {
            "sql": "\n".join(sql_clauses),
            "warnings": warnings,
        }

    def convert_formula_to_sql(self, formula_expr: str) -> str:
        """Transpile BW Formula expressions into SQL dialect expressions."""
        if not formula_expr:
            return ""

        expr = formula_expr.strip()

        if_match = re.search(r"IF\s*\((.*?),(.*?),(.*?)\)", expr, re.IGNORECASE)
        if if_match:
            cond, v1, v2 = if_match.group(1).strip(), if_match.group(2).strip(), if_match.group(3).strip()
            return f"CASE WHEN {cond} THEN {v1} ELSE {v2} END"

        concat_match = re.search(r"CONCATENATE\s*\((.*?),(.*?)\)", expr, re.IGNORECASE)
        if concat_match:
            a, b = concat_match.group(1).strip(), concat_match.group(2).strip()
            return f"CONCAT({a}, {b})"

        diff_match = re.search(r"DATE_DIFF\s*\((.*?),(.*?)\)", expr, re.IGNORECASE)
        if diff_match:
            d1, d2 = diff_match.group(1).strip(), diff_match.group(2).strip()
            return f"DAYS_BETWEEN({d2}, {d1})"

        return expr

    def translate_transformation(
        self,
        tran_id: str,
        overrides: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Convert BW Transformation object into Datasphere SQL View CSN model."""
        ov = overrides or {}
        query = "SELECT tran_id, source_obj, target_obj, rule_type, field_mappings, routines_abap FROM transformations WHERE tran_id = ?"
        rows = self.repo.query_all(query, [tran_id])

        if rows:
            row = rows[0]
            source_obj = row[1]
            target_obj = row[2]
            rule_type = row[3]
            mappings = json.loads(row[4]) if isinstance(row[4], str) else row[4]
            routines = json.loads(row[5]) if isinstance(row[5], str) else row[5]
        else:
            obj = self.repo.get_object(tran_id) if hasattr(self.repo, "get_object") else None
            if not obj or obj.get("object_type") != "TRANSFORMATION":
                raise ValueError(f"Transformation {tran_id} not found")
            rm = obj.get("raw_metadata", {})
            source_obj = rm.get("source_provider") or rm.get("source_obj") or "UNKNOWN_SRC"
            target_obj = rm.get("target_provider") or rm.get("target_obj") or "UNKNOWN_TGT"
            routines = rm.get("routines") or rm.get("routines_abap") or []
            rule_type = rm.get("rule_type") or ("ROUTINE" if routines else "DIRECT")
            mappings = rm.get("field_mappings") or rm.get("mappings") or []

        # Resolve authoritative DDIC field specs from source/target providers & InfoObjects
        spec_lookup = self._collect_downstream_field_specs(source_obj)
        if not spec_lookup:
            spec_lookup = self._collect_downstream_field_specs(target_obj)

        # Resolve emitted columns on source_obj so CQN never references a non-existent source column
        source_field_names: set[str] = set()
        src_obj_rec = self._lookup_obj(source_obj)
        if src_obj_rec:
            src_type = src_obj_rec.get("object_type", "")
            if src_type == "ADSO":
                from generators.t7_adso import ADSODataMigrator
                src_flds = ADSODataMigrator(self.repo, self.space_name)._normalize_fields(
                    src_obj_rec.get("raw_metadata", {}), adso_tech_name=source_obj
                )
                source_field_names = {str(f.get("name", "")).upper().strip() for f in src_flds if f.get("name")}
            elif src_type in ("DATASOURCE", "INFOSOURCE"):
                src_flds = self.resolve_staging_fields(source_obj)
                source_field_names = {str(f.get("name", "")).upper().strip() for f in src_flds if f.get("name")}
            elif src_type == "COMPOSITE_PROVIDER":
                src_flds = src_obj_rec.get("raw_metadata", {}).get("fields", [])
                source_field_names = {str(f.get("name", "")).upper().strip() for f in src_flds if isinstance(f, dict) and f.get("name")}

        select_cols: List[str] = []
        cqn_cols: List[Any] = []
        elements: Dict[str, Any] = {}
        all_warnings: List[str] = []

        for m in mappings:
            tgt_list = m.get("target_fields") or ([m.get("target")] if m.get("target") else [])
            src_list = m.get("source_fields") or ([m.get("source")] if m.get("source") else [])
            src = str(src_list[0]).strip() if src_list else ""
            tgt = str(tgt_list[0]).strip() if tgt_list else src
            rule = str(m.get("rule") or m.get("rule_type") or "DIRECT").upper()
            if not tgt or self.is_sid_field(src) or self.is_sid_field(tgt):
                continue

            has_src_col = bool(src) and (not source_field_names or src.upper() in source_field_names)
            is_numeric_tgt = any(tok in str(tgt).upper() for tok in ("AMOUNT", "NET", "VAL", "QTY", "MENGE", "KTMNG"))

            if rule == "DIRECT" and has_src_col:
                select_cols.append(f'    "{src}"' if src == tgt else f'    "{src}" AS "{tgt}"')
                cqn_cols.append(self.build_cqn_col(src, tgt))
            elif rule == "CONSTANT":
                const_raw = m.get("constant_val", "")
                const_val = str(const_raw).replace("'", "''")
                select_cols.append(f"    '{const_val}' AS \"{tgt}\"")
                cqn_cols.append({"val": str(const_raw), "as": tgt})
            elif rule == "FORMULA":
                formula_sql = self.convert_formula_to_sql(m.get("formula_expr", ""))
                if has_src_col:
                    select_cols.append(f'    {formula_sql or f"\"{src}\""} AS "{tgt}"')
                    cqn_cols.append(self.build_cqn_col(src, tgt))
                else:
                    fallback_val: Any = 0 if is_numeric_tgt else ""
                    select_cols.append(f'    {formula_sql or ("0" if is_numeric_tgt else "\'\'")} AS "{tgt}"')
                    cqn_cols.append({"val": fallback_val, "as": tgt})
            elif has_src_col:
                select_cols.append(f'    "{src}"' if src == tgt else f'    "{src}" AS "{tgt}"')
                cqn_cols.append(self.build_cqn_col(src, tgt))
            elif src:
                all_warnings.append(f"Transformation {tran_id}: source column '{src}' absent on '{source_obj}', mapped safely as fallback for '{tgt}'.")
                fallback_val = 0 if is_numeric_tgt else ""
                select_cols.append(f"    {0 if is_numeric_tgt else '\'\''} AS \"{tgt}\"")
                cqn_cols.append({"val": fallback_val, "as": tgt})

            fspec = spec_lookup.get(tgt.upper()) or spec_lookup.get(src.upper()) or {}
            if fspec:
                csn_t = self.map_bw_datatype_to_csn(
                    fspec.get("type", "CHAR"),
                    int(fspec.get("length", 30) or 30),
                    int(fspec.get("decimals", 0) or 0),
                )
                elem_def: Dict[str, Any] = {
                    **csn_t,
                    "@EndUserText.label": fspec.get("label") or tgt,
                }
                if fspec.get("is_key"):
                    elem_def["key"] = True
                if self.is_measure_element(tgt, elem_def):
                    elem_def["@Analytics.measure"] = True
                    elem_def["@Aggregation.default"] = "#SUM"
                elements[tgt] = elem_def
            else:
                is_amount = any(tok in str(tgt).upper() for tok in ("AMOUNT", "NET", "VAL", "QTY", "MENGE"))
                elements[tgt] = (
                    {"type": "cds.Decimal", "precision": 17, "scale": 2, "@EndUserText.label": tgt, "@Analytics.measure": True, "@Aggregation.default": "#SUM"}
                    if is_amount
                    else {"type": "cds.String", "length": 30, "@EndUserText.label": tgt}
                )

        where_clauses: List[str] = []
        for r in routines:
            t_res = self.transpile_abap_to_sql(r.get("abap_code", ""), r.get("routine_type") or r.get("rule_type") or "ROUTINE")
            all_warnings.extend(t_res["warnings"])
            if t_res["sql"].startswith("WHERE"):
                where_clauses.append(t_res["sql"])
            elif "MANUAL REWORK REQUIRED" in t_res["sql"]:
                select_cols.append(f"    {t_res['sql']}")

        if not select_cols:
            select_cols = ["    *"]

        added_rc = self.ensure_cube_requirements(elements, add_record_count=True)
        if added_rc and not any(isinstance(c, dict) and c.get("as") == "RECORD_COUNT" for c in cqn_cols):
            cqn_cols.append({"val": 1, "as": "RECORD_COUNT"})
            if select_cols != ["    *"]:
                select_cols.append('    1 AS "RECORD_COUNT"')

        source_qualified = self.qualify_name(source_obj)
        source_entity = f'"{self.space_name}"."{source_obj}"' if self.space_name else f'"{source_obj}"'
        sql_query = "SELECT\n" + ",\n".join(select_cols) + f"\nFROM {source_entity}"
        if where_clauses:
            sql_query += "\n" + "\n".join(where_clauses)

        cqn_query = self.build_cqn_select(
            from_clause={"ref": self.split_entity_ref(source_qualified)},
            columns=cqn_cols or ["*"],
        )

        view_name = self.qualify_name(f"V_{source_obj}_TO_{target_obj}")
        definitions: Dict[str, Any] = {
            view_name: {
                "kind": "entity",
                "@EndUserText.label": f"View for {tran_id} ({source_obj} -> {target_obj})",
                "@Analytics.dataCategory": "#CUBE",
                "elements": elements,
                "query": cqn_query,
                "migration_metadata": {
                    "tran_id": tran_id,
                    "rule_type": rule_type,
                    "warnings": all_warnings,
                },
            }
        }

        if ov.get("_update_status", True) and hasattr(self.repo, "update_status"):
            warn_code = "COMPLEX_ABAP_ROUTINE" if all_warnings else None
            self.repo.update_status(tran_id, "GENERATED", warning_code=warn_code)

        return {
            "csn": self.create_csn_document(definitions),
            "sql": sql_query,
            "warnings": all_warnings,
        }
