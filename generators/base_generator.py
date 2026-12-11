"""
Base Generator for SAP Datasphere Core Schema Notation (CSN / JSON v2.0)
Provides CSN v2.0 envelope builders, structured CQN AST helpers, #CUBE key/measure enforcement,
pure-SELECT SQL helpers, and SAP BW-to-CDS type mapping.
"""

import copy
import re
from typing import Any, Dict, List, Optional, Tuple


class BaseCSNGenerator:
    """Base CSN v2.0 builder, CQN AST helper, and SAP BW-to-CDS type mapper."""

    SID_PREFIXES = ("/BI0/S", "/BI0/X", "/BI0/Y", "/BIC/S", "/BIC/X", "/BIC/Y")
    MEASURE_NAME_TOKENS = ("AMOUNT", "NET", "VAL", "QTY", "QUANT", "MENGE", "BRTWR", "NETWR", "PREIS", "DMBTR", "WRBTR", "COUNT", "SUM")

    def __init__(self, space_name: str = "") -> None:
        self.space_name = self.validate_namespace(space_name)

    @staticmethod
    def validate_namespace(space_name: str) -> str:
        """Reject SAP-reserved namespaces (SAP_*) that fail Datasphere Space import."""
        cleaned = (space_name or "").strip()
        if cleaned.upper().startswith("SAP_"):
            raise ValueError(
                f"Namespace '{cleaned}' is reserved by SAP. Leave namespace empty for Active Space import or use a custom non-SAP_ prefix."
            )
        return cleaned

    def qualify_name(self, object_name: str) -> str:
        """Return namespace-qualified name if custom namespace is set, else unprefixed object name."""
        return f"{self.space_name}.{object_name}" if self.space_name else object_name

    @classmethod
    def is_sid_field(cls, field_name: str) -> bool:
        """Return True if field_name is a BW integer surrogate key (SID) that must be suppressed."""
        upper = field_name.upper().strip()
        if any(upper.startswith(p) for p in cls.SID_PREFIXES):
            return True
        if upper == "SID" or upper.endswith("_SID"):
            return True
        return False

    def create_csn_document(self, definitions: Dict[str, Any]) -> Dict[str, Any]:
        """Wrap definitions dictionary into valid SAP Datasphere CSN v2.0 document format."""
        return {
            "$version": "2.0",
            "meta": {
                "creator": "BW4HANA-Datasphere-Migration-Accelerator",
                "version": "2.0.0",
            },
            "definitions": definitions,
        }

    @classmethod
    def is_measure_element(cls, name: str, elem_def: Dict[str, Any]) -> bool:
        """Return True if element represents an analytical measure rather than a key/attribute."""
        if not isinstance(elem_def, dict):
            return False
        if elem_def.get("type") == "cds.Association":
            return False
        if elem_def.get("@Analytics.measure") or elem_def.get("@Analytics.Measure"):
            return True
        if elem_def.get("key") is True:
            return False
        if elem_def.get("@Semantics.amount.currencyCode") or elem_def.get("@Semantics.quantity.unitOfMeasure"):
            return True
        cds_type = str(elem_def.get("type", ""))
        upper_name = name.upper().strip()
        if cds_type in ("cds.Decimal", "cds.Double"):
            return True
        if cds_type == "cds.Integer" and any(tok in upper_name for tok in cls.MEASURE_NAME_TOKENS):
            return True
        return False

    @classmethod
    def ensure_cube_requirements(
        cls,
        elements: Dict[str, Any],
        add_record_count: bool = True,
    ) -> bool:
        """
        Ensure a #CUBE view entity satisfies SAP Datasphere CSN requirements:
          1) Mark measures with @Analytics.measure = true and @Aggregation.default = '#SUM'.
          2) Ensure at least one primary key element exists (promote first non-measure scalar if missing).
          3) Optionally add RECORD_COUNT fallback measure when no measure exists.
        Returns True if a synthetic RECORD_COUNT measure was added.
        """
        if not isinstance(elements, dict):
            return False

        has_key = False
        has_measure = False
        first_dim_candidate: Optional[str] = None
        first_scalar_candidate: Optional[str] = None

        for ename, edef in elements.items():
            if not isinstance(edef, dict) or edef.get("type") == "cds.Association":
                continue
            if first_scalar_candidate is None:
                first_scalar_candidate = ename
            if edef.get("key") is True:
                has_key = True
            if cls.is_measure_element(ename, edef):
                edef.setdefault("@Analytics.measure", True)
                edef.setdefault("@Aggregation.default", "#SUM")
                has_measure = True
            elif first_dim_candidate is None:
                first_dim_candidate = ename

        if not has_key:
            pk_name = first_dim_candidate or first_scalar_candidate
            if pk_name and isinstance(elements.get(pk_name), dict):
                elements[pk_name]["key"] = True

        if not has_measure and add_record_count:
            elements["RECORD_COUNT"] = {
                "type": "cds.Integer",
                "@EndUserText.label": "Record Count",
                "@Analytics.measure": True,
                "@Aggregation.default": "#SUM",
            }
            return True
        return False

    @staticmethod
    def build_cqn_col(
        src_col: str,
        tgt_col: Optional[str] = None,
        table_alias: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Build a CSN CQN column reference object."""
        ref = [table_alias, src_col] if table_alias else [src_col]
        col: Dict[str, Any] = {"ref": ref}
        if tgt_col and tgt_col != src_col:
            col["as"] = tgt_col
        return col

    @staticmethod
    def build_cqn_join_on(
        conditions: List[Dict[str, Any]],
        left_alias: str = "L",
        right_alias: str = "R",
        transform_left: Optional[Any] = None,
        transform_right: Optional[Any] = None,
    ) -> List[Any]:
        """Build a CSN CQN join ON predicate token list."""
        on_tokens: List[Any] = []
        for c in conditions or []:
            lf_raw = str(c.get("left_field", c.get("field", ""))).strip()
            rf_raw = str(c.get("right_field", c.get("field", ""))).strip()
            if not lf_raw or not rf_raw or BaseCSNGenerator.is_sid_field(lf_raw) or BaseCSNGenerator.is_sid_field(rf_raw):
                continue
            lf = transform_left(lf_raw) if transform_left else lf_raw
            rf = transform_right(rf_raw) if transform_right else rf_raw
            if on_tokens:
                on_tokens.append("and")
            on_tokens.extend([{"ref": [left_alias, lf]}, "=", {"ref": [right_alias, rf]}])
        if not on_tokens:
            on_tokens = [{"val": 1}, "=", {"val": 1}]
        return on_tokens

    @staticmethod
    def build_cqn_select(
        from_clause: Dict[str, Any],
        columns: Optional[List[Any]] = None,
        where_tokens: Optional[List[Any]] = None,
    ) -> Dict[str, Any]:
        """Build a CSN CQN SELECT query object."""
        select_body: Dict[str, Any] = {
            "from": from_clause,
            "columns": columns if columns else ["*"],
        }
        if where_tokens:
            select_body["where"] = where_tokens
        return {"SELECT": select_body}

    @staticmethod
    def build_cqn_union(branches: List[Dict[str, Any]], union_all: bool = True) -> Dict[str, Any]:
        """Build a CSN CQN SET union query object matching SAP Datasphere CQN."""
        if len(branches) == 1:
            return branches[0]
        return {
            "SET": {
                "op": "union",
                "all": union_all,
                "args": branches,
            }
        }

    @staticmethod
    def split_entity_ref(entity_name: str) -> List[str]:
        """Split qualified entity reference into CQN ref array."""
        return [part for part in str(entity_name).split(".") if part] or [str(entity_name)]

    def map_bw_datatype_to_csn(self, bw_type: str, length: int = 0, decimals: int = 0) -> Dict[str, Any]:
        """Map SAP BW Data Types to CSN Data Types."""
        bw_type = bw_type.upper().strip()
        if bw_type in ["CHAR", "UNIT", "CUKY", "SSTRING"]:
            return {"type": "cds.String", "length": length if length > 0 else 100}
        if bw_type == "NUMC":
            return {"type": "cds.String", "length": length if length > 0 else 10}
        if bw_type == "DATS":
            return {"type": "cds.Date"}
        if bw_type == "TIMS":
            return {"type": "cds.Time"}
        if bw_type in ["DEC", "CURR", "QUAN"]:
            return {"type": "cds.Decimal", "precision": length if length > 0 else 17, "scale": decimals}
        if bw_type in ["INT1", "INT2", "INT4", "INT8", "INTEGER"]:
            return {"type": "cds.Integer"}
        if bw_type in ["FLTP"]:
            return {"type": "cds.Double"}
        if bw_type in ["RAW", "RAWSTRING"]:
            return {"type": "cds.Binary"}
        if bw_type in ["LCHR", "STRG", "STRING"]:
            return {"type": "cds.LargeString"}
        return {"type": "cds.String", "length": 255}

    @classmethod
    def ensure_primary_key_fields(cls, fields: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Ensure at least one non-measure field is marked is_key=True when metadata omits key flags."""
        if not fields or any(bool(f.get("is_key")) for f in fields):
            return fields
        for f in fields:
            if str(f.get("type", "")).upper() not in ("CURR", "QUAN", "DEC", "FLTP"):
                f["is_key"] = True
                return fields
        fields[0]["is_key"] = True
        return fields

    @classmethod
    def merge_field_spec(
        cls,
        existing: Dict[str, Any],
        candidate: Dict[str, Any],
        prefer_candidate: bool = False,
    ) -> Dict[str, Any]:
        """
        Merge two BW DDIC field definitions without narrowing numeric precision/scale
        or string length across upstream/downstream pipeline layers.
        """
        if not existing:
            return dict(candidate)
        if not candidate:
            return dict(existing)

        base = dict(candidate if prefer_candidate else existing)
        other = existing if prefer_candidate else candidate
        for k in ("name", "type", "length", "decimals", "label", "infoobject", "unit_ref", "curr_ref"):
            if (base.get(k) is None or base.get(k) == "") and other.get(k) not in (None, ""):
                base[k] = other[k]
        if existing.get("is_key") or candidate.get("is_key"):
            base["is_key"] = True

        t_base = str(base.get("type", "")).upper().strip()
        t_other = str(other.get("type", "")).upper().strip()
        if t_base in ("DEC", "CURR", "QUAN") and t_other in ("DEC", "CURR", "QUAN"):
            base["length"] = max(int(existing.get("length") or 0), int(candidate.get("length") or 0)) or base.get("length") or 17
            base["decimals"] = max(int(existing.get("decimals") or 0), int(candidate.get("decimals") or 0))
        elif not prefer_candidate and t_base in ("CHAR", "NUMC", "SSTRING") and t_other in ("CHAR", "NUMC", "SSTRING"):
            base["length"] = max(int(existing.get("length") or 0), int(candidate.get("length") or 0)) or base.get("length") or 30
        return base

    @staticmethod
    def _csn_elem_to_hana_sql(elem: Dict[str, Any]) -> str:
        """Convert a CSN scalar element definition to a HANA Cloud SQL type for CAST(NULL AS ...)."""
        t = str(elem.get("type", "cds.String"))
        if t == "cds.Decimal":
            p = max(int(elem.get("precision") or 17), 1)
            s = max(int(elem.get("scale") or 0), 0)
            return f"DECIMAL({p}, {s})"
        if t == "cds.Integer":
            return "INTEGER"
        if t == "cds.Double":
            return "DOUBLE"
        if t == "cds.Date":
            return "DATE"
        if t == "cds.Time":
            return "TIME"
        if t == "cds.Binary":
            return "VARBINARY(255)"
        if t == "cds.LargeString":
            return "NCLOB"
        length = max(int(elem.get("length") or 30), 1)
        return f"NVARCHAR({length})"

    @staticmethod
    def _csn_types_compatible(src_elem: Any, tgt_elem: Any) -> bool:
        """Return True only when src_elem and tgt_elem share a compatible UNION ALL CSN type."""
        if not isinstance(src_elem, dict) or not isinstance(tgt_elem, dict):
            return False
        if src_elem.get("type") == "cds.Association" or tgt_elem.get("type") == "cds.Association":
            return False
        st = src_elem.get("type")
        tt = tgt_elem.get("type")
        if not st or st != tt:
            return False
        if st == "cds.Decimal":
            return (
                int(src_elem.get("precision") or 17) == int(tgt_elem.get("precision") or 17)
                and int(src_elem.get("scale") or 0) == int(tgt_elem.get("scale") or 0)
            )
        if st == "cds.String":
            return int(src_elem.get("length") or 100) <= int(tgt_elem.get("length") or 100)
        return True

    def build_main_lineage_view(
        self,
        definitions: Dict[str, Any],
        root_tech_name: str,
        primary_entity: Optional[str] = None,
    ) -> Optional[Tuple[str, Dict[str, Any], str]]:
        """
        Build a top-level #CUBE SQL View (`MAIN_VIEW_<ROOT>`) that exposes exact data from
        the primary entity while wiring every other entity (Views, ADSOs, DataSources,
        InfoSources, InfoObjects) via `WHERE 1 = 0` UNION ALL branches so SAP Datasphere
        Impact and Lineage Analysis shows the complete end-to-end flow under one searchable view.
        """
        if not definitions:
            return None

        clean_root = re.sub(r"[^A-Za-z0-9_]", "_", str(root_tech_name or "MODEL")).strip("_").upper() or "MODEL"
        if clean_root.startswith("SAP_"):
            clean_root = f"BW_{clean_root}"
        raw_view_name = f"MAIN_VIEW_{clean_root}"[:64]
        main_view_name = self.qualify_name(raw_view_name)
        if main_view_name in definitions:
            return None

        candidates = [
            k
            for k, v in definitions.items()
            if isinstance(v, dict)
            and v.get("kind", "entity") != "analyticModel"
            and not k.upper().startswith("MAIN_VIEW_")
            and v.get("elements")
        ]
        if not candidates:
            return None

        def _pick_primary() -> str:
            if primary_entity and primary_entity in candidates:
                return primary_entity
            q_root = self.qualify_name(root_tech_name)
            for cand in (q_root, root_tech_name):
                if cand in candidates:
                    return cand
            # Prefer highest analytical layer: non-V_ #CUBE -> V_* #CUBE -> #FACT -> #STAGING -> #DIMENSION
            for cat in ("#CUBE", "#FACT", "#STAGING", "#DIMENSION"):
                for k in candidates:
                    if definitions[k].get("@Analytics.dataCategory") == cat and not k.upper().startswith("V_"):
                        return k
                for k in candidates:
                    if definitions[k].get("@Analytics.dataCategory") == cat:
                        return k
            return candidates[0]

        prim_key = _pick_primary()
        prim_elems = definitions[prim_key].get("elements", {})

        main_elements: Dict[str, Any] = {}
        for col, cdef in prim_elems.items():
            if not isinstance(cdef, dict) or cdef.get("type") == "cds.Association" or self.is_sid_field(col):
                continue
            elem_copy = copy.deepcopy(cdef)
            elem_copy.pop("@Common.Text", None)
            elem_copy.pop("@ObjectModel.text.association", None)
            main_elements[col] = elem_copy

        if not main_elements:
            return None

        self.ensure_cube_requirements(main_elements, add_record_count=True)

        # Primary branch projects real data from prim_key
        branch_entities = [prim_key] + [k for k in candidates if k != prim_key]
        cqn_branches: List[Dict[str, Any]] = []
        sql_branches: List[str] = []

        for idx, b_ent in enumerate(branch_entities):
            b_elems = definitions[b_ent].get("elements", {})
            cqn_cols: List[Any] = []
            sql_cols: List[str] = []
            for col, tgt_def in main_elements.items():
                if idx == 0:
                    if col in prim_elems:
                        cqn_cols.append(self.build_cqn_col(col))
                        sql_cols.append(f'    "{col}"')
                    else:
                        cqn_cols.append({"val": 1, "as": col})
                        sql_cols.append(f'    1 AS "{col}"')
                else:
                    if col in b_elems and self._csn_types_compatible(b_elems[col], tgt_def):
                        cqn_cols.append(self.build_cqn_col(col))
                        sql_cols.append(f'    "{col}"')
                    else:
                        cqn_cols.append({"val": None, "as": col})
                        sql_cols.append(f'    CAST(NULL AS {self._csn_elem_to_hana_sql(tgt_def)}) AS "{col}"')

            where_cqn = None if idx == 0 else [{"val": 1}, "=", {"val": 0}]
            cqn_branches.append(
                self.build_cqn_select(
                    from_clause={"ref": self.split_entity_ref(b_ent)},
                    columns=cqn_cols,
                    where_tokens=where_cqn,
                )
            )
            b_sql_from = ".".join(f'"{p}"' for p in self.split_entity_ref(b_ent))
            sel_sql = "SELECT\n" + ",\n".join(sql_cols) + f"\nFROM {b_sql_from}"
            if idx > 0:
                sel_sql += "\nWHERE 1 = 0"
            sql_branches.append(sel_sql)

        cqn_query = cqn_branches[0] if len(cqn_branches) == 1 else self.build_cqn_union(cqn_branches, union_all=True)
        main_sql = "\n\nUNION ALL\n\n".join(sql_branches)

        main_def: Dict[str, Any] = {
            "kind": "entity",
            "@EndUserText.label": f"Main End-to-End View ({clean_root})",
            "@Analytics.dataCategory": "#CUBE",
            "elements": main_elements,
            "query": cqn_query,
        }
        return main_view_name, main_def, main_sql

    def attach_main_lineage_view(
        self,
        csn_doc: Dict[str, Any],
        root_tech_name: str,
        primary_entity: Optional[str] = None,
    ) -> Optional[str]:
        """Attach `MAIN_VIEW_<ROOT>` to an existing CSN document's `definitions` in place."""
        defs = csn_doc.get("definitions") if isinstance(csn_doc, dict) else None
        if not isinstance(defs, dict):
            return None
        built = self.build_main_lineage_view(defs, root_tech_name, primary_entity=primary_entity)
        if not built:
            return None
        mv_name, mv_def, _ = built
        defs[mv_name] = mv_def
        return mv_name

    @classmethod
    def collect_connected_key_names(cls, repo: Any, tech_name: str) -> set[str]:
        """Infer key column names from connected downstream/upstream ADSOs or InfoObjects."""
        key_names: set[str] = set()
        if not tech_name or not hasattr(repo, "get_all_objects"):
            return key_names
        up_name = tech_name.upper().strip()
        all_objs = {str(o.get("tech_name", "")).upper(): o for o in repo.get_all_objects()}
        neighbor_names: List[str] = []
        for o in all_objs.values():
            if o.get("object_type") != "TRANSFORMATION":
                continue
            rm = o.get("raw_metadata", {})
            src_p = str(rm.get("source_provider") or rm.get("source_obj") or "").upper()
            tgt_p = str(rm.get("target_provider") or rm.get("target_obj") or "").upper()
            if src_p == up_name and tgt_p:
                neighbor_names.append(tgt_p)
            elif tgt_p == up_name and src_p:
                neighbor_names.append(src_p)
        for nb in neighbor_names:
            nb_obj = all_objs.get(nb)
            if not nb_obj:
                continue
            nb_meta = nb_obj.get("raw_metadata", {})
            for k in nb_meta.get("keys") or []:
                k_up = (k.get("name") if isinstance(k, dict) else str(k)).upper().strip()
                if k_up and not cls.is_sid_field(k_up):
                    key_names.add(k_up)
            for f in nb_meta.get("fields") or []:
                if isinstance(f, dict) and f.get("is_key") and f.get("name"):
                    fn = str(f["name"]).upper().strip()
                    if fn and not cls.is_sid_field(fn):
                        key_names.add(fn)
        return key_names
