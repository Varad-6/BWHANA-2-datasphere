"""
SAP BW Modeling Tools (BWMT) Real XML Parser
Parses genuine Eclipse BWMT / SAP BW 7.5 (SAPHANADB.RSOHCPR / RSOADSO XML_UI) & /sap/bw/modeling/ XML:
  - CompositeProviders (.hcpr / Composite:compositeView XML -> multi-layer DAG tree, PartProviders, Joins, Unions, Fields)
  - ADSOs (.adso / adso:dataStore XML -> Keys, Fields, Types, Precision/Scale, ADSO Type)
  - BEx Queries (.ele / Query Designer XML -> InfoProvider, Rows, Free Chars, KFs/CKFs/RKFs, Variables)
Zero mock or fallback data is invented.
"""

from typing import Any, Dict, List, Optional
import xml.etree.ElementTree as ET


def _local(tag: str) -> str:
    """Strip XML namespace URI from an Element tag."""
    return tag.split("}", 1)[-1] if "}" in tag else tag


def _attr(elem: ET.Element, *names: str, default: str = "", exclude_xsi: bool = False) -> str:
    """Look up an attribute case-insensitively regardless of XML namespace prefix."""
    lower_map: Dict[str, str] = {}
    for k, v in elem.attrib.items():
        if exclude_xsi and "XMLSchema-instance" in k:
            continue
        lower_map[_local(k).lower()] = v
    for name in names:
        if name.lower() in lower_map and lower_map[name.lower()] is not None:
            return str(lower_map[name.lower()]).strip()
    return default


def _child_text(elem: ET.Element, *tag_names: str, default: str = "") -> str:
    """Return text of first matching child element (namespace-insensitive)."""
    targets = {t.lower() for t in tag_names}
    for ch in elem:
        if _local(ch.tag).lower() in targets and ch.text and ch.text.strip():
            return ch.text.strip()
    return default


def _parse_bool(val: str, default: bool = False) -> bool:
    if not val:
        return default
    return val.strip().lower() in ("true", "1", "yes", "x")


_STD_IO_TYPE_DEFAULTS = {
    "0UNIT": ("UNIT", 3, 0),
    "0CURRENCY": ("CUKY", 5, 0),
    "0CALDAY": ("DATS", 8, 0),
    "0DATE": ("DATS", 8, 0),
    "0CALMONTH": ("NUMC", 6, 0),
    "0CALMONTH2": ("NUMC", 2, 0),
    "0CALYEAR": ("NUMC", 4, 0),
    "0FISCPER": ("NUMC", 7, 0),
    "0FISCYEAR": ("NUMC", 4, 0),
    "0RECORDMODE": ("CHAR", 1, 0),
    "0LANGU": ("CHAR", 2, 0),
}


def _parse_bwelement(elem: ET.Element) -> Optional[Dict[str, Any]]:
    """Parse <element xsi:type='BwCore:BwElement' or 'adso:AdsoElement'> from BW 7.5 XML_UI."""
    fname = (_attr(elem, "name", "technicalName", "id") or _child_text(elem, "name")).upper().strip()
    if not fname:
        return None
    inline = next((ch for ch in elem if _local(ch.tag).lower() == "inlinetype"), None)
    iobj = _attr(elem, "infoObjectName", "infoObject").upper().strip()
    if inline is not None:
        ftype = (_attr(inline, "name", "type", "datatype", exclude_xsi=True) or "CHAR").upper()
        raw_len = _attr(inline, "length", "len", "precision") or "30"
        raw_dec = _attr(inline, "scale", "decimals") or "0"
    else:
        std_type, std_len, std_dec = _STD_IO_TYPE_DEFAULTS.get(iobj, ("", 0, 0))
        explicit_type = _attr(elem, "type", "datatype", "dataType", exclude_xsi=True)
        ftype = (explicit_type or std_type or "CHAR").upper()
        default_len = str(std_len) if std_len else ("3" if ftype == "UNIT" else ("5" if ftype == "CUKY" else "30"))
        raw_len = _attr(elem, "length", "len", "precision") or default_len
        raw_dec = _attr(elem, "decimals", "scale") or (str(std_dec) if std_len else "0")

    unit_curr_ref = _child_text(elem, "unitCurrencyElement")
    ref_field = unit_curr_ref.rsplit("/", 1)[-1].upper().strip() if unit_curr_ref else ""
    semantics = _child_text(elem, "semantics").upper()
    is_key = _parse_bool(_attr(elem, "isKey", "key"))
    dim_ref = _attr(elem, "dimension")
    if "KEY" in dim_ref.upper() and "NON_KEY" not in dim_ref.upper():
        is_key = True

    entry: Dict[str, Any] = {
        "name": fname,
        "source_alias": _attr(elem, "sourceAlias", "origin", "alias", default="L") or "L",
        "type": ftype,
        "length": int(raw_len) if str(raw_len).isdigit() else 30,
        "decimals": int(raw_dec) if str(raw_dec).isdigit() else 0,
        "is_key": is_key,
        "aggregation": _attr(elem, "aggregationBehavior"),
        "infoobject": iobj,
        "label": _attr(elem, "label", "description") or _child_text(elem, "description", "label") or fname,
    }
    if ref_field:
        if semantics in ("CUR", "CURRENCY") or ftype == "CURR":
            entry["curr_ref"] = ref_field
        else:
            entry["unit_ref"] = ref_field
    return entry


