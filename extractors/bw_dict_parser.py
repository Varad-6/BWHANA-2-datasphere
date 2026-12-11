"""
SAP BW 7.5 (SAP_BW 750) Dictionary Metadata Parser & Eclipse HANA Dump Helper
Reconstructs 100% real BW objects (CompositeProviders, BEx Queries, ADSOs, Transformations,
InfoObjects) directly from SAPHANADB metadata dictionary snapshots (RSOHCPR*, RSOADSO*,
RSRREPDIR, RSZELT*, RSZ*, RSTRAN*, RSDIOBJ*). Zero mock or synthetic fallback data.
"""

import re
from typing import Any, Dict, List, Optional, Tuple
from extractors.bwmt_xml_parser import parse_adso_xml, parse_hcpr_xml


def _clean_bw_field_name(raw_name: str, infoprovider: str = "") -> str:
    """Strip 4<INFOPROVIDER>- prefix and normalize BW technical field names."""
    txt = str(raw_name or "").strip().upper()
    if not txt:
        return ""
    if "-" in txt:
        prefix, rest = txt.split("-", 1)
        if prefix.startswith("4") or (infoprovider and prefix.endswith(infoprovider.upper())):
            return rest.strip()
    return txt


def _hcprt_label_map(rsohcprt_rows: List[Dict[str, Any]], hcpr_name: str) -> Tuple[str, Dict[str, str]]:
    """Extract English CompositeProvider title and element labels from RSOHCPRT rows."""
    title = f"CompositeProvider {hcpr_name}"
    labels: Dict[str, str] = {}
    target = hcpr_name.upper().strip()
    for r in rsohcprt_rows:
        if str(r.get("HCPRNM", "")).upper().strip() != target:
            continue
        objnm = str(r.get("COLNAME") or r.get("OBJNM") or "").strip()
        txtlg = str(r.get("DESCRIPTION") or r.get("TXTLG") or "").strip()
        if not txtlg:
            continue
        if not objnm:
            title = txtlg
        else:
            # RSOHCPRT encodes paths like !23!2F!2F!2FU1!2FMENGE!2FMENGE
            parts = [p for p in objnm.split("!2F") if p and "!23" not in p and "!C2" not in p]
            if parts:
                labels[parts[-1].upper()] = txtlg
    return title, labels


def _resolve_rszcalc_formula(
    eltuid: str,
    calc_by_elt: Dict[str, List[Dict[str, Any]]],
    elt_dir: Dict[str, Dict[str, Any]],
    range_by_elt: Dict[str, List[Dict[str, Any]]],
    infoprovider: str,
    depth: int = 0,
) -> str:
    """Recursively reconstruct readable formula expression from BW RSZCALC steps."""
    if depth > 12:
        return eltuid
    steps = sorted(calc_by_elt.get(eltuid, []), key=lambda x: str(x.get("STEPNR", "")))
    if not steps:
        ranges = range_by_elt.get(eltuid, [])
        for r in ranges:
            if str(r.get("IOBJNM", "")).upper() == "1KYFNM" and r.get("LOW"):
                return _clean_bw_field_name(str(r["LOW"]), infoprovider)
        d = elt_dir.get(eltuid, {})
        return str(d.get("MAPNAME") or eltuid)

    step_exprs: Dict[str, str] = {}

    def _op_val(flg: str, oper: str) -> str:
        f = str(flg or "").upper().strip()
        op = str(oper or "").strip()
        if f == "C":  # Constant literal
            return op
        if f == "S":  # Prior step number (e.g. 001)
            return step_exprs.get(op, step_exprs.get(op.zfill(3), op))
        # B or other element UID reference
        return _resolve_rszcalc_formula(op, calc_by_elt, elt_dir, range_by_elt, infoprovider, depth + 1)

    for st in steps:
        snr = str(st.get("STEPNR", "001"))
        opera = str(st.get("OPERA", "")).strip()
        left = _op_val(str(st.get("O1FLG", "")), str(st.get("OPER1", "")))
        right = _op_val(str(st.get("O2FLG", "")), str(st.get("OPER2", "")))
        if opera in ("+", "-", "*", "/"):
            expr = f"({left} {opera} {right})" if len(steps) > 1 else f"{left} {opera} {right}"
        elif opera:
            expr = f"{opera}({left}, {right})" if right else f"{opera}({left})"
        else:
            expr = left or right
        step_exprs[snr] = expr

    last_snr = str(steps[-1].get("STEPNR", "001"))
    return step_exprs.get(last_snr, "")


