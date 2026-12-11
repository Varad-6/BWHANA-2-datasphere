"""
SAP S21 Read-Only ADT BW Metadata Client
Extracts structural BW metadata (DDIC DDL for ADSOs *1/*2/*3, InfoObjects P/Q/T/S,
DataSources, and CDS/DDLS views) via strictly HTTP GET / HEAD endpoints.
Never fetches transactional or master data rows.
"""

import re
import urllib.parse
import xml.etree.ElementTree as ET
from typing import Any, Dict, List, Optional, Tuple

from api.sap.odata_client import SAPODataClient


class ADTBWClient:
    """Read-only ABAP Development Tools (ADT) metadata extractor for SAP S21."""

    SEARCH_PATH = "/sap/bc/adt/repository/informationsystem/search"

    # Map ABAP DDL primitive types to BW dictionary types
    ABAP_TO_BW_TYPE = {
        "CHAR": "CHAR",
        "NUMC": "NUMC",
        "CLNT": "CHAR",
        "LANG": "CHAR",
        "CUKY": "CUKY",
        "UNIT": "UNIT",
        "CURR": "CURR",
        "QUAN": "QUAN",
        "DEC": "DEC",
        "FLTP": "FLTP",
        "DATS": "DATS",
        "TIMS": "TIMS",
        "INT1": "INT2",
        "INT2": "INT2",
        "INT4": "INT4",
        "INT8": "INT8",
        "STRG": "STRING",
        "SSTRING": "CHAR",
        "RAW": "RAW",
        "LCHR": "LCHR",
    }

    # Known domain/data-element fallbacks when DDL uses custom data element names
    ELEMENT_TYPE_HINTS = {
        "RODMUPDMOD": ("CHAR", 1, 0),
        "LANGU": ("CHAR", 2, 0),
        "RSTXTSH": ("CHAR", 20, 0),
        "RSTXTMD": ("CHAR", 40, 0),
        "RSTXTLG": ("CHAR", 60, 0),
        "RSPM_REQUEST_TSN": ("CHAR", 30, 0),
        "RSDATAPID": ("NUMC", 6, 0),
        "RSARECORD": ("INT4", 10, 0),
        "DATS": ("DATS", 8, 0),
        "TIMS": ("TIMS", 6, 0),
    }

    def __init__(self, client: SAPODataClient) -> None:
        self.client = client
        self._ddl_cache: Dict[str, Optional[str]] = {}
        self._dtel_cache: Dict[str, Optional[Dict[str, Any]]] = {}

    def search_objects(self, query: str, object_type: Optional[str] = None, max_results: int = 50) -> List[Dict[str, str]]:
        """Run read-only ADT quickSearch for repository objects matching query."""
        params: Dict[str, Any] = {
            "operation": "quickSearch",
            "query": query,
            "maxResults": max_results,
        }
        if object_type:
            params["objectType"] = object_type

        resp = self.client.get(
            self.SEARCH_PATH,
            params=params,
            headers={"Accept": "application/xml"},
            timeout=12,
        )
        if resp.status_code != 200 or not resp.text.strip():
            return []

        return self.parse_search_xml(resp.text)

    @staticmethod
    def parse_search_xml(xml_text: str) -> List[Dict[str, str]]:
        """Parse ADT objectReferences XML into a list of object descriptors."""
        root = ET.fromstring(xml_text)
        ns_core = "http://www.sap.com/adt/core"
        results: List[Dict[str, str]] = []
        for elem in root.iter(f"{{{ns_core}}}objectReference"):
            results.append({
                "name": elem.attrib.get(f"{{{ns_core}}}name", ""),
                "type": elem.attrib.get(f"{{{ns_core}}}type", ""),
                "uri": elem.attrib.get(f"{{{ns_core}}}uri", ""),
                "package": elem.attrib.get(f"{{{ns_core}}}packageName", ""),
                "description": elem.attrib.get(f"{{{ns_core}}}description", ""),
            })
        return results

    def fetch_ddic_table_ddl(self, table_name: str) -> Optional[str]:
        """Fetch read-only ABAP DDIC table DDL source (/source/main) for metadata structure."""
        key = table_name.strip().lower()
        if key in self._ddl_cache:
            return self._ddl_cache[key]
        encoded = urllib.parse.quote(key, safe="")
        path = f"/sap/bc/adt/ddic/tables/{encoded}/source/main"
        resp = self.client.get(path, headers={"Accept": "text/plain, */*"}, timeout=10)
        ddl = resp.text if (resp.status_code == 200 and "define table" in resp.text.lower()) else None
        self._ddl_cache[key] = ddl
        return ddl

    @staticmethod
    def parse_data_element_xml(xml_text: str) -> Optional[Dict[str, Any]]:
        """Parse SAP ADT data element XML (<dtel:dataElement>) into BW type, length, decimals, label."""
        if not xml_text or "dataElement" not in xml_text:
            return None
        try:
            root = ET.fromstring(xml_text)
        except ET.ParseError:
            return None
        ns_dtel = "http://www.sap.com/adt/dictionary/dataelements"
        dtel_node = root.find(f".//{{{ns_dtel}}}dataElement")
        if dtel_node is None:
            return None
        raw_type = (dtel_node.findtext(f"{{{ns_dtel}}}dataType") or "CHAR").upper().strip()
        raw_len = dtel_node.findtext(f"{{{ns_dtel}}}dataTypeLength") or "30"
        raw_dec = dtel_node.findtext(f"{{{ns_dtel}}}dataTypeDecimals") or "0"
        label = (
            dtel_node.findtext(f"{{{ns_dtel}}}longFieldLabel")
            or dtel_node.findtext(f"{{{ns_dtel}}}mediumFieldLabel")
            or dtel_node.findtext(f"{{{ns_dtel}}}shortFieldLabel")
            or ""
        ).strip()
        bw_type = ADTBWClient.ABAP_TO_BW_TYPE.get(raw_type, raw_type)
        return {
            "type": bw_type,
            "length": int(raw_len) if raw_len.isdigit() else 30,
            "decimals": int(raw_dec) if raw_dec.isdigit() else 0,
            "label": label,
        }

    def fetch_data_element_type(self, dtel_name: str) -> Optional[Dict[str, Any]]:
        """Fetch read-only ABAP DDIC data element metadata (/sap/bc/adt/ddic/dataelements/{name})."""
        key = dtel_name.strip().lower()
        if key in self._dtel_cache:
            return self._dtel_cache[key]
        encoded = urllib.parse.quote(key, safe="")
        path = f"/sap/bc/adt/ddic/dataelements/{encoded}"
        resp = self.client.get(path, headers={"Accept": "application/xml, */*"}, timeout=8)
        parsed = self.parse_data_element_xml(resp.text) if resp.status_code == 200 else None
        self._dtel_cache[key] = parsed
        return parsed

    def _resolve_field_types(self, fields: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Resolve any /BI0/OI* or /BIC/OI* data elements on parsed DDIC fields."""
        resolved_fields: List[Dict[str, Any]] = []
        for f in fields:
            item = dict(f)
            dtel = str(item.get("abap_type", "")).upper().strip()
            if dtel.startswith(("/BI0/OI", "/BIC/OI")):
                meta = self.fetch_data_element_type(dtel)
                if meta:
                    item["type"] = meta["type"]
                    item["length"] = meta["length"]
                    item["decimals"] = meta["decimals"]
                    if (not item.get("label") or item["label"] == item.get("name")) and meta.get("label"):
                        item["label"] = meta["label"]
            resolved_fields.append(item)
        return resolved_fields

    @classmethod
    def parse_abap_table_ddl(cls, ddl_text: str) -> Dict[str, Any]:
        """Parse SAP ABAP DDIC table DDL source into structured key/field metadata."""
        table_label_match = re.search(r"@EndUserText\.label\s*:\s*'([^']*)'\s*(?:@|\n\s*define\s+table)", ddl_text, re.IGNORECASE)
        table_name_match = re.search(r"define\s+table\s+([^\s{]+)\s*\{", ddl_text, re.IGNORECASE)

        table_name = table_name_match.group(1).upper() if table_name_match else ""
        table_label = table_label_match.group(1) if table_label_match else table_name

        body_match = re.search(r"\{(.*)\}", ddl_text, re.DOTALL)
        body = body_match.group(1) if body_match else ""

        fields: List[Dict[str, Any]] = []
        pending_label: Optional[str] = None
        pending_unit_ref: Optional[str] = None
        pending_curr_ref: Optional[str] = None

        for raw_line in body.splitlines():
            line = raw_line.strip()
            if not line:
                continue

            lbl_m = re.match(r"@EndUserText\.label\s*:\s*'([^']*)'", line, re.IGNORECASE)
            if lbl_m:
                pending_label = lbl_m.group(1)
                continue

            unit_m = re.match(r"@Semantics\.quantity\.unitOfMeasure\s*:\s*'([^']*)'", line, re.IGNORECASE)
            if unit_m:
                pending_unit_ref = unit_m.group(1).split(".")[-1].upper()
                continue

            curr_m = re.match(r"@Semantics\.amount\.currencyCode\s*:\s*'([^']*)'", line, re.IGNORECASE)
            if curr_m:
                pending_curr_ref = curr_m.group(1).split(".")[-1].upper()
                continue

            if line.startswith("@") or line.lower().startswith("include "):
                continue

            # Parse field declaration: [key] field_name : type_spec [not null];
            fld_m = re.match(r"^(key\s+)?([a-zA-Z0-9_/]+)\s*:\s*([^;]+);", line, re.IGNORECASE)
            if fld_m:
                is_key = bool(fld_m.group(1))
                fname = fld_m.group(2).upper()
                type_spec = re.sub(r"\s+not\s+null$", "", fld_m.group(3).strip(), flags=re.IGNORECASE).strip()

                bw_type, length, decimals = cls._parse_abap_type_spec(type_spec)
                fields.append({
                    "name": fname,
                    "is_key": is_key,
                    "abap_type": type_spec,
                    "type": bw_type,
                    "length": length,
                    "decimals": decimals,
                    "label": pending_label or fname,
                    "unit_ref": pending_unit_ref,
                    "curr_ref": pending_curr_ref,
                })
                pending_label = None
                pending_unit_ref = None
                pending_curr_ref = None

        return {
            "table_name": table_name,
            "description": table_label,
            "fields": fields,
        }

    @classmethod
    def _parse_abap_type_spec(cls, type_spec: str) -> Tuple[str, int, int]:
        """Convert ABAP type literal (e.g. abap.quan(7,2), abap.char(18), rodmupdmod) to BW type tuple."""
        lower = type_spec.lower().strip()
        m = re.match(r"abap\.([a-z0-9]+)(?:\((\d+)(?:,(\d+))?\))?", lower)
        if m:
            raw_t = m.group(1).upper()
            bw_t = cls.ABAP_TO_BW_TYPE.get(raw_t, "CHAR")
            length = int(m.group(2)) if m.group(2) else (8 if bw_t == "DATS" else 6 if bw_t == "TIMS" else 10)
            decimals = int(m.group(3)) if m.group(3) else 0
            return bw_t, length, decimals

        upper = type_spec.upper().strip()
        if upper in cls.ELEMENT_TYPE_HINTS:
            return cls.ELEMENT_TYPE_HINTS[upper]
        if upper.startswith("/BI0/OI") or upper.startswith("/BIC/OI"):
            return ("CHAR", 30, 0)
        return ("CHAR", 30, 0)

    def discover_live_adsos(self, max_adsos: int = 25) -> List[Dict[str, Any]]:
        """Discover active BW ADSOs via /BIC/A*2 Active Data tables and inspect *1/*2/*3 DDL."""
        refs = self.search_objects("/BIC/A*2", object_type="TABL", max_results=max_adsos)
        adsos: List[Dict[str, Any]] = []
        seen: set[str] = set()

        for ref in refs:
            tbl = ref["name"].upper()
            m = re.match(r"^/BIC/A([A-Z0-9_]+)2$", tbl)
            if not m:
                continue
            adso_name = m.group(1)
            if adso_name in seen:
                continue
            seen.add(adso_name)

            ddl_active = self.fetch_ddic_table_ddl(f"/BIC/A{adso_name}2")
            ddl_inbound = self.fetch_ddic_table_ddl(f"/BIC/A{adso_name}1")
            ddl_changelog = self.fetch_ddic_table_ddl(f"/BIC/A{adso_name}3")

            parsed_src = ddl_active or ddl_inbound
            parsed_active = self.parse_abap_table_ddl(parsed_src) if parsed_src else {"fields": [], "description": ref.get("description", adso_name)}
            raw_fields = self._resolve_field_types(parsed_active.get("fields", []))

            has_recordmode = any(f["name"] == "RECORDMODE" for f in raw_fields)
            all_fields = [f for f in raw_fields if f["name"] != "RECORDMODE"]
            keys = [f["name"] for f in all_fields if f.get("is_key")]

            adso_type = "STANDARD" if (ddl_changelog or has_recordmode) else ("STAGING" if ddl_inbound and not ddl_active else "CUBE_DATAMART")

            adsos.append({
                "tech_name": adso_name,
                "object_type": "ADSO",
                "adso_type": adso_type,
                "description": parsed_active.get("description") or ref.get("description") or f"ADSO {adso_name}",
                "keys": keys,
                "fields": all_fields,
                "physical_tables": {
                    "inbound": f"/BIC/A{adso_name}1" if ddl_inbound else None,
                    "active": f"/BIC/A{adso_name}2" if ddl_active else None,
                    "changelog": f"/BIC/A{adso_name}3" if ddl_changelog else None,
                },
                "has_changelog": bool(ddl_changelog or has_recordmode),
                "metadata_source": "S21_ADT_LIVE",
            })

        return adsos

    def discover_live_datasources(self, max_items: int = 20) -> List[Dict[str, Any]]:
        """Discover live BW DataSources / DDIC Views via ADT search (strict read-only GET)."""
        refs = self.search_objects("ZBW_*", max_results=max_items)
        datasources: List[Dict[str, Any]] = []
        seen: set[str] = set()

        for ref in refs:
            dname = ref["name"].upper()
            if dname in seen or dname.startswith("/BIC/"):
                continue
            seen.add(dname)

            ddl = self.fetch_ddic_table_ddl(dname)
            fields: List[Dict[str, Any]] = []
            if ddl:
                parsed = self.parse_abap_table_ddl(ddl)
                fields = self._resolve_field_types(parsed.get("fields", []))

            datasources.append({
                "tech_name": dname,
                "object_type": "DATASOURCE",
                "description": ref.get("description") or f"DataSource {dname}",
                "adapter": "ADT_VIEW" if ref.get("type", "").startswith("VIEW") else "DDIC",
                "fields": fields,
                "metadata_source": "S21_ADT_LIVE",
            })

        return datasources

    def discover_live_infoobjects(self, max_items: int = 80) -> List[Dict[str, Any]]:
        """Discover BW InfoObjects across /BIC/ and /BI0/ P, T, Q (Time-Dep), and H (Hier) DDIC tables."""
        iobj_map: Dict[str, Dict[str, Any]] = {}

        patterns = [
            ("/BIC/P*", "Z", "P"),
            ("/BIC/T*", "Z", "T"),
            ("/BIC/Q*", "Z", "Q"),
            ("/BIC/H*", "Z", "H"),
            ("/BI0/P*", "0", "P"),
            ("/BI0/T*", "0", "T"),
            ("/BI0/Q*", "0", "Q"),
            ("/BI0/H*", "0", "H"),
        ]

        for query_pat, prefix, _ in patterns:
            refs = self.search_objects(query_pat, object_type="TABL", max_results=max_items)
            for ref in refs:
                tname = ref["name"].upper()
                m = re.match(r"^/BI[0C]/([PTQSH])([A-Z0-9_]+)$", tname)
                if not m:
                    continue
                kind_char, raw_io = m.group(1), m.group(2)
                io_name = f"{prefix}{raw_io}" if prefix == "0" else raw_io
                if len(io_name) > 16:
                    continue

                clean_desc = (
                    ref.get("description", io_name)
                    .replace("Master Data (Time-Ind.): Characteristic ", "")
                    .replace("Master Data (Time-Dep.): Characteristic ", "")
                    .replace("Texts: Char. ", "")
                    .replace("Hierarchy: InfoObject ", "")
                    .strip()
                ) or io_name

                entry = iobj_map.setdefault(io_name, {
                    "tech_name": io_name,
                    "object_type": "INFOOBJECT",
                    "io_type": "CHA",
                    "description": clean_desc,
                    "datatype": "CHAR",
                    "length": 10,
                    "decimals": 0,
                    "has_attributes": False,
                    "has_texts": False,
                    "has_time_dependent": False,
                    "has_hierarchies": False,
                    "attributes": [],
                    "compounding": [],
                    "text_fields": [],
                    "fields": [],
                    "td_fields": [],
                    "hier_fields": [],
                    "physical_tables": {},
                    "metadata_source": "S21_ADT_LIVE",
                })

                if kind_char == "T":
                    entry["has_texts"] = True
                    entry["physical_tables"]["text"] = tname
                elif kind_char == "P":
                    entry["has_attributes"] = True
                    entry["physical_tables"]["attr"] = tname
                elif kind_char == "Q":
                    entry["has_time_dependent"] = True
                    entry["physical_tables"]["attr_td"] = tname
                elif kind_char == "H":
                    entry["has_hierarchies"] = True
                    entry["physical_tables"]["hier"] = tname

        selected = list(iobj_map.values())[:max_items]
        p_tech_skip = {"LANGU", "OBJVERS", "CHANGED"}
        q_tech_skip = {"LANGU", "OBJVERS", "DATETO", "DATEFROM", "CHANGED"}
        for entry in selected:
            attr_tbl = entry["physical_tables"].get("attr")
            td_tbl = entry["physical_tables"].get("attr_td")
            text_tbl = entry["physical_tables"].get("text")
            hier_tbl = entry["physical_tables"].get("hier")
            key_resolved = False

            if attr_tbl:
                ddl = self.fetch_ddic_table_ddl(attr_tbl)
                if ddl:
                    parsed_fields = self._resolve_field_types(self.parse_abap_table_ddl(ddl).get("fields", []))
                    key_resolved = self._apply_iobj_key_metadata(entry, parsed_fields)
                    raw_io = attr_tbl.rsplit("/", 1)[-1][1:].upper()
                    entry["fields"] = [
                        f for f in parsed_fields
                        if f["name"] not in p_tech_skip and f["name"] != raw_io
                    ]

            if td_tbl:
                ddl = self.fetch_ddic_table_ddl(td_tbl)
                if ddl:
                    parsed_fields = self._resolve_field_types(self.parse_abap_table_ddl(ddl).get("fields", []))
                    if not key_resolved:
                        key_resolved = self._apply_iobj_key_metadata(entry, parsed_fields)
                    raw_io = td_tbl.rsplit("/", 1)[-1][1:].upper()
                    entry["td_fields"] = [
                        f for f in parsed_fields
                        if f["name"] not in q_tech_skip and f["name"] != raw_io
                    ]

            if hier_tbl:
                ddl = self.fetch_ddic_table_ddl(hier_tbl)
                if ddl:
                    parsed_fields = self._resolve_field_types(self.parse_abap_table_ddl(ddl).get("fields", []))
                    entry["hier_fields"] = [f for f in parsed_fields if f["name"] != "OBJVERS"]

            if text_tbl:
                ddl = self.fetch_ddic_table_ddl(text_tbl)
                if ddl:
                    parsed_fields = self._resolve_field_types(self.parse_abap_table_ddl(ddl).get("fields", []))
                    t_cols = [f["name"] for f in parsed_fields if f["name"] in ("TXTSH", "TXTMD", "TXTLG")]
                    entry["text_fields"] = t_cols
                    entry["has_texts"] = len(t_cols) > 0
                    if not key_resolved:
                        self._apply_iobj_key_metadata(entry, parsed_fields)

        return selected

    def _apply_iobj_key_metadata(self, entry: Dict[str, Any], parsed_fields: List[Dict[str, Any]]) -> bool:
        """Resolve datatype, length, decimals, and compounding keys from P/Q/T table DDL."""
        key_fields = [
            f for f in parsed_fields
            if f.get("is_key") and f["name"] not in ("LANGU", "OBJVERS", "DATETO", "DATEFROM", "CHANGED")
        ]
        if not key_fields:
            return False
        primary = key_fields[-1]
        entry["datatype"] = primary.get("type", "CHAR")
        entry["length"] = int(primary.get("length", 10) or 10)
        entry["decimals"] = int(primary.get("decimals", 0) or 0)
        if len(key_fields) > 1:
            entry["compounding"] = [k["name"] for k in key_fields[:-1]]
        return True

    def discover_live_bwmt_objects(self, max_items: int = 30) -> Dict[str, Any]:
        """Discover CompositeProviders & BEx Queries via /sap/bw/modeling HTTP GET (no mocks on 403/404)."""
        from extractors.bwmt_xml_parser import parse_bex_query_xml, parse_hcpr_xml

        hcprs: List[Dict[str, Any]] = []
        queries: List[Dict[str, Any]] = []
        probe = self.client.get(
            "/sap/bw/modeling/repo/is/search",
            params={"query": "*", "maxResults": max_items},
            headers={"Accept": "application/xml, */*"},
            timeout=10,
        )
        if probe.status_code != 200 or not probe.text.strip():
            return {"bwmt_http_status": probe.status_code, "composite_providers": hcprs, "bex_queries": queries}

        refs = self.parse_search_xml(probe.text)
        for ref in refs:
            name = ref.get("name", "").upper().strip()
            otype = ref.get("type", "").upper()
            if not name:
                continue
            if "HCPR" in otype or "/hcpr/" in ref.get("uri", "").lower():
                r = self.client.get(f"/sap/bw/modeling/hcpr/{urllib.parse.quote(name.lower())}", headers={"Accept": "application/xml"}, timeout=10)
                if r.status_code == 200 and r.text.strip():
                    try:
                        parsed = parse_hcpr_xml(r.text, fallback_name=name)
                        parsed["metadata_source"] = "S21_BWMT_LIVE"
                        hcprs.append(parsed)
                    except ValueError:
                        pass
            elif "ELEM" in otype or "/ele/" in ref.get("uri", "").lower():
                r = self.client.get(f"/sap/bw/modeling/ele/{urllib.parse.quote(name.lower())}", headers={"Accept": "application/xml"}, timeout=10)
                if r.status_code == 200 and r.text.strip():
                    try:
                        parsed = parse_bex_query_xml(r.text, fallback_name=name)
                        parsed["metadata_source"] = "S21_BWMT_LIVE"
                        queries.append(parsed)
                    except ValueError:
                        pass

        return {"bwmt_http_status": 200, "composite_providers": hcprs, "bex_queries": queries}
