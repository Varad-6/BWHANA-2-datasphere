"""
T5: Master Data Migrator (Path 2 — InfoObjects Flow)
Converts BW InfoObjects (Characteristics, Key Figures, Attributes, Texts, Compounding,
Time-Dependent Attributes, Hierarchies) into SAP Datasphere Local Tables / Dimensions
and Semantic Association metadata.
Enforces SID suppression and composite primary keys for compounded InfoObjects.
"""

from typing import Any, Dict, List, Optional
from generators.base_generator import BaseCSNGenerator


class MasterDataMigrator(BaseCSNGenerator):
    """Converts Path 2 InfoObjects into SAP CSN v1.0 Dimension, Text & Hierarchy entities."""

    def __init__(self, repo_manager: Any, space_name: str = "") -> None:
        super().__init__(space_name)
        self.repo = repo_manager

    def _lookup_object(self, tech_name: str) -> Optional[Dict[str, Any]]:
        if hasattr(self.repo, "get_object"):
            return self.repo.get_object(tech_name)
        return next((o for o in self.repo.get_all_objects() if o["tech_name"] == tech_name), None)

    def convert_infoobject(
        self,
        io_tech_name: str,
        overrides: Optional[Dict[str, Any]] = None,
        _visited: Optional[set] = None,
    ) -> Dict[str, Any]:
        """Convert single InfoObject into self-contained Datasphere CSN entity structure."""
        io_obj = self._lookup_object(io_tech_name)
        if not io_obj:
            raise ValueError(f"InfoObject {io_tech_name} not found in metadata repository")

        visited = set(_visited or ())
        visited.add(io_tech_name)

        meta = io_obj.get("raw_metadata", {})
        ov = overrides or {}
        io_type = meta.get("io_type", "CHA")
        desc = ov.get("description") or io_obj.get("description", io_tech_name)
        target_base = (ov.get("target_name") or io_tech_name).strip()

        datatype = ov.get("datatype") or meta.get("datatype", "CHAR")
        length = int(ov.get("length") or meta.get("length", 10) or 10)
        decimals = int(ov.get("decimals") or meta.get("decimals", 0) or 0)

        compounding: List[str] = ov.get("compounding") if ov.get("compounding") is not None else meta.get("compounding", [])
        attributes: List[str] = ov.get("attributes") if ov.get("attributes") is not None else meta.get("attributes", [])

        strict_mirror = bool(ov.get("strict_mirror", False))
        if strict_mirror:
            has_texts = bool(meta.get("has_texts", False)) and bool(ov.get("include_texts", True))
            has_td = bool(meta.get("has_time_dependent", False)) and bool(ov.get("include_time_dependent", False))
            has_hier = bool(meta.get("has_hierarchies", False)) and bool(ov.get("include_hierarchy", False))
        else:
            has_texts = bool(ov.get("include_texts")) if "include_texts" in ov else bool(meta.get("has_texts", False))
            has_td = bool(ov.get("include_time_dependent")) if "include_time_dependent" in ov else bool(meta.get("has_time_dependent", False))
            has_hier = bool(ov.get("include_hierarchy")) if "include_hierarchy" in ov else bool(meta.get("has_hierarchies", False))

        # Optional per-column filtering & renaming from Studio editor
        col_rules: Dict[str, Dict[str, Any]] = {}
        for cr in ov.get("columns") or []:
            src_col = str(cr.get("source_field") or cr.get("name") or "").upper().strip()
            if src_col:
                col_rules[src_col] = {
                    "include": bool(cr.get("include", True)),
                    "target_column": str(cr.get("target_column") or src_col).strip() or src_col,
                    "label": str(cr.get("label") or "").strip(),
                }

        key_rule = col_rules.get(io_tech_name.upper(), {})
        key_col_name = (ov.get("key_target_name") or key_rule.get("target_column") or io_tech_name).strip()
        key_label = key_rule.get("label") or desc

        definitions: Dict[str, Any] = {}
        bundled_ref_defs: Dict[str, Any] = {}
        entity_name = self.qualify_name(target_base)
        elements: Dict[str, Any] = {}

        # Primary Key (InfoObject natural business key — never SID)
        elements[key_col_name] = {
            "key": True,
            **self.map_bw_datatype_to_csn(datatype, length, decimals),
            "@EndUserText.label": key_label,
        }

        # Map raw S21 DDIC fields for compounding / P-table sizing accuracy
        raw_field_map: Dict[str, Dict[str, Any]] = {}
        for rf in list(meta.get("fields", [])) + list(meta.get("td_fields", [])):
            rname = str(rf.get("name", "")).upper().strip()
            if rname and rname not in raw_field_map:
                raw_field_map[rname] = rf

        # Compounding Keys -> enforced as composite primary keys with real S21 / parent type & length
        for comp_io in compounding:
            if self.is_sid_field(comp_io):
                continue
            rule = col_rules.get(comp_io.upper(), {})
            if rule and not rule.get("include", True):
                continue
            comp_col_name = rule.get("target_column") or comp_io
            parent_obj = self._lookup_object(comp_io) or self._lookup_object(f"0{comp_io.lstrip('0')}")
            p_meta = parent_obj.get("raw_metadata", {}) if parent_obj else {}
            rf = raw_field_map.get(comp_io.upper()) or raw_field_map.get(comp_io.lstrip("0").upper()) or {}
            p_type = rf.get("type") or p_meta.get("datatype", "CHAR")
            p_len = int(rf.get("length") or p_meta.get("length", 10) or 10)
            p_dec = int(rf.get("decimals") or p_meta.get("decimals", 0) or 0)
            p_label = rule.get("label") or rf.get("label") or (parent_obj.get("description") if parent_obj else None) or f"Compounded {comp_io}"
            elements[comp_col_name] = {
                "key": True,
                **self.map_bw_datatype_to_csn(p_type, p_len, p_dec),
                "@EndUserText.label": p_label,
            }

        # Attributes & Self-Contained Semantic Associations
        associations: Dict[str, Any] = {}
        for attr_io in attributes:
            if self.is_sid_field(attr_io):
                continue
            rule = col_rules.get(attr_io.upper(), {})
            if rule and not rule.get("include", True):
                continue
            attr_col_name = rule.get("target_column") or attr_io
            was_key = bool(elements.get(attr_col_name, {}).get("key", False))
            attr_obj = self._lookup_object(attr_io)
            a_meta = attr_obj.get("raw_metadata", {}) if attr_obj else {}
            a_type = a_meta.get("datatype", "CHAR")
            a_len = int(a_meta.get("length", 10) or 10)
            attr_elem: Dict[str, Any] = {
                **self.map_bw_datatype_to_csn(a_type, a_len),
                "@EndUserText.label": rule.get("label") or (attr_obj.get("description") if attr_obj else None) or f"Attribute {attr_io}",
            }
            if was_key:
                attr_elem["key"] = True
            elements[attr_col_name] = attr_elem

            # Only emit cds.Association when target entity actually exists (and bundle it into CSN)
            if attr_obj is not None:
                target_entity = self.qualify_name(attr_io)
                if attr_io not in visited:
                    ref_csn = self.convert_infoobject(attr_io, overrides={"_update_status": False}, _visited=visited)
                    for def_k, def_v in ref_csn.get("definitions", {}).items():
                        bundled_ref_defs.setdefault(def_k, def_v)
                associations[f"to_{attr_io}"] = {
                    "type": "cds.Association",
                    "target": target_entity,
                    "on": [
                        {"ref": [attr_col_name]},
                        "=",
                        {"ref": [f"to_{attr_io}", attr_io]},
                    ],
                }

        # Extra live fields from S21 ADT DDL / P-table (excluding SIDs & self-key alias; keep DATEFROM/DATETO if in P-table)
        self_alias = io_tech_name.lstrip("0").upper()
        for f in meta.get("fields", []):
            fname = f.get("name", "").upper()
            if not fname or fname == self_alias or self.is_sid_field(fname):
                continue
            if fname in ("LANGU", "OBJVERS", "CHANGED"):
                continue
            rule = col_rules.get(fname, {})
            if rule and not rule.get("include", True):
                continue
            tgt_col = rule.get("target_column") or fname
            if tgt_col in elements:
                continue
            elements[tgt_col] = {
                **self.map_bw_datatype_to_csn(f.get("type", "CHAR"), int(f.get("length", 30) or 30), int(f.get("decimals", 0) or 0)),
                "@EndUserText.label": rule.get("label") or f.get("label", tgt_col),
            }

        # Key Figure semantic metadata (unit/currency ref)
        if io_type == "KYF" and meta.get("unit_object"):
            u_obj = meta["unit_object"]
            elements[u_obj] = {
                "type": "cds.String",
                "length": 5,
                "@EndUserText.label": f"Unit/Currency ({u_obj})",
            }

        # Text Entity (/BIC/T* -> #TEXT) + Datasphere Text Association (_Text)
        is_live = meta.get("metadata_source") == "S21_ADT_LIVE"
        text_fields = ov.get("text_fields") if ov.get("text_fields") is not None else meta.get("text_fields")
        if text_fields is None and not is_live:
            text_fields = ["TXTSH", "TXTMD", "TXTLG"]
        elif text_fields is None:
            text_fields = []

        # Allow text column rename & label customization via text_columns
        text_col_overrides: Dict[str, Dict[str, Any]] = {}
        for tc in ov.get("text_columns") or []:
            src_tc = str(tc.get("source_field") or "").upper().strip()
            if src_tc:
                text_col_overrides[src_tc] = tc

        if has_texts and text_fields:
            text_entity_name = self.qualify_name(f"{target_base}_TEXT")
            text_col_specs = {
                "TXTSH": {"type": "cds.String", "length": 20, "@Semantics.text": True, "@EndUserText.label": "Short Description"},
                "TXTMD": {"type": "cds.String", "length": 60, "@Semantics.text": True, "@EndUserText.label": "Medium Description"},
                "TXTLG": {"type": "cds.String", "length": 100, "@Semantics.text": True, "@EndUserText.label": "Long Description"},
            }
            text_elements: Dict[str, Any] = {
                key_col_name: {
                    "key": True,
                    **self.map_bw_datatype_to_csn(datatype, length, decimals),
                    "@EndUserText.label": key_label,
                },
                "LANGUAGE_CODE": {
                    "key": True,
                    "type": "cds.String",
                    "length": 2,
                    "@Semantics.language": True,
                    "@EndUserText.label": "Language",
                },
            }
            emitted_text_cols: List[str] = []
            for tf in text_fields:
                tf_up = str(tf).upper().strip()
                if tf_up not in text_col_specs:
                    continue
                t_ov = text_col_overrides.get(tf_up, {})
                if t_ov and not t_ov.get("include", True):
                    continue
                tgt_tf = str(t_ov.get("target_column") or tf_up).strip() or tf_up
                spec = dict(text_col_specs[tf_up])
                if t_ov.get("label"):
                    spec["@EndUserText.label"] = t_ov["label"]
                text_elements[tgt_tf] = spec
                emitted_text_cols.append(tgt_tf)

            if emitted_text_cols:
                definitions[text_entity_name] = {
                    "kind": "entity",
                    "@EndUserText.label": f"Text for {desc}",
                    "@Analytics.dataCategory": "#TEXT",
                    "elements": text_elements,
                }
                elements[key_col_name]["@Common.Text"] = {"=": f"_Text.{emitted_text_cols[0]}"}
                associations["_Text"] = {
                    "type": "cds.Association",
                    "target": text_entity_name,
                    "on": [
                        {"ref": [key_col_name]},
                        "=",
                        {"ref": ["_Text", key_col_name]},
                    ],
                }

        elements.update(associations)

        # Data category: CHA/TIM/UNI -> #DIMENSION; KYF -> #MEASURE
        data_cat = "#DIMENSION" if io_type != "KYF" else "#MEASURE"
        dim_def: Dict[str, Any] = {
            "kind": "entity",
            "@EndUserText.label": desc,
            "@Analytics.dataCategory": data_cat,
            "elements": elements,
        }
        ordered_defs = {entity_name: dim_def, **definitions}
        definitions = ordered_defs

        # Time-dependent attribute entity (/BI0/Q* / /BIC/Q*)
        if has_td:
            td_name = self.qualify_name(f"{target_base}_ATTR_TD")
            td_elements: Dict[str, Any] = {
                key_col_name: {
                    "key": True,
                    **self.map_bw_datatype_to_csn(datatype, length, decimals),
                    "@EndUserText.label": key_label,
                },
                "DATE_FROM": {"key": True, "type": "cds.Date", "@Semantics.businessDate.from": True},
                "DATE_TO": {"key": True, "type": "cds.Date", "@Semantics.businessDate.to": True},
            }
            for f in meta.get("td_fields", []):
                fname = f.get("name", "").upper()
                if not fname or fname == self_alias or self.is_sid_field(fname):
                    continue
                if fname in ("LANGU", "OBJVERS", "DATETO", "DATEFROM", "CHANGED"):
                    continue
                rule = col_rules.get(fname, {})
                if rule and not rule.get("include", True):
                    continue
                tgt_col = rule.get("target_column") or fname
                td_elements[tgt_col] = {
                    **self.map_bw_datatype_to_csn(f.get("type", "CHAR"), int(f.get("length", 30) or 30), int(f.get("decimals", 0) or 0)),
                    "@EndUserText.label": rule.get("label") or f.get("label", tgt_col),
                }
            definitions[td_name] = {
                "kind": "entity",
                "@EndUserText.label": f"Time-Dependent Attributes for {desc}",
                "@Analytics.dataCategory": "#DIMENSION",
                "elements": td_elements,
            }

        # Hierarchy Entity (/BIC/H* or /BI0/H* -> #HIERARCHY) + Linked _Hierarchy Association
        if has_hier:
            hier_name = self.qualify_name(f"{target_base}_HIER")
            dim_def["elements"]["_Hierarchy"] = {
                "type": "cds.Association",
                "target": hier_name,
                "on": [
                    {"ref": [key_col_name]},
                    "=",
                    {"ref": ["_Hierarchy", key_col_name]},
                ],
            }
            definitions[hier_name] = {
                "kind": "entity",
                "@EndUserText.label": f"Parent-Child Hierarchy for {desc}",
                "@Analytics.dataCategory": "#HIERARCHY",
                "@Hierarchy.parentChild": {
                    "directory": ["HIER_NAME"],
                    "node": ["NODE_ID"],
                    "parent": ["PARENT_ID"],
                },
                "elements": {
                    "HIER_NAME": {"key": True, "type": "cds.String", "length": 30, "@EndUserText.label": "Hierarchy Technical Name"},
                    "NODE_ID": {"key": True, "type": "cds.String", "length": 32, "@EndUserText.label": "Hierarchy Node"},
                    "PARENT_ID": {"type": "cds.String", "length": 32, "@EndUserText.label": "Parent Node"},
                    key_col_name: {
                        **self.map_bw_datatype_to_csn(datatype, length, decimals),
                        "@EndUserText.label": key_label,
                    },
                    "VALID_FROM": {"type": "cds.Date", "@Semantics.businessDate.from": True, "@EndUserText.label": "Valid From Date"},
                    "VALID_TO": {"type": "cds.Date", "@Semantics.businessDate.to": True, "@EndUserText.label": "Valid To Date"},
                },
            }

        # Include any transitively referenced entities so single-file Datasphere import is self-contained
        for ref_k, ref_v in bundled_ref_defs.items():
            if ref_k not in definitions:
                definitions[ref_k] = ref_v

        if hasattr(self.repo, "update_status") and ov.get("_update_status", True) and not _visited:
            self.repo.update_status(io_tech_name, "GENERATED")

        return self.create_csn_document(definitions)

    def convert_all_path2_objects(self) -> Dict[str, Any]:
        """Convert all Path 2 (InfoObjects) in repository to CSN definitions."""
        objects = self.repo.get_all_objects()
        path2_objs = [o for o in objects if o.get("migration_path") == "Path 2"]

        combined_definitions: Dict[str, Any] = {}
        for o in path2_objs:
            csn_doc = self.convert_infoobject(o["tech_name"])
            combined_definitions.update(csn_doc["definitions"])

        return self.create_csn_document(combined_definitions)