def reconstruct_from_dictionary_snapshot(snapshot: Dict[str, List[Dict[str, Any]]]) -> Dict[str, Any]:
    """
    Convert a dictionary table snapshot (from HANA SAPHANADB or offline dump files)
    into normalized BW Morph objects and dependency edges.
    """
    hcpr_rows = snapshot.get("RSOHCPR", [])
    hcprt_rows = snapshot.get("RSOHCPRT", [])
    adso_rows = snapshot.get("RSOADSO", [])
    adsot_rows = snapshot.get("RSOADSOT", [])
    rrep_rows = snapshot.get("RSRREPDIR", [])
    eltdir_rows = snapshot.get("RSZELTDIR", [])
    xref_rows = snapshot.get("RSZELTXREF", [])
    elttxt_rows = snapshot.get("RSZELTTXT", [])
    calc_rows = snapshot.get("RSZCALC", [])
    range_rows = snapshot.get("RSZRANGE", [])
    select_rows = snapshot.get("RSZSELECT", [])
    globv_rows = snapshot.get("RSZGLOBV", [])
    tran_rows = snapshot.get("RSTRAN", [])
    trule_rows = snapshot.get("RSTRANRULE", [])
    tfield_rows = snapshot.get("RSTRANFIELD", [])
    area_rows = snapshot.get("RSDAREA", [])
    areat_rows = snapshot.get("RSDAREAT", [])
    rsds_rows = snapshot.get("RSDS", [])
    rsdst_rows = snapshot.get("RSDST", [])
    rsds_fld_rows = snapshot.get("RSDSSEGFD", [])
    dtp_rows = snapshot.get("RSBKDTP", [])
    dtpt_rows = snapshot.get("RSBKDTPT", [])
    pc_rows = snapshot.get("RSPCCHAIN", [])
    pct_rows = snapshot.get("RSPCCHAINT", [])
    iobj_rows = snapshot.get("RSDIOBJ", [])
    iobjt_rows = snapshot.get("RSDIOBJT", [])
    hiedir_rows = snapshot.get("RSHIEDIR", [])
    hier_iobjs: set[str] = {str(h.get("IOBJNM", "")).upper().strip() for h in hiedir_rows if h.get("IOBJNM")}
    dict_langs: set[str] = set()
    for tbl in (hcprt_rows, adsot_rows, elttxt_rows, iobjt_rows):
        for r in tbl:
            lg = str(r.get("LANGU", "")).upper().strip()
            if lg:
                dict_langs.add(lg)

    objects: List[Dict[str, Any]] = []
    dependencies: List[Tuple[str, str, str]] = []

    # 0. InfoAreas metadata lookup
    areat_desc: Dict[str, str] = {
        str(r.get("INFOAREA", "")).upper().strip(): str(r.get("TXTLG") or r.get("TXTSH") or "").strip()
        for r in areat_rows
        if r.get("INFOAREA") and (r.get("TXTLG") or r.get("TXTSH"))
    }
    infoareas_meta: Dict[str, Dict[str, Any]] = {}
    for ar in area_rows:
        ia = str(ar.get("INFOAREA", "")).upper().strip()
        if not ia:
            continue
        infoareas_meta[ia] = {
            "infoarea": ia,
            "parent": str(ar.get("INFOAREA_P") or "").upper().strip(),
            "description": areat_desc.get(ia, ia),
        }

    # Build DTP lookup indexed by target and source
    dtp_txt_map = {
        str(r.get("DTP", "")).upper().strip(): str(r.get("TXTLG") or "").strip()
        for r in dtpt_rows
        if r.get("DTP")
    }
    dtps_by_target: Dict[str, List[Dict[str, Any]]] = {}
    dtp_target_map: Dict[str, str] = {}
    for dr in dtp_rows:
        dtp_id = str(dr.get("DTP", "")).upper().strip()
        src_clean = str(dr.get("SRC", "")).strip().split()[0].upper() if dr.get("SRC") else ""
        tgt_clean = str(dr.get("TGT", "")).strip().split()[0].upper() if dr.get("TGT") else ""
        if not dtp_id or not tgt_clean:
            continue
        dtp_entry = {
            "dtp": dtp_id,
            "description": dtp_txt_map.get(dtp_id, dtp_id),
            "source": src_clean,
            "source_type": str(dr.get("SRCTP", "")).strip(),
            "target": tgt_clean,
            "target_type": str(dr.get("TGTTP", "")).strip(),
            "updmode": str(dr.get("UPDMODE", "")).strip(),
            "processmode": str(dr.get("PROCESSMODE", "")).strip(),
        }
        dtps_by_target.setdefault(tgt_clean, []).append(dtp_entry)
        dtp_target_map[dtp_id] = tgt_clean
        if src_clean and tgt_clean:
            dependencies.append((src_clean, tgt_clean, "DTP_LOAD"))

    # 1. ADSOs from RSOADSO (+ RSOADSOT)
    adso_desc_map: Dict[str, str] = {}
    adso_col_labels: Dict[Tuple[str, str], str] = {}
    for r in adsot_rows:
        anm = str(r.get("ADSONM", "")).upper().strip()
        desc_v = str(r.get("DESCRIPTION") or r.get("TXTLG") or "").strip()
        col_v = str(r.get("COLNAME") or "").strip()
        if not anm or not desc_v:
            continue
        if not col_v:
            adso_desc_map[anm] = desc_v
        else:
            parts = [p for p in col_v.split("!2F") if p and "!23" not in p]
            if parts:
                adso_col_labels[(anm, parts[-1].upper())] = desc_v

    adso_keys_by_name: Dict[str, set[str]] = {}
    adso_names_set: set[str] = set()
    obj_infoarea_map: Dict[str, str] = {}
    for r in adso_rows:
        adsonm = str(r.get("ADSONM", "")).upper().strip()
        xml_ui = str(r.get("XML_UI", "") or "").strip()
        if not adsonm:
            continue
        adso_names_set.add(adsonm)
        if xml_ui:
            parsed_adso = parse_adso_xml(xml_ui, fallback_name=adsonm)
        else:
            adso_type = "STANDARD" if str(r.get("WRITE_CHANGELOG", "")).upper() == "X" else (
                "STAGING" if str(r.get("DIRECT_UPDATE", "")).upper() != "X" and str(r.get("ACTIVATE_DATA", "")).upper() != "X" else "CUBE_DATAMART"
            )
            parsed_adso = {
                "tech_name": adsonm,
                "object_type": "ADSO",
                "adso_type": adso_type,
                "description": adso_desc_map.get(adsonm) or f"ADSO {adsonm}",
                "keys": [],
                "fields": [],
                "physical_tables": {
                    "inbound": f"/BIC/A{adsonm}1",
                    "active": f"/BIC/A{adsonm}2" if adso_type != "STAGING" else None,
                    "changelog": f"/BIC/A{adsonm}3" if adso_type == "STANDARD" else None,
                },
                "has_changelog": adso_type == "STANDARD",
            }
        if adsonm in adso_desc_map:
            parsed_adso["description"] = adso_desc_map[adsonm]
        for fld in parsed_adso.get("fields", []):
            fn = str(fld.get("name", "")).upper()
            if (adsonm, fn) in adso_col_labels:
                fld["label"] = adso_col_labels[(adsonm, fn)]
        adso_keys_by_name[adsonm] = {str(k).upper() for k in parsed_adso.get("keys", [])}
        if str(r.get("WRITE_CHANGELOG", "")).upper() == "X":
            parsed_adso["has_changelog"] = True
            parsed_adso["adso_type"] = "STANDARD"
        ia = str(r.get("INFOAREA", "")).upper().strip()
        parsed_adso["infoarea"] = ia
        if ia:
            obj_infoarea_map[adsonm] = ia
        if dtps_by_target.get(adsonm):
            parsed_adso["dtps"] = dtps_by_target[adsonm]
        parsed_adso["metadata_source"] = "SAPHANADB_DICT"
        objects.append(
            {
                "tech_name": adsonm,
                "object_type": "ADSO",
                "description": parsed_adso["description"],
                "complexity_score": 3 if parsed_adso.get("has_changelog") else 2,
                "migration_path": "Path 4",
                "raw_metadata": parsed_adso,
            }
        )

    # 2. CompositeProviders from RSOHCPR (+ RSOHCPRT)
    def _propagate_keys_in_tree(node: Any, src_keys: set[str]) -> None:
        if not isinstance(node, dict):
            return
        for fld in node.get("fields") or []:
            if isinstance(fld, dict) and str(fld.get("name", "")).upper() in src_keys:
                fld["is_key"] = True
        op = str(node.get("operation", "")).upper()
        if op == "JOIN":
            _propagate_keys_in_tree(node.get("left"), src_keys)
            _propagate_keys_in_tree(node.get("right"), src_keys)
        elif op == "UNION":
            for br in node.get("branches") or []:
                _propagate_keys_in_tree(br, src_keys)
        elif isinstance(node.get("source"), dict):
            _propagate_keys_in_tree(node["source"], src_keys)

    for r in hcpr_rows:
        hcprnm = str(r.get("HCPRNM", "")).upper().strip()
        xml_ui = str(r.get("XML_UI", "") or r.get("XML_DEF", "") or "").strip()
        if not hcprnm or not xml_ui:
            continue
        parsed_hcpr = parse_hcpr_xml(xml_ui, fallback_name=hcprnm)
        title, label_map = _hcprt_label_map(hcprt_rows, hcprnm)
        parsed_hcpr["description"] = title

        # Inherit primary key flags from underlying PartProvider ADSOs when HCPR XML leaves __NON_KEY
        inherited_keys: set[str] = set()
        for src in parsed_hcpr.get("sources", []):
            inherited_keys.update(adso_keys_by_name.get(str(src).upper(), set()))
        for fld in parsed_hcpr.get("fields", []):
            fn = str(fld.get("name", "")).upper()
            if fn in label_map:
                fld["label"] = label_map[fn]
            if fn in inherited_keys:
                fld["is_key"] = True
        if inherited_keys and parsed_hcpr.get("tree"):
            _propagate_keys_in_tree(parsed_hcpr["tree"], inherited_keys)

        ia = str(r.get("INFOAREA", "")).upper().strip()
        parsed_hcpr["infoarea"] = ia
        if ia:
            obj_infoarea_map[hcprnm] = ia
        parsed_hcpr["metadata_source"] = "SAPHANADB_DICT"
        objects.append(
            {
                "tech_name": hcprnm,
                "object_type": "COMPOSITE_PROVIDER",
                "description": title,
                "complexity_score": 4 if len(parsed_hcpr.get("sources", [])) > 1 else 3,
                "migration_path": "Path 5",
                "raw_metadata": parsed_hcpr,
            }
        )
        for src in parsed_hcpr.get("sources", []):
            dependencies.append((src, hcprnm, "PROVIDES_DATA_TO"))

    # 3. BEx Queries from RSRREPDIR + RSZELT* + RSZ*
    elt_dir = {str(r.get("ELTUID", "")): r for r in eltdir_rows if r.get("ELTUID")}
    elt_txt = {
        str(r.get("ELTUID", "")): str(r.get("TXTLG") or r.get("TXTSH") or "").strip()
        for r in elttxt_rows
        if r.get("ELTUID") and (r.get("TXTLG") or r.get("TXTSH"))
    }
    calc_by_elt: Dict[str, List[Dict[str, Any]]] = {}
    for cr in calc_rows:
        calc_by_elt.setdefault(str(cr.get("ELTUID", "")), []).append(cr)

    range_by_elt: Dict[str, List[Dict[str, Any]]] = {}
    for rr in range_rows:
        range_by_elt.setdefault(str(rr.get("ELTUID", "")), []).append(rr)

    select_by_elt: Dict[str, Dict[str, Any]] = {}
    for sr in select_rows:
        select_by_elt[str(sr.get("ELTUID", ""))] = sr

    all_child_map: Dict[str, List[Dict[str, Any]]] = {}
    for xr in xref_rows:
        all_child_map.setdefault(str(xr.get("SELTUID", "")), []).append(xr)

    xref_by_cube: Dict[str, List[Dict[str, Any]]] = {}
    for xr in xref_rows:
        xref_by_cube.setdefault(str(xr.get("INFOCUBE", "")).upper(), []).append(xr)

    def _collect_query_subtree(root_uid: str) -> List[Dict[str, Any]]:
        """Collect RSZELTXREF edges reachable strictly from a single query COMPUID."""
        edges: List[Dict[str, Any]] = []
        seen_uids: set[str] = set()
        queue = [root_uid]
        while queue:
            cur = queue.pop(0)
            if cur in seen_uids:
                continue
            seen_uids.add(cur)
            for edge in all_child_map.get(cur, []):
                edges.append(edge)
                tuid = str(edge.get("TELTUID", ""))
                if tuid and tuid not in seen_uids:
                    queue.append(tuid)
        return edges

    for qr in rrep_rows:
        compid = str(qr.get("COMPID", "")).upper().strip()
        compuid = str(qr.get("COMPUID", "")).strip()
        infoprovider = str(qr.get("INFOCUBE", "")).upper().strip()
        if not compid or not infoprovider:
            continue

        cube_xrefs = _collect_query_subtree(compuid) if compuid in all_child_map else xref_by_cube.get(infoprovider, [])
        child_map: Dict[str, List[Dict[str, Any]]] = {}
        for x in cube_xrefs:
            child_map.setdefault(str(x.get("SELTUID", "")), []).append(x)

        rows_dims: List[Dict[str, Any]] = []
        free_chars: List[str] = []
        fixed_filters: List[Dict[str, Any]] = []
        key_figures: List[Dict[str, Any]] = []
        seen_dims: set[str] = set()
        seen_kfs: set[str] = set()

        # Traverse COL -> NIL (Structures / Measures / Formulas) and ROW / AGG / FLT
        col_struct_uids = list(
            dict.fromkeys(
                str(x.get("TELTUID", ""))
                for x in cube_xrefs
                if str(x.get("LAYTP", "")).upper() == "COL"
            )
        )
        # Walk structure children for measures/formulas
        for suid in col_struct_uids:
            for item_x in sorted(child_map.get(suid, []), key=lambda x: int(x.get("POSN") or 0)):
                tuid = str(item_x.get("TELTUID", ""))
                edir = elt_dir.get(tuid, {})
                deftp = str(edir.get("DEFTP", "")).upper()
                if deftp not in ("SEL", "FML", "CKF", "RKF"):
                    continue
                ranges = range_by_elt.get(tuid, [])
                kyf_low = ""
                restrictions: List[str] = []
                restriction_filters: List[Dict[str, Any]] = []
                for rg in ranges:
                    iobj = str(rg.get("IOBJNM", "")).upper()
                    if iobj == "1KYFNM":
                        kyf_low = _clean_bw_field_name(str(rg.get("LOW", "")), infoprovider)
                    elif iobj and rg.get("LOW") is not None:
                        fld_clean = _clean_bw_field_name(iobj, infoprovider)
                        opt_clean = str(rg.get("OPT", "EQ") or "EQ").upper()
                        low_val = str(rg.get("LOW"))
                        high_val = str(rg.get("HIGH")) if rg.get("HIGH") is not None else ""
                        restrictions.append(f"{fld_clean} {opt_clean} '{low_val}'")
                        restriction_filters.append({
                            "field": fld_clean,
                            "infoobject": iobj,
                            "opt": opt_clean,
                            "low": low_val,
                            "high": high_val,
                        })

                calc_rows_for_uid = calc_by_elt.get(tuid, [])
                exc_agg = ""
                exc_ref = ""
                for cr in calc_rows_for_uid:
                    if cr.get("AGGREXC"):
                        exc_agg = str(cr["AGGREXC"]).strip().upper()
                        exc_ref = _clean_bw_field_name(str(cr.get("AGGRCHA") or ""), infoprovider)
                        break

                mapname = str(edir.get("MAPNAME") or "").upper().strip()
                label = elt_txt.get(tuid) or mapname or kyf_low or tuid
                has_formula_ops = any(str(cr.get("OPERA", "")).strip() for cr in calc_rows_for_uid)
                if deftp == "FML" or (has_formula_ops and not kyf_low):
                    formula = _resolve_rszcalc_formula(tuid, calc_by_elt, elt_dir, range_by_elt, infoprovider)
                    kf_tech = mapname or re.sub(r"[^A-Z0-9_]", "_", label.upper())[:24] or f"CKF_{tuid[:6]}"
                    if kf_tech not in seen_kfs:
                        seen_kfs.add(kf_tech)
                        ckf_entry: Dict[str, Any] = {
                            "tech_name": kf_tech,
                            "label": label,
                            "kf_type": "CKF",
                            "formula": formula,
                        }
                        if exc_agg:
                            ckf_entry["exception_agg"] = exc_agg
                            if exc_ref:
                                ckf_entry["exception_agg_ref"] = exc_ref
                        key_figures.append(ckf_entry)
                elif kyf_low == "1ROWCOUNT":
                    if "ROWCOUNT" not in seen_kfs:
                        seen_kfs.add("ROWCOUNT")
                        key_figures.append({"tech_name": "ROWCOUNT", "label": "Number of Records", "kf_type": "BASE"})
                elif kyf_low:
                    kf_type = "RKF" if restrictions else "BASE"
                    kf_tech = mapname or (f"{kyf_low}_{len(seen_kfs)+1}" if kyf_low in seen_kfs else kyf_low)
                    seen_kfs.add(kf_tech)
                    entry: Dict[str, Any] = {
                        "tech_name": kf_tech,
                        "source_name": kyf_low,
                        "label": label if label != kyf_low else kyf_low,
                        "kf_type": kf_type,
                    }
                    if restrictions:
                        entry["restriction"] = " AND ".join(restrictions)
                        entry["restriction_filters"] = restriction_filters
                    if exc_agg:
                        entry["exception_agg"] = exc_agg
                        if exc_ref:
                            entry["exception_agg_ref"] = exc_ref
                    key_figures.append(entry)

        # ROW characteristics
        for rx in sorted([x for x in cube_xrefs if str(x.get("LAYTP", "")).upper() == "ROW"], key=lambda x: int(x.get("POSN") or 0)):
            tuid = str(rx.get("TELTUID", ""))
            sel = select_by_elt.get(tuid, {})
            cname = _clean_bw_field_name(str(sel.get("IOBJNM", "")), infoprovider)
            if cname and cname not in seen_dims and cname != "1KYFNM":
                seen_dims.add(cname)
                rows_dims.append({"name": cname, "label": elt_txt.get(tuid) or cname})

        # AGG (Free Characteristics excluding rows & structures)
        for ax in sorted([x for x in cube_xrefs if str(x.get("LAYTP", "")).upper() == "AGG"], key=lambda x: int(x.get("POSN") or 0)):
            tuid = str(ax.get("TELTUID", ""))
            sel = select_by_elt.get(tuid, {})
            cname = _clean_bw_field_name(str(sel.get("IOBJNM", "")), infoprovider)
            if cname and cname not in seen_dims and cname != "1KYFNM" and cname not in free_chars:
                free_chars.append(cname)

        # Variables associated with this query or infoprovider
        variables: List[Dict[str, Any]] = []
        for vr in globv_rows:
            vcomp = str(vr.get("COMPID", "")).upper().strip()
            vcube = str(vr.get("INFOCUBE", "")).upper().strip()
            if (vcomp and vcomp != compid) or (not vcomp and vcube and vcube != infoprovider):
                continue
            vproctp = str(vr.get("VPROCTP", "")).strip()
            proc = "CUSTOMER_EXIT" if vproctp in ("4", "5") else ("SAP_EXIT" if vproctp == "3" else "MANUAL")
            variables.append({
                "name": str(vr.get("VNAM", "")).upper(),
                "io": _clean_bw_field_name(str(vr.get("IOBJNM", "")), infoprovider),
                "processing": proc,
                "mandatory": str(vr.get("VARINPUT", "")).upper() == "1",
                "default_value": str(vr.get("LOW", "") or ""),
            })

        q_desc = elt_txt.get(compuid) or f"BEx Query {compid}"
        q_ia = obj_infoarea_map.get(infoprovider, "")
        if q_ia:
            obj_infoarea_map[compid] = q_ia
        objects.append(
            {
                "tech_name": compid,
                "object_type": "BEX_QUERY",
                "description": q_desc,
                "complexity_score": 4 if any(k.get("kf_type") in ("CKF", "RKF") for k in key_figures) else 3,
                "migration_path": "Path 6",
                "raw_metadata": {
                    "tech_name": compid,
                    "compuid": compuid,
                    "object_type": "BEX_QUERY",
                    "description": q_desc,
                    "infoprovider": infoprovider,
                    "infoarea": q_ia,
                    "is_standard_s4": compid.startswith("2C"),
                    "rows": rows_dims,
                    "free_characteristics": free_chars,
                    "fixed_filters": fixed_filters,
                    "key_figures": key_figures,
                    "variables": variables,
                    "source_languages": sorted(dict_langs) if dict_langs else ["E"],
                    "metadata_source": "SAPHANADB_DICT",
                },
            }
        )
        dependencies.append((infoprovider, compid, "QUERIED_BY"))

    # 4. Transformations from RSTRAN + RSTRANRULE + RSTRANFIELD
    rules_by_tran: Dict[str, List[Dict[str, Any]]] = {}
    for rl in trule_rows:
        rules_by_tran.setdefault(str(rl.get("TRANID", "")), []).append(rl)

    fields_by_tran_rule: Dict[Tuple[str, Any], List[Dict[str, Any]]] = {}
    for fl in tfield_rows:
        fields_by_tran_rule.setdefault((str(fl.get("TRANID", "")), fl.get("RULEID")), []).append(fl)

    for tr in tran_rows:
        tid = str(tr.get("TRANID", "")).strip()
        src = str(tr.get("SOURCENAME", "")).strip().split()[0].upper()
        tgt = str(tr.get("TARGETNAME", "")).strip().upper()
        if not tid or not src or not tgt:
            continue
        t_rules = rules_by_tran.get(tid, [])
        mappings: List[Dict[str, Any]] = []
        routines: List[Dict[str, Any]] = []
        for rl in t_rules:
            rid = rl.get("RULEID")
            rtype = str(rl.get("RULETYPE", "DIRECT")).upper()
            rfields = fields_by_tran_rule.get((tid, rid), [])
            srcs = [str(f.get("FIELDNM", "")).upper() for f in rfields if str(f.get("PARAMTYPE", "")).upper() in ("0", "S", "SOURCE")]
            tgts = [str(f.get("FIELDNM", "")).upper() for f in rfields if str(f.get("PARAMTYPE", "")).upper() in ("1", "T", "TARGET")]
            mappings.append({
                "rule_id": rid,
                "rule_type": rtype,
                "source_fields": srcs,
                "target_fields": tgts,
            })
            if str(rl.get("ABAP", "")).upper() == "X" or rtype in ("ROUTINE", "FORMULA"):
                routines.append({"rule_id": rid, "rule_type": rtype, "amdp": rl.get("AMDP") == "X"})

        has_complex = bool(routines or tr.get("STARTROUTINE") or tr.get("ENDROUTINE") or tr.get("EXPERT"))
        tr_name = f"TR_{src}_{tgt}"[:80]
        tr_ia = obj_infoarea_map.get(tgt) or obj_infoarea_map.get(src) or ""
        objects.append(
            {
                "tech_name": tr_name,
                "object_type": "TRANSFORMATION",
                "description": f"Transformation {src} -> {tgt} ({tid[:12]})",
                "complexity_score": 4 if has_complex else 2,
                "migration_path": "Path 3",
                "raw_metadata": {
                    "tech_name": tr_name,
                    "tran_id": tid,
                    "object_type": "TRANSFORMATION",
                    "source_provider": src,
                    "target_provider": tgt,
                    "source_type": str(tr.get("SOURCETYPE", "")),
                    "target_type": str(tr.get("TARGETTYPE", "")),
                    "infoarea": tr_ia,
                    "mappings": mappings,
                    "routines": routines,
                    "has_start_routine": bool(tr.get("STARTROUTINE")),
                    "has_end_routine": bool(tr.get("ENDROUTINE")),
                    "has_expert_routine": bool(tr.get("EXPERT")),
                    "metadata_source": "SAPHANADB_DICT",
                },
            }
        )
        dependencies.append((src, tgt, "DATA_FLOW"))

    # 5. DataSources from RSDS + RSDST + RSDSSEGFD
    ds_desc_map: Dict[str, str] = {
        str(r.get("DATASOURCE", "")).upper().strip(): str(r.get("TXTLG") or r.get("TXTMD") or r.get("TXTSH") or "").strip()
        for r in rsdst_rows
        if r.get("DATASOURCE") and (r.get("TXTLG") or r.get("TXTMD") or r.get("TXTSH"))
    }
    ds_fields_map: Dict[str, List[Dict[str, Any]]] = {}
    for fr in sorted(rsds_fld_rows, key=lambda x: int(x.get("POSIT") or 0)):
        ds_nm = str(fr.get("DATASOURCE", "")).upper().strip()
        fn = str(fr.get("FIELDNM", "")).upper().strip()
        if not ds_nm or not fn:
            continue
        ds_fields_map.setdefault(ds_nm, []).append({
            "name": fn,
            "type": str(fr.get("DATATYPE", "CHAR")).upper(),
            "length": int(fr.get("LENG") or 30),
            "decimals": int(fr.get("DECIMALS") or 0),
            "is_key": str(fr.get("KEYFIELD", "")).upper() == "X",
            "infoobject": str(fr.get("IOBJNM", "")).upper().strip(),
            "label": fn,
        })

    for dr in rsds_rows:
        ds_nm = str(dr.get("DATASOURCE", "")).upper().strip()
        if not ds_nm:
            continue
        applnm = str(dr.get("APPLNM", "")).upper().strip()
        ia = applnm if applnm and applnm != "NODESNOTCONNECTED" else obj_infoarea_map.get(ds_nm, "")
        ds_fields = ds_fields_map.get(ds_nm, [])
        if ds_nm in adso_names_set:
            # Collision with same-named ADSO (e.g. ZBW_EKPO): enrich the ADSO without overwriting primary key
            adso_obj = next((o for o in objects if o["tech_name"] == ds_nm and o["object_type"] == "ADSO"), None)
            if adso_obj:
                adso_obj["raw_metadata"]["datasource_schema"] = ds_fields
                adso_obj["raw_metadata"]["logsys"] = str(dr.get("LOGSYS", "")).strip()
                if not adso_obj["raw_metadata"].get("fields") and ds_fields:
                    adso_obj["raw_metadata"]["fields"] = [dict(f) for f in ds_fields]
                if not adso_obj["raw_metadata"].get("keys"):
                    ds_keys = [f["name"] for f in ds_fields if f.get("is_key") and f.get("name")]
                    if ds_keys:
                        adso_obj["raw_metadata"]["keys"] = ds_keys
            continue
        obj_infoarea_map.setdefault(ds_nm, ia)
        objects.append(
            {
                "tech_name": ds_nm,
                "object_type": "DATASOURCE",
                "description": ds_desc_map.get(ds_nm) or f"BW DataSource {ds_nm}",
                "complexity_score": 1,
                "migration_path": "Path 1",
                "raw_metadata": {
                    "tech_name": ds_nm,
                    "object_type": "DATASOURCE",
                    "logsys": str(dr.get("LOGSYS", "")).strip(),
                    "applnm": applnm,
                    "infoarea": ia,
                    "delta": str(dr.get("DELTA", "")).strip(),
                    "fields": ds_fields,
                    "metadata_source": "SAPHANADB_DICT",
                },
            }
        )

    # 6. Process Chains from RSPCCHAIN + RSPCCHAINT
    pc_desc_map = {
        str(r.get("CHAIN_ID", "")).upper().strip(): str(r.get("TXTLG") or "").strip()
        for r in pct_rows
        if r.get("CHAIN_ID")
    }
    pc_steps_map: Dict[str, List[Dict[str, Any]]] = {}
    for pr in pc_rows:
        cid = str(pr.get("CHAIN_ID", "")).upper().strip()
        if not cid:
            continue
        pc_steps_map.setdefault(cid, []).append({
            "step_id": int(pr.get("LNR") or len(pc_steps_map.get(cid, [])) + 1),
            "task_type": str(pr.get("TYPE", "")).strip(),
            "task_name": str(pr.get("VARIANTE", "")).strip(),
        })
    for cid, steps in pc_steps_map.items():
        steps_sorted = sorted(steps, key=lambda x: x["step_id"])
        linked_targets = [
            dtp_target_map[s["task_name"].upper()]
            for s in steps_sorted
            if s["task_name"].upper() in dtp_target_map
        ]
        pc_ia = next((obj_infoarea_map[t] for t in linked_targets if t in obj_infoarea_map), "")
        objects.append(
            {
                "tech_name": cid,
                "object_type": "PROCESS_CHAIN",
                "description": pc_desc_map.get(cid) or f"Process Chain {cid}",
                "complexity_score": 2,
                "migration_path": "Path 7",
                "raw_metadata": {
                    "tech_name": cid,
                    "object_type": "PROCESS_CHAIN",
                    "infoarea": pc_ia,
                    "steps": steps_sorted,
                    "metadata_source": "SAPHANADB_DICT",
                },
            }
        )
        for tgt_obj in dict.fromkeys(linked_targets):
            dependencies.append((cid, tgt_obj, "ORCHESTRATES"))

    # 7. Referenced InfoObjects enrichment from RSDIOBJ / RSDIOBJT
    iobj_txt_map = {
        str(r.get("IOBJNM", "")).upper().strip(): str(r.get("TXTLG") or r.get("TXTSH") or "").strip()
        for r in iobjt_rows
        if r.get("IOBJNM") and (r.get("TXTLG") or r.get("TXTSH"))
    }
    iobj_catalog: Dict[str, Dict[str, Any]] = {}
    for ir in iobj_rows:
        ionm = str(ir.get("IOBJNM", "")).upper().strip()
        if not ionm:
            continue
        iobj_catalog[ionm] = {
            "tech_name": ionm,
            "io_type": str(ir.get("IOBJTP", "CHA")).strip(),
            "fieldnm": str(ir.get("FIELDNM", "")).strip(),
            "infoarea": str(ir.get("MTINFOAREA", "")).upper().strip(),
            "has_hierarchies": ionm in hier_iobjs,
            "description": iobj_txt_map.get(ionm, ionm),
        }

    return {
        "objects": objects,
        "dependencies": dependencies,
        "infoareas": infoareas_meta,
        "iobj_catalog": iobj_catalog,
    }