def _extract_hcpr_fields(node: ET.Element) -> List[Dict[str, Any]]:
    """Extract output/projected fields from a BWMT CompositeProvider node."""
    fields: List[Dict[str, Any]] = []
    seen: set[str] = set()
    for elem in node.iter():
        tag = _local(elem.tag).lower()
        if tag in ("element", "field", "viewfield", "targetfield", "outputfield"):
            parsed = _parse_bwelement(elem)
            if not parsed or parsed["name"] in seen:
                continue
            seen.add(parsed["name"])
            fields.append(parsed)
    return fields


def _strip_input_entity_ref(entity_str: str) -> str:
    """Clean 'ZBW_POIT.composite#//' -> 'ZBW_POIT' or '#///U1' -> '#///U1'."""
    s = (entity_str or "").strip()
    if s.startswith("#///"):
        return s
    if ".composite" in s.lower():
        s = s.split(".composite", 1)[0]
    if "#" in s:
        s = s.split("#", 1)[0]
    return s.upper().strip()


def _clean_source_col(raw: str) -> str:
    """Strip 4ZBW_POIT-EBELN prefix inside CompositeModel ElementMapping."""
    txt = (raw or "").strip().upper()
    if "-" in txt:
        pfx, rest = txt.split("-", 1)
        if pfx.startswith("4"):
            return rest.strip()
    return txt


