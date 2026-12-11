"""
T7: DSO / ADSO Table Generator (Path 4 — ADSO Flow)
Generates Datasphere Local Table and Audit Change Log / Inbound Staging CSN definitions
from ADSO Key/Data field structures, respecting *1 (Inbound), *2 (Active), *3 (Change Log),
exact BW dictionary types, unit/currency annotations, and upstream DataSource/Transformation lineage.
"""

from typing import Any, Dict, List, Optional
from generators.base_generator import BaseCSNGenerator


class ADSODataMigrator(BaseCSNGenerator):
    """Converts Path 4 ADSOs into Datasphere CSN Local Tables and Change Log Views."""

    def __init__(self, repo_manager: Any, space_name: str = "") -> None:
        super().__init__(space_name)
        self.repo = repo_manager

    def _lookup_object(self, adso_tech_name: str) -> Optional[Dict[str, Any]]:
        if hasattr(self.repo, "get_object"):
            return self.repo.get_object(adso_tech_name)
        return next((o for o in self.repo.get_all_objects() if o["tech_name"] == adso_tech_name), None)

    def _normalize_fields(self, meta: Dict[str, Any], adso_tech_name: str = "") -> List[Dict[str, Any]]:
        """
        Normalize legacy string lists, rich fields, or colliding datasource_schema metadata
        into uniform ADSO field metadata, supplementing missing columns/keys from connected
        Transformations and downstream/upstream ADSOs.
        """
        adso_name = (adso_tech_name or str(meta.get("tech_name") or "")).upper().strip()
        raw_keys = meta.get("keys") or []
        keys = {(k.get("name") if isinstance(k, dict) else str(k)).upper().strip() for k in raw_keys if k}
        ds_schema = meta.get("datasource_schema") or []
        ds_lookup: Dict[str, Dict[str, Any]] = {
            str(df.get("name", "")).upper().strip(): df
            for df in ds_schema
            if isinstance(df, dict) and df.get("name")
        }
        primary_fields = meta.get("fields") or ds_schema or []

        normalized: List[Dict[str, Any]] = []
        seen: set[str] = set()

        for k in raw_keys:
            k_name = (k.get("name") if isinstance(k, dict) else str(k)).upper().strip()
            if not k_name or self.is_sid_field(k_name) or k_name in seen:
                continue
            seen.add(k_name)
            rich = next((f for f in primary_fields if isinstance(f, dict) and str(f.get("name", "")).upper().strip() == k_name), None)
            if rich:
                normalized.append({**rich, "name": k_name, "is_key": True})
            else:
                normalized.append({
                    "name": k_name,
                    "type": k.get("type", "CHAR") if isinstance(k, dict) else "CHAR",
                    "length": int(k.get("length", 30)) if isinstance(k, dict) else 30,
                    "decimals": int(k.get("decimals", 0)) if isinstance(k, dict) else 0,
                    "is_key": True,
                    "label": f"Key Field {k_name}",
                })

        for f in primary_fields:
            if isinstance(f, dict):
                fname = str(f.get("name", "")).upper().strip()
                if not fname or self.is_sid_field(fname) or fname in seen:
                    continue
                seen.add(fname)
                merged_f = self.merge_field_spec(ds_lookup.get(fname, {}), f, prefer_candidate=True)
                normalized.append({
                    "name": fname,
                    "type": merged_f.get("type", "CHAR"),
                    "length": int(merged_f.get("length", 30) or 30),
                    "decimals": int(merged_f.get("decimals", 0) or 0),
                    "is_key": bool(merged_f.get("is_key", fname in keys)),
                    "label": merged_f.get("label", fname),
                    "unit_ref": merged_f.get("unit_ref"),
                    "curr_ref": merged_f.get("curr_ref"),
                })
            else:
                fname = str(f).upper().strip()
                if not fname or self.is_sid_field(fname) or fname in seen:
                    continue
                seen.add(fname)
                is_amount = any(tok in fname for tok in ("AMOUNT", "NET", "VAL", "QTY", "QUANT", "MENGE", "BRTWR"))
                normalized.append({
                    "name": fname,
                    "type": "CURR" if is_amount else "CHAR",
                    "length": 17 if is_amount else 30,
                    "decimals": 2 if is_amount else 0,
                    "is_key": fname in keys,
                    "label": f"Data Field {fname}",
                })

        # Union any columns mapped in connected Transformations that are absent from ADSO fields
        if adso_name and hasattr(self.repo, "get_all_objects"):
            for o in self.repo.get_all_objects():
                if o.get("object_type") != "TRANSFORMATION":
                    continue
                trm = o.get("raw_metadata", {})
                src_p = str(trm.get("source_provider") or trm.get("source_obj") or "").upper()
                tgt_p = str(trm.get("target_provider") or trm.get("target_obj") or "").upper()
                if src_p != adso_name and tgt_p != adso_name:
                    continue
                for m in trm.get("mappings") or trm.get("field_mappings") or []:
                    cols = (m.get("source_fields") or []) if src_p == adso_name else (m.get("target_fields") or [])
                    if not cols and m.get("source") and src_p == adso_name:
                        cols = [m.get("source")]
                    if not cols and m.get("target") and tgt_p == adso_name:
                        cols = [m.get("target")]
                    for col in cols:
                        cn = str(col).upper().strip()
                        if cn and cn != "0RECORDMODE" and not self.is_sid_field(cn) and cn not in seen:
                            seen.add(cn)
                            ds_f = ds_lookup.get(cn, {})
                            normalized.append({
                                "name": cn,
                                "type": ds_f.get("type", "CHAR"),
                                "length": int(ds_f.get("length", 30) or 30),
                                "decimals": int(ds_f.get("decimals", 0) or 0),
                                "is_key": bool(ds_f.get("is_key", cn in keys)),
                                "label": ds_f.get("label") or cn,
                                "unit_ref": ds_f.get("unit_ref"),
                                "curr_ref": ds_f.get("curr_ref"),
                            })

        # If metadata omitted key flags (e.g. colliding datasource_schema), infer keys from neighbors or first scalar
        if normalized and not any(bool(f.get("is_key")) for f in normalized):
            inferred_keys = self.collect_connected_key_names(self.repo, adso_name) if adso_name else set()
            if inferred_keys:
                for f in normalized:
                    if str(f.get("name", "")).upper() in inferred_keys:
                        f["is_key"] = True
            self.ensure_primary_key_fields(normalized)

        return normalized

    def get_adso_anatomy(self, adso_tech_name: str) -> Dict[str, Any]:
        """Return full BW ADSO structure (*1/*2/*3 tables, fields, and upstream ingestion flow)."""
        adso_obj = self._lookup_object(adso_tech_name)
        if not adso_obj:
            raise ValueError(f"ADSO {adso_tech_name} not found")

        meta = adso_obj.get("raw_metadata", {})
        adso_type = meta.get("adso_type", "STANDARD")
        tables = meta.get("physical_tables") or {
            "inbound": f"/BIC/A{adso_tech_name}1",
            "active": f"/BIC/A{adso_tech_name}2" if adso_type != "STAGING" else None,
            "changelog": f"/BIC/A{adso_tech_name}3" if adso_type == "STANDARD" else None,
        }
        upstream_trans = (
            self.repo.get_transformations_for_target(adso_tech_name)
            if hasattr(self.repo, "get_transformations_for_target")
            else []
        )

        return {
            "tech_name": adso_tech_name,
            "description": adso_obj.get("description", adso_tech_name),
            "adso_type": adso_type,
            "physical_tables": tables,
            "fields": self._normalize_fields(meta, adso_tech_name=adso_tech_name),
            "upstream_transformations": upstream_trans,
        }

    def convert_adso(
        self,
        adso_tech_name: str,
        overrides: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Convert ADSO definition into Datasphere CSN Local Table(s) + optional Inbound/Change Log."""
        adso_obj = self._lookup_object(adso_tech_name)
        if not adso_obj:
            raise ValueError(f"ADSO {adso_tech_name} not found")

        meta = adso_obj.get("raw_metadata", {})
        ov = overrides or {}
        desc = ov.get("description") or adso_obj.get("description", adso_tech_name)
        adso_type = ov.get("adso_type") or meta.get("adso_type", "STANDARD")
        target_base = (ov.get("target_name") or adso_tech_name).strip()

        include_inbound = bool(ov.get("include_inbound", False))
        include_changelog = bool(ov.get("include_changelog")) if "include_changelog" in ov else (adso_type == "STANDARD")

        norm_fields = self._normalize_fields(meta, adso_tech_name=adso_tech_name)
        norm_map = {str(nf.get("name", "")).upper().strip(): nf for nf in norm_fields if isinstance(nf, dict) and nf.get("name")}
        if ov.get("fields"):
            fields = []
            for f in ov["fields"]:
                if isinstance(f, dict):
                    src_k = str(f.get("source_name") or f.get("name") or "").upper().strip()
                    nf = norm_map.get(src_k, {})
                    merged_ov = self.merge_field_spec(nf, f, prefer_candidate=True)
                    if nf.get("type") == "DATS" and f.get("type") == "CHAR" and int(f.get("length") or 0) == 30:
                        merged_ov["type"] = "DATS"
                        merged_ov["length"] = 8
                    fields.append(merged_ov)
                else:
                    fields.append(f)
        else:
            fields = norm_fields

        elements: Dict[str, Any] = {}
        for f in fields:
            if not f.get("include", True):
                continue
            fname = str(f.get("name", "")).strip()
            src_name = str(f.get("source_name") or fname).strip()
            if not fname or self.is_sid_field(fname) or self.is_sid_field(src_name) or fname in elements:
                continue
            csn_type_info = self.map_bw_datatype_to_csn(
                f.get("type", "CHAR"),
                int(f.get("length", 30) or 30),
                int(f.get("decimals", 0) or 0),
            )
            elem: Dict[str, Any] = {
                **csn_type_info,
                "@EndUserText.label": f.get("label", fname),
            }
            if f.get("is_key"):
                elem["key"] = True
            if f.get("unit_ref"):
                elem["@Semantics.quantity.unitOfMeasure"] = f["unit_ref"]
            if f.get("curr_ref"):
                elem["@Semantics.amount.currencyCode"] = f["curr_ref"]
            elements[fname] = elem

        entity_name = self.qualify_name(target_base)
        data_cat = "#STAGING" if adso_type == "STAGING" else "#FACT"

        definitions: Dict[str, Any] = {
            entity_name: {
                "kind": "entity",
                "@EndUserText.label": desc,
                "@Analytics.dataCategory": data_cat,
                "elements": elements,
            }
        }

        if include_inbound:
            inb_elements: Dict[str, Any] = {
                "REQTSN": {"key": True, "type": "cds.String", "length": 30, "@EndUserText.label": "Request TSN"},
                "DATAPAKID": {"key": True, "type": "cds.String", "length": 6, "@EndUserText.label": "Data Package ID"},
                "RECORD": {"key": True, "type": "cds.Integer", "@EndUserText.label": "Data Record Number"},
                "RECORDMODE": {"type": "cds.String", "length": 1, "@EndUserText.label": "BW Delta Record Mode"},
            }
            for fname, elem in elements.items():
                if fname not in inb_elements:
                    copy_e = dict(elem)
                    copy_e.pop("key", None)
                    inb_elements[fname] = copy_e
            definitions[self.qualify_name(f"{target_base}_INBOUND")] = {
                "kind": "entity",
                "@EndUserText.label": f"Inbound Queue (*1) for {desc}",
                "@Analytics.dataCategory": "#STAGING",
                "elements": inb_elements,
            }

        if include_changelog:
            cl_elements = dict(elements)
            cl_elements["RECORDMODE"] = {
                "type": "cds.String",
                "length": 1,
                "@EndUserText.label": "BW Delta Record Mode",
            }
            definitions[self.qualify_name(f"{target_base}_CHANGELOG")] = {
                "kind": "entity",
                "@EndUserText.label": f"Change Log Audit (*3) for {desc}",
                "elements": cl_elements,
            }

        if hasattr(self.repo, "update_status") and ov.get("_update_status", True):
            self.repo.update_status(adso_tech_name, "GENERATED")

        return self.create_csn_document(definitions)