def generate_eclipse_hana_dump_sql(infoarea: str = "") -> str:
    """Return read-only SAPHANADB SQL queries for exporting BW 7.5 metadata from Eclipse HANA Console."""
    ia_clause = f" AND INFOAREA = '{re.sub(r'[^A-Z0-9_]', '', infoarea.upper())}'" if infoarea.strip() else ""
    return f"""-- SAP BW 7.5 (SAPHANADB) Strictly Read-Only Metadata Export Queries
-- Run in Eclipse SAP HANA SQL Console and export results as JSON/CSV inside a .zip package:

-- 1. CompositeProviders (Save as RSOHCPR.json / RSOHCPR.csv)
SELECT HCPRNM, OBJVERS, INFOAREA, STACKABLE, XML_MODEL_VERSION, XML_UI
FROM SAPHANADB.RSOHCPR
WHERE OBJVERS = 'A' AND HCPRNM LIKE 'Z%'{ia_clause};

-- 2. CompositeProvider Labels (Save as RSOHCPRT.json / RSOHCPRT.csv)
SELECT LANGU, HCPRNM, OBJVERS, COLNAME, DESCRIPTION
FROM SAPHANADB.RSOHCPRT
WHERE OBJVERS = 'A' AND LANGU = 'E' AND HCPRNM LIKE 'Z%';

-- 3. ADSO Definitions (Save as RSOADSO.json / RSOADSO.csv)
SELECT ADSONM, OBJVERS, INFOAREA, ACTIVATE_DATA, WRITE_CHANGELOG, CUBEDELTAONLY, DIRECT_UPDATE, XML_UI
FROM SAPHANADB.RSOADSO
WHERE OBJVERS = 'A' AND ADSONM LIKE 'Z%'{ia_clause};

-- 4. BEx Queries & Sheet Definitions (Save as RSRREPDIR.json, RSZELTDIR.json, RSZELTXREF.json, RSZELTTXT.json, RSZCALC.json, RSZSELECT.json, RSZRANGE.json)
SELECT COMPUID, OBJVERS, INFOCUBE, COMPID, COMPTYPE, AUTHOR
FROM SAPHANADB.RSRREPDIR
WHERE OBJVERS = 'A' AND COMPID LIKE 'Z%';

SELECT SELTUID, OBJVERS, TELTUID, LAYTP, POSN, INFOCUBE
FROM SAPHANADB.RSZELTXREF
WHERE OBJVERS = 'A' AND INFOCUBE IN (SELECT DISTINCT INFOCUBE FROM SAPHANADB.RSRREPDIR WHERE OBJVERS = 'A' AND COMPID LIKE 'Z%');

-- 5. Transformations (Save as RSTRAN.json, RSTRANRULE.json, RSTRANFIELD.json)
SELECT TRANID, OBJVERS, SOURCETYPE, SOURCENAME, TARGETTYPE, TARGETNAME, STARTROUTINE, ENDROUTINE, EXPERT
FROM SAPHANADB.RSTRAN
WHERE OBJVERS = 'A' AND (TARGETNAME LIKE 'Z%' OR SOURCENAME LIKE 'Z%');
"""