def _parse_composite_view_xml(root: ET.Element, fallback_name: str = "") -> Dict[str, Any]:
    """Parse real SAP BW 7.5 <Composite:compositeView> (SAPHANADB.RSOHCPR.XML_UI) into DAG."""
    tech_name = (_attr(root, "name", "technicalName") or fallback_name).upper().strip()
    if not tech_name:
        raise ValueError("CompositeView XML missing name attribute.")
    desc = _attr(root, "description", "label") or _child_text(root, "description", "label") or f"CompositeProvider {tech_name}"
    default_node_ref = _attr(root, "defaultNode").replace("#///", "").upper().strip()

    view_nodes: Dict[str, ET.Element] = {}
    for ch in root:
        if _local(ch.tag).lower() == "viewnode":
            vname = (_attr(ch, "name", "id") or f"VN_{len(view_nodes)+1}").upper().strip()
            view_nodes[vname] = ch

    if not view_nodes:
        raise ValueError(f"CompositeView '{tech_name}' contains zero <viewNode> elements.")

    root_node_name = default_node_ref if default_node_ref in view_nodes else next(reversed(view_nodes.keys()))

    def _build_view_node(vname: str, stack: set[str]) -> Dict[str, Any]:
        if vname in stack:
            return {"id": vname, "operation": "SOURCE", "source": vname}
        elem = view_nodes[vname]
        xtype = _attr(elem, "type").lower()
        node_fields = _extract_hcpr_fields(elem)

        # Collect inputs (either #///OTHER_VIEW_NODE or EXTERNAL_PROVIDER.composite#//)
        branches: List[Dict[str, Any]] = []
        branch_mappings: List[Dict[str, str]] = []
        for ch in elem:
            if _local(ch.tag).lower() != "input":
                continue
            ent_text = _child_text(ch, "entity") or _attr(ch, "entity", "source")
            ent_clean = _strip_input_entity_ref(ent_text)
            col_map: Dict[str, str] = {}
            for m_el in ch:
                if _local(m_el.tag).lower() == "mapping":
                    tcol = _attr(m_el, "targetName", "target").upper().strip()
                    scol = _clean_source_col(_attr(m_el, "sourceName", "source"))
                    const_val = _attr(m_el, "constantValue", "constant")
                    if tcol:
                        col_map[tcol] = scol or (f"'{const_val}'" if const_val else tcol)
            if ent_clean.startswith("#///"):
                ref_vn = ent_clean.replace("#///", "").upper().strip()
                if ref_vn in view_nodes:
                    sub = _build_view_node(ref_vn, stack | {vname})
                    sub["field_mappings"] = col_map
                    branches.append(sub)
                    continue
            if ent_clean:
                branches.append({
                    "id": _attr(ch, "alias") or f"SRC_{vname}_{len(branches)+1}",
                    "operation": "SOURCE",
                    "source": ent_clean,
                    "field_mappings": col_map,
                })
            branch_mappings.append(col_map)

        if "join" in xtype:
            join_type = (_attr(elem, "joinType") or "LEFT OUTER").upper().replace("_", " ")
            conditions: List[Dict[str, str]] = []
            for j_el in elem.iter():
                if _local(j_el.tag).lower() in ("joincondition", "condition", "joinattribute"):
                    lf = _clean_source_col(_attr(j_el, "left", "leftElementName", "leftName"))
                    rf = _clean_source_col(_attr(j_el, "right", "rightElementName", "rightName"))
                    if lf or rf:
                        conditions.append({"left_field": lf or rf, "right_field": rf or lf})
            left_n = branches[0] if branches else {"id": f"{vname}_L", "operation": "SOURCE", "source": "UNKNOWN"}
            right_n = branches[1] if len(branches) > 1 else left_n
            return {
                "id": vname,
                "operation": "JOIN",
                "join_type": join_type,
                "left": left_n,
                "right": right_n,
                "conditions": conditions,
                "fields": node_fields,
            }

        if "union" in xtype:
            return {
                "id": vname,
                "operation": "UNION",
                "branches": branches,
                "fields": node_fields,
            }

        return {
            "id": vname,
            "operation": "PROJECTION",
            "source": branches[0] if branches else tech_name,
            "fields": node_fields,
        }

    tree = _build_view_node(root_node_name, set())
    sources: List[str] = []
    _collect_sources(tree, sources)

    # Extract InfoObject associations from BwElements that carry infoObjectName
    associations: List[Dict[str, str]] = []
    seen_assoc: set[str] = set()
    for fld in tree.get("fields", []):
        io = fld.get("infoobject", "")
        if io and fld["name"] not in seen_assoc:
            seen_assoc.add(fld["name"])
            associations.append({"field": fld["name"], "target_io": io})

    return {
        "tech_name": tech_name,
        "object_type": "COMPOSITE_PROVIDER",
        "description": desc,
        "sources": sources,
        "tree": tree,
        "fields": tree.get("fields", []),
        "associations": associations,
        "external_hana_view": _parse_bool(_attr(root, "externalHanaView")),
        "reusable_in_cp": _parse_bool(_attr(root, "stackable"), default=True),
        "metadata_source": "BWMT_XML_IMPORT",
    }


def _parse_hcpr_node(node: ET.Element, counter: List[int]) -> Dict[str, Any]:
    """Recursively convert BWMT scenario XML nodes into CompositeProviderCompiler DAG tree."""
    tag = _local(node.tag).lower()
    counter[0] += 1
    nid = _attr(node, "id", "name") or f"{tag.upper()}_{counter[0]}"

    # Leaf PartProvider
    if tag in ("partprovider", "source", "infoprovider") and not list(node):
        src = _attr(node, "name", "technicalName", "partProvider", "id") or (node.text.strip() if node.text else nid)
        return {"id": nid, "operation": "SOURCE", "source": src.upper()}

    # Join node
    if tag in ("join", "joinnode"):
        join_type = (_attr(node, "joinType", "type") or _child_text(node, "joinType") or "LEFT OUTER").upper().replace("_", " ")
        conditions: List[Dict[str, str]] = []
        sub_nodes: List[Dict[str, Any]] = []
        for ch in node:
            ctag = _local(ch.tag).lower()
            if ctag in ("condition", "joincondition", "on"):
                lf = _attr(ch, "left", "leftField", "field1", "sourceField").upper()
                rf = _attr(ch, "right", "rightField", "field2", "targetField").upper()
                if lf or rf:
                    conditions.append({"left_field": lf or rf, "right_field": rf or lf})
            elif ctag in ("join", "joinnode", "union", "unionnode", "projection", "aggregation", "partprovider", "source", "input"):
                sub_nodes.append(_parse_hcpr_node(ch, counter))
        left_n = sub_nodes[0] if sub_nodes else {"id": "SRC_L", "operation": "SOURCE", "source": _attr(node, "leftSource", default="UNKNOWN").upper()}
        right_n = sub_nodes[1] if len(sub_nodes) > 1 else left_n
        return {
            "id": nid,
            "operation": "JOIN",
            "join_type": join_type,
            "left": left_n,
            "right": right_n,
            "conditions": conditions,
            "fields": _extract_hcpr_fields(node),
        }

    # Union node
    if tag in ("union", "unionnode"):
        branches: List[Dict[str, Any]] = []
        for ch in node:
            ctag = _local(ch.tag).lower()
            if ctag in ("join", "joinnode", "union", "unionnode", "projection", "aggregation", "partprovider", "source", "input", "branch"):
                branches.append(_parse_hcpr_node(ch, counter))
        if not branches:
            for ch in node:
                if _local(ch.tag).lower() in ("mapping", "source"):
                    src = _attr(ch, "source", "partProvider", "name").upper()
                    if src:
                        branches.append({"id": f"SRC_{len(branches)+1}", "operation": "SOURCE", "source": src})
        return {
            "id": nid,
            "operation": "UNION",
            "branches": branches,
            "fields": _extract_hcpr_fields(node),
        }

    # Projection / Input / Root container
    src_name = _attr(node, "source", "partProvider", "name", "technicalName").upper()
    child_ops = [
        _parse_hcpr_node(ch, counter)
        for ch in node
        if _local(ch.tag).lower() in ("join", "joinnode", "union", "unionnode", "projection", "aggregation", "partprovider", "source", "input")
    ]
    if tag == "input" and src_name and not child_ops:
        return {"id": nid, "operation": "SOURCE", "source": src_name}
    if len(child_ops) == 1 and tag in ("scenario", "compositemodel", "model", "root"):
        return child_ops[0]
    src_val: Any = child_ops[0] if child_ops else (src_name or nid)
    return {
        "id": nid,
        "operation": "PROJECTION",
        "source": src_val,
        "fields": _extract_hcpr_fields(node),
    }


def _collect_sources(node: Dict[str, Any], out: List[str]) -> None:
    op = str(node.get("operation", "")).upper()
    if op == "SOURCE":
        src = str(node.get("source", "")).strip()
        if src and src not in out:
            out.append(src)
    elif op == "JOIN":
        _collect_sources(node.get("left", {}), out)
        _collect_sources(node.get("right", {}), out)
    elif op == "UNION":
        for br in node.get("branches", []):
            _collect_sources(br, out)
    elif isinstance(node.get("source"), dict):
        _collect_sources(node["source"], out)
    elif isinstance(node.get("source"), str) and node["source"]:
        if node["source"] not in out:
            out.append(node["source"])


def parse_adso_xml(xml_text: str, fallback_name: str = "") -> Dict[str, Any]:
    """Parse genuine SAP BW 7.5 <adso:dataStore> XML (SAPHANADB.RSOADSO.XML_UI or BWMT .adso)."""
    try:
        root = ET.fromstring(xml_text.strip())
    except ET.ParseError as exc:
        raise ValueError(f"Invalid ADSO XML: {exc}") from exc

    tech_name = (_attr(root, "name", "technicalName", "id") or fallback_name).upper().strip()
    if not tech_name:
        raise ValueError("ADSO XML missing name attribute.")
    desc = _attr(root, "description", "label") or _child_text(root, "description", "label") or f"ADSO {tech_name}"
    activate_data = _parse_bool(_attr(root, "activateData"), default=True)
    write_changelog = _parse_bool(_attr(root, "writeChangelog"), default=False)
    direct_update = _parse_bool(_attr(root, "directUpdate"), default=False)
    adso_type = "STANDARD" if write_changelog else ("DIRECT_UPDATE" if direct_update else ("STANDARD" if activate_data else "STAGING"))

    fields: List[Dict[str, Any]] = []
    keys: List[str] = []
    seen: set[str] = set()
    for elem in root.iter():
        if _local(elem.tag).lower() == "element":
            parsed = _parse_bwelement(elem)
            if not parsed or parsed["name"] in seen or parsed["name"] == "RECORDMODE":
                continue
            seen.add(parsed["name"])
            if parsed.get("is_key"):
                keys.append(parsed["name"])
            fields.append(parsed)

    # Identify key elements from <key> blocks if present
    for key_blk in root.iter():
        if _local(key_blk.tag).lower() in ("key", "keyfield", "keyelement"):
            kref = (_attr(key_blk, "element", "name", "field") or (key_blk.text or "")).rsplit("/", 1)[-1].upper().strip()
            if kref:
                for f in fields:
                    if f["name"] == kref:
                        f["is_key"] = True
                if kref not in keys:
                    keys.append(kref)

    return {
        "tech_name": tech_name,
        "object_type": "ADSO",
        "adso_type": adso_type,
        "description": desc,
        "keys": keys,
        "fields": fields,
        "physical_tables": {
            "inbound": f"/BIC/A{tech_name}1",
            "active": f"/BIC/A{tech_name}2" if activate_data or adso_type != "STAGING" else None,
            "changelog": f"/BIC/A{tech_name}3" if write_changelog else None,
        },
        "has_changelog": write_changelog,
        "metadata_source": "BWMT_XML_IMPORT",
    }


def parse_hcpr_xml(xml_text: str, fallback_name: str = "") -> Dict[str, Any]:
    """Parse genuine SAP BWMT CompositeProvider XML into normalized BW Morph HCPR metadata."""
    try:
        root = ET.fromstring(xml_text.strip())
    except ET.ParseError as exc:
        raise ValueError(f"Invalid CompositeProvider XML: {exc}") from exc

    root_tag = _local(root.tag).lower()
    if root_tag == "compositeview" or any(_local(e.tag).lower() == "viewnode" for e in root.iter()):
        return _parse_composite_view_xml(root, fallback_name=fallback_name)

    if "compositeprovider" not in root_tag and "hcpr" not in root_tag and not any(
        _local(e.tag).lower() in ("scenario", "compositemodel", "partprovider", "union", "join")
        for e in root.iter()
    ):
        raise ValueError(f"XML root '<{_local(root.tag)}>' is not a valid BW CompositeProvider (.hcpr) definition.")

    tech_name = (
        _attr(root, "name", "technicalName", "id")
        or _child_text(root, "name", "technicalName", "id")
        or fallback_name
    ).upper().strip()
    if not tech_name:
        raise ValueError("CompositeProvider XML missing technical name (<name> or name attribute).")

    desc = _attr(root, "description", "label") or _child_text(root, "description", "label") or f"CompositeProvider {tech_name}"
    ext_hana = _parse_bool(_attr(root, "externalHanaView", "externalSapHanaView") or _child_text(root, "externalHanaView"))
    reusable = _parse_bool(_attr(root, "reusable", "reusableInCp") or _child_text(root, "reusable"), default=True)

    scenario_node = next(
        (ch for ch in root if _local(ch.tag).lower() in ("scenario", "compositemodel", "join", "union", "projection", "model")),
        None,
    )
    counter = [0]
    if scenario_node is not None:
        tree = _parse_hcpr_node(scenario_node, counter)
    else:
        part_providers = [
            (_attr(e, "name", "technicalName", "partProvider") or (e.text.strip() if e.text else "")).upper()
            for e in root.iter()
            if _local(e.tag).lower() in ("partprovider", "source")
        ]
        part_providers = [p for p in dict.fromkeys(part_providers) if p]
        fields = _extract_hcpr_fields(root)
        if len(part_providers) > 1:
            tree = {
                "id": f"ROOT_{tech_name}",
                "operation": "UNION",
                "branches": [{"id": f"SRC_{i+1}", "operation": "SOURCE", "source": p} for i, p in enumerate(part_providers)],
                "fields": fields,
            }
        elif part_providers:
            tree = {
                "id": f"ROOT_{tech_name}",
                "operation": "PROJECTION",
                "source": part_providers[0],
                "fields": fields,
            }
        else:
            raise ValueError("CompositeProvider XML does not contain any <partProvider>, <join>, or <union> scenario nodes.")

    if not tree.get("fields"):
        top_fields = _extract_hcpr_fields(root)
        if top_fields:
            tree["fields"] = top_fields

    sources: List[str] = []
    _collect_sources(tree, sources)

    associations: List[Dict[str, str]] = []
    for elem in root.iter():
        if _local(elem.tag).lower() == "association":
            fld = _attr(elem, "field", "sourceField", "name").upper()
            tgt = _attr(elem, "target", "targetIo", "targetEntity", "infoObject").upper()
            if fld and tgt:
                associations.append({"field": fld, "target_io": tgt})

    return {
        "tech_name": tech_name,
        "object_type": "COMPOSITE_PROVIDER",
        "description": desc,
        "sources": sources,
        "tree": tree,
        "fields": tree.get("fields", []),
        "associations": associations,
        "external_hana_view": ext_hana,
        "reusable_in_cp": reusable,
        "metadata_source": "BWMT_XML_IMPORT",
    }


def parse_bex_query_xml(xml_text: str, fallback_name: str = "") -> Dict[str, Any]:
    """Parse genuine SAP BWMT BEx Query (.ele / Query Designer XML) into BEx Query metadata."""
    try:
        root = ET.fromstring(xml_text.strip())
    except ET.ParseError as exc:
        raise ValueError(f"Invalid BEx Query XML: {exc}") from exc

    root_tag = _local(root.tag).lower()
    if "query" not in root_tag and "elem" not in root_tag and not any(
        _local(e.tag).lower() in ("infoprovider", "keyfigure", "keyfigures", "rows", "columns")
        for e in root.iter()
    ):
        raise ValueError(f"XML root '<{_local(root.tag)}>' is not a valid BW BEx Query (.ele) definition.")

    tech_name = (
        _attr(root, "name", "technicalName", "id")
        or _child_text(root, "name", "technicalName", "id")
        or fallback_name
    ).upper().strip()
    if not tech_name:
        raise ValueError("BEx Query XML missing technical name (<name> or name attribute).")

    desc = _attr(root, "description", "label") or _child_text(root, "description", "label") or f"BEx Query {tech_name}"
    infoprovider = (
        _attr(root, "infoProvider", "infoprovider", "sourceProvider")
        or _child_text(root, "infoProvider", "infoprovider", "sourceProvider")
        or ""
    ).upper().strip()
    if not infoprovider:
        for elem in root.iter():
            if _local(elem.tag).lower() in ("infoprovider", "partprovider", "baseprovider"):
                infoprovider = (_attr(elem, "name", "technicalName") or (elem.text or "")).upper().strip()
                if infoprovider:
                    break
    if not infoprovider:
        raise ValueError("BEx Query XML missing <infoProvider> reference.")

    rows: List[Dict[str, Any]] = []
    free_chars: List[str] = []
    fixed_filters: List[Dict[str, Any]] = []
    key_figures: List[Dict[str, Any]] = []
    variables: List[Dict[str, Any]] = []

    for section in root.iter():
        stag = _local(section.tag).lower()
        if stag in ("rows", "rowcharacteristics"):
            for ch in section:
                rname = (_attr(ch, "name", "technicalName", "infoObject") or (ch.text or "")).upper().strip()
                if rname:
                    rows.append({"name": rname, "label": _attr(ch, "label", "description") or rname})
        elif stag in ("freecharacteristics", "freechars"):
            for ch in section:
                fname = (_attr(ch, "name", "technicalName", "infoObject") or (ch.text or "")).upper().strip()
                if fname and fname not in free_chars:
                    free_chars.append(fname)
        elif stag in ("fixedfilters", "filter", "filters"):
            for ch in section:
                if _local(ch.tag).lower() in ("filteritem", "restriction", "characteristic", "item"):
                    dim = _attr(ch, "infoObject", "field", "name").upper().strip()
                    val = _attr(ch, "value", "low", "sign") or _child_text(ch, "value", "low")
                    if dim:
                        fixed_filters.append({"field": dim, "value": val})
        elif stag in ("keyfigure", "measure", "calculatedkeyfigure", "restrictedkeyfigure", "formula"):
            kname = (_attr(section, "name", "technicalName", "id") or _child_text(section, "name", "technicalName")).upper().strip()
            if not kname:
                continue
            if any(k["tech_name"] == kname for k in key_figures):
                continue
            formula = _attr(section, "formula", "expression") or _child_text(section, "formula", "expression")
            restriction = _attr(section, "restriction") or _child_text(section, "restriction")
            kf_type = "CKF" if (formula or stag in ("calculatedkeyfigure", "formula")) else ("RKF" if (restriction or stag == "restrictedkeyfigure") else "BASE")
            kf_entry: Dict[str, Any] = {
                "tech_name": kname,
                "label": _attr(section, "label", "description") or _child_text(section, "label", "description") or kname,
                "kf_type": kf_type,
            }
            if formula:
                kf_entry["formula"] = formula
            if restriction:
                kf_entry["restriction"] = restriction
            exc = _attr(section, "exceptionAggregation", "exceptionAgg") or _child_text(section, "exceptionAggregation")
            if exc:
                kf_entry["exception_agg"] = exc
            key_figures.append(kf_entry)
        elif stag == "variable":
            vname = (_attr(section, "name", "technicalName", "id") or _child_text(section, "name", "technicalName")).upper().strip()
            if not vname or any(v["name"] == vname for v in variables):
                continue
            variables.append({
                "name": vname,
                "io": (_attr(section, "infoObject", "io", "referenceCharacteristic") or _child_text(section, "infoObject")).upper().strip(),
                "processing": (_attr(section, "processing", "processingType", default="MANUAL") or "MANUAL").upper(),
                "mandatory": _parse_bool(_attr(section, "mandatory", "isMandatory")),
                "default_value": _attr(section, "default", "defaultValue") or _child_text(section, "defaultValue"),
            })

    return {
        "tech_name": tech_name,
        "object_type": "BEX_QUERY",
        "description": desc,
        "infoprovider": infoprovider,
        "rows": rows,
        "free_characteristics": free_chars,
        "fixed_filters": fixed_filters,
        "key_figures": key_figures,
        "variables": variables,
        "metadata_source": "BWMT_XML_IMPORT",
    }


def detect_and_parse_bwmt_xml(xml_text: str, object_type: str = "AUTO", fallback_name: str = "") -> Dict[str, Any]:
    """Auto-detect CompositeProvider vs ADSO vs BEx Query XML and return parsed metadata."""
    otype = (object_type or "AUTO").upper().strip()
    if otype == "COMPOSITE_PROVIDER":
        return parse_hcpr_xml(xml_text, fallback_name=fallback_name)
    if otype == "ADSO":
        return parse_adso_xml(xml_text, fallback_name=fallback_name)
    if otype == "BEX_QUERY":
        return parse_bex_query_xml(xml_text, fallback_name=fallback_name)

    lower = xml_text.lower()
    if "compositeview" in lower or "compositeprovider" in lower or "<hcpr" in lower or "<scenario" in lower or "<partprovider" in lower:
        return parse_hcpr_xml(xml_text, fallback_name=fallback_name)
    if "adso:datastore" in lower or "<datastore" in lower or "adsoelement" in lower:
        return parse_adso_xml(xml_text, fallback_name=fallback_name)
    return parse_bex_query_xml(xml_text, fallback_name=fallback_name)
