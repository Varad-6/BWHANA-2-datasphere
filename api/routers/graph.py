"""T1 Dependency Graph & Wave Planner Router."""

from collections import deque
import html as html_lib
import threading
from typing import Any, Dict, List, Optional, Set, Tuple
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel

from api.dependencies import get_db
from generators.base_generator import BaseCSNGenerator
from generators.t7_adso import ADSODataMigrator
from generators.t8_composite_provider import CompositeProviderCompiler
from graph.t1_dependency_builder import DependencyGraphBuilder
from repository.db_manager import RepositoryManager

router = APIRouter(prefix="/graph", tags=["T1: Dependency Graph"])
_SCOPE_CACHE_LOCK = threading.Lock()
_SCOPE_CACHE: Dict[Tuple[int, str], Dict[str, Any]] = {}

_FLOW_KIND_PALETTE: Dict[str, Tuple[str, str, str]] = {
    "SOURCE_SYSTEM": ("#0F766E", "#CCFBF1", "SOURCE"),
    "DATASOURCE": ("#0369A1", "#E0F2FE", "RSDS"),
    "INFOSOURCE": ("#0284C7", "#E0F2FE", "TRCS"),
    "TRANSFORMATION": ("#B45309", "#FEF3C7", "TRFN"),
    "INFOOBJECT": ("#4338CA", "#E0E7FF", "IOBJ"),
    "ADSO": ("#1D4ED8", "#DBEAFE", "ADSO"),
    "JOIN": ("#7C3AED", "#EDE9FE", "JOIN"),
    "UNION": ("#6D28D9", "#EDE9FE", "UNION"),
    "PROJECTION": ("#5B21B6", "#EDE9FE", "PROJ"),
    "COMPOSITE_PROVIDER": ("#047857", "#D1FAE5", "#CUBE"),
    "BEX_QUERY": ("#9333EA", "#F3E8FF", "QUERY"),
    "PROCESS_CHAIN": ("#475569", "#F1F5F9", "CHAIN"),
}


def render_flow_svg(
    nodes: List[Dict[str, Any]],
    edges: List[Dict[str, str]],
    selected_id: Optional[str] = None,
    highlighted_node_ids: Optional[Set[str]] = None,
    highlighted_edges: Optional[Set[Tuple[str, str]]] = None,
    trace_column: str = "",
) -> str:
    """Build a standalone SAP Fiori SVG flow diagram with optional column-lineage highlighting."""
    if not nodes:
        return ""
    by_tier: Dict[int, List[Dict[str, Any]]] = {}
    for n in nodes:
        by_tier.setdefault(int(n.get("tier", 0)), []).append(n)

    max_tier = max(by_tier.keys()) if by_tier else 0
    total_tiers = max_tier + 1
    cols_per_row = total_tiers if total_tiers <= 4 else (total_tiers + 1) // 2

    card_w, card_h = 192, 72
    col_step, row_step = 260, 88
    pad_x, top_lane, band_gap, pad_bot = 46, 36, 56, 18

    bands: Dict[int, Dict[int, List[Dict[str, Any]]]] = {}
    for t, t_nodes in sorted(by_tier.items()):
        band_idx = 0 if t < cols_per_row else 1
        bands.setdefault(band_idx, {})[t] = t_nodes

    band_heights: Dict[int, int] = {}
    for b_idx, b_tiers in bands.items():
        b_rows = max((len(v) for v in b_tiers.values()), default=1)
        band_heights[b_idx] = b_rows * row_step - (row_step - card_h)

    band_y_start: Dict[int, int] = {0: top_lane}
    if 1 in bands:
        band_y_start[1] = top_lane + band_heights.get(0, card_h) + band_gap

    width = max(680, cols_per_row * col_step - (col_step - card_w) + pad_x * 2)
    last_band = max(bands.keys()) if bands else 0
    height = max(165, band_y_start[last_band] + band_heights.get(last_band, card_h) + pad_bot)

    positions: Dict[str, Tuple[int, int]] = {}
    node_band_col: Dict[str, Tuple[int, int]] = {}
    for b_idx, b_tiers in bands.items():
        by0 = band_y_start[b_idx]
        bh = band_heights[b_idx]
        for t, t_nodes in sorted(b_tiers.items()):
            col_in_band = t if b_idx == 0 else t - cols_per_row
            col_h = len(t_nodes) * row_step - (row_step - card_h)
            start_y = by0 + max(0, (bh - col_h) // 2)
            for idx, n in enumerate(t_nodes):
                positions[n["id"]] = (pad_x + col_in_band * col_step, start_y + idx * row_step)
                node_band_col[n["id"]] = (b_idx, col_in_band)

    hl_nodes = highlighted_node_ids or set()
    hl_edges = highlighted_edges or set()
    has_trace = bool(trace_column.strip() and hl_nodes)

    parts: List[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" preserveAspectRatio="xMidYMid meet" style="width:100%;max-width:900px;max-height:295px;height:auto;margin:0 auto;display:block;font-family:Segoe UI,system-ui,sans-serif;">',
        '<defs>'
        '<marker id="bwArrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6.0" markerHeight="6.0" orient="auto-start-reverse"><path d="M 0 1 L 10 5 L 0 9 z" fill="#0A6CFF"/></marker>'
        '<marker id="bwArrowTrace" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse"><path d="M 0 1 L 10 5 L 0 9 z" fill="#D97706"/></marker>',
    ]
    for idx, n in enumerate(nodes):
        x, y = positions[n["id"]]
        parts.append(f'<clipPath id="bwClip{idx}"><rect x="{x}" y="{y}" width="{card_w}" height="{card_h}" rx="9"/></clipPath>')
    parts.append("</defs>")

    valid_edges = [e for e in edges if e["from"] in positions and e["to"] in positions]
    out_groups: Dict[str, List[int]] = {}
    in_groups: Dict[str, List[int]] = {}
    for idx_e, e in enumerate(valid_edges):
        out_groups.setdefault(e["from"], []).append(idx_e)
        in_groups.setdefault(e["to"], []).append(idx_e)

    def _port_offset(grp: List[int], idx_e: int) -> float:
        return (grp.index(idx_e) - (len(grp) - 1) / 2.0) * 11.0 if len(grp) > 1 else 0.0

    occupied_rects: List[Tuple[float, float, float, float]] = [
        (float(px) - 4, float(py) - 4, float(px + card_w) + 4, float(py + card_h) + 4)
        for px, py in positions.values()
    ]
    label_specs: List[Tuple[float, float, float, str, str]] = []
    skip_lane_cnt: Dict[int, int] = {}
    cross_lane_cnt = 0

    for idx_e, e in enumerate(valid_edges):
        x1, y1 = positions[e["from"]]
        x2, y2 = positions[e["to"]]
        b1, c1 = node_band_col[e["from"]]
        b2, c2 = node_band_col[e["to"]]
        sx = x1 + card_w
        sy = y1 + card_h / 2.0 + _port_offset(out_groups[e["from"]], idx_e)
        tx = x2
        ty = y2 + card_h / 2.0 + _port_offset(in_groups[e["to"]], idx_e)

        is_edge_hl = has_trace and ((e["from"], e["to"]) in hl_edges or (e["from"] in hl_nodes and e["to"] in hl_nodes))
        e_col = "#D97706" if is_edge_hl else ("#CBD5E1" if has_trace else "#0A6CFF")
        e_w = "2.6" if is_edge_hl else ("1.3" if has_trace else "2.0")
        marker = "url(#bwArrowTrace)" if is_edge_hl else "url(#bwArrow)"
        pill_stroke = "#D97706" if is_edge_hl else "#96BDF2"

        if b1 == b2 and c2 == c1 + 1:
            cx = (sx + tx) / 2.0
            path_d = f"M {sx:.1f} {sy:.1f} C {cx:.1f} {sy:.1f}, {cx:.1f} {ty:.1f}, {tx:.1f} {ty:.1f}"
            lx, ly = cx, (sy + ty) / 2.0
        elif b1 == b2:
            lane = skip_lane_cnt.get(b1, 0)
            skip_lane_cnt[b1] = lane + 1
            detour_y = max(12.0, band_y_start[b1] - 15.0 - lane * 18.0)
            out_x, in_x = sx + 16.0, tx - 16.0
            path_d = (
                f"M {sx:.1f} {sy:.1f} C {out_x:.1f} {sy:.1f}, {out_x:.1f} {detour_y:.1f}, {(sx + tx) / 2.0:.1f} {detour_y:.1f} "
                f"S {in_x:.1f} {ty:.1f}, {tx:.1f} {ty:.1f}"
            )
            lx, ly = (sx + tx) / 2.0, detour_y
        else:
            mid_y = band_y_start[0] + band_heights[0] + band_gap / 2.0 + (cross_lane_cnt % 3 - 1) * 12.0
            cross_lane_cnt += 1
            out_x, in_x = sx + 12.0, tx - 12.0
            path_d = (
                f"M {sx:.1f} {sy:.1f} L {out_x:.1f} {sy:.1f} "
                f"C {out_x + 16:.1f} {sy:.1f}, {out_x + 16:.1f} {mid_y:.1f}, {out_x - 8:.1f} {mid_y:.1f} "
                f"L {in_x + 8:.1f} {mid_y:.1f} "
                f"C {in_x - 16:.1f} {mid_y:.1f}, {in_x - 16:.1f} {ty:.1f}, {in_x:.1f} {ty:.1f} "
                f"L {tx:.1f} {ty:.1f}"
            )
            lx, ly = width / 2.0 + (cross_lane_cnt % 3 - 1) * 68.0, mid_y

        parts.append(f'<path d="{path_d}" fill="none" stroke="{e_col}" stroke-width="{e_w}" marker-end="{marker}"/>')

        lbl = html_lib.escape(str(e.get("label", ""))[:16])
        if lbl:
            bw = max(44.0, len(lbl) * 5.8 + 10.0)
            bh = 15.5
            cand_ly = ly
            for step_y in (0.0, -16.0, 16.0, -32.0, 32.0):
                ty_c = ly + step_y
                rx1, ry1, rx2, ry2 = lx - bw / 2.0, ty_c - bh / 2.0, lx + bw / 2.0, ty_c + bh / 2.0
                if not any(not (rx2 < ox1 or rx1 > ox2 or ry2 < oy1 or ry1 > oy2) for ox1, oy1, ox2, oy2 in occupied_rects):
                    cand_ly = ty_c
                    break
            occupied_rects.append((lx - bw / 2.0 - 2, cand_ly - bh / 2.0 - 2, lx + bw / 2.0 + 2, cand_ly + bh / 2.0 + 2))
            label_specs.append((lx, cand_ly, bw, pill_stroke, lbl))

    for idx, n in enumerate(nodes):
        x, y = positions[n["id"]]
        kind = n.get("node_kind", "ADSO")
        accent, bg_tint, badge_txt = _FLOW_KIND_PALETTE.get(kind, ("#334155", "#F8FAFC", kind[:6]))
        is_sel = n["id"] == selected_id
        is_traced = n["id"] in hl_nodes
        border_col = "#D97706" if is_traced else ("#0066FF" if is_sel else "#96BDF2")
        border_w = "2.6" if (is_traced or is_sel) else "1.3"
        opacity = "0.48" if (has_trace and not is_traced and not is_sel) else "1.0"
        is_empty = bool((n.get("metadata") or {}).get("is_empty_shell"))
        dash_attr = ' stroke-dasharray="5,3"' if is_empty else ""

        full_lbl = html_lib.escape(str(n.get("label", "")))
        short_lbl = html_lib.escape(str(n.get("label", ""))[:21])
        sub_txt = html_lib.escape(str(n.get("subtitle", ""))[:27])
        f_count = len(n.get("fields") or [])
        right_pill = "TRACED" if is_traced else ("EMPTY SHELL" if is_empty else f"{f_count} cols")
        right_col = "#B45309" if (is_traced or is_empty) else accent

        parts.append(f'<g class="bw-flow-node" data-node-id="{full_lbl}" opacity="{opacity}">')
        parts.append(f'<title>{full_lbl} — {sub_txt}</title>')
        parts.append(f'<rect x="{x}" y="{y}" width="{card_w}" height="{card_h}" rx="9" fill="#FFFFFF" stroke="{border_col}" stroke-width="{border_w}"{dash_attr}/>')
        parts.append(f'<g clip-path="url(#bwClip{idx})"><rect x="{x}" y="{y}" width="{card_w}" height="5" fill="{border_col if is_traced else accent}"/></g>')
        parts.append(f'<rect x="{x + 9}" y="{y + 11}" width="58" height="16" rx="4" fill="{bg_tint}" stroke="{accent}" stroke-width="0.8"/>')
        parts.append(f'<text x="{x + 38}" y="{y + 22}" text-anchor="middle" font-size="9.2" font-weight="800" fill="{accent}">{badge_txt}</text>')
        parts.append(f'<text x="{x + card_w - 9}" y="{y + 22}" text-anchor="end" font-size="9.5" font-weight="700" fill="{right_col}">{right_pill}</text>')
        parts.append(f'<text x="{x + 9}" y="{y + 42.5}" font-size="12.5" font-weight="800" fill="#0B1F44">{short_lbl}</text>')
        parts.append(f'<text x="{x + 9}" y="{y + 58}" font-size="9.8" font-weight="500" fill="#475569">{sub_txt}</text>')
        if n.get("join_conditions"):
            jc = " & ".join(f"{c.get('left_field')}={c.get('right_field')}" for c in n["join_conditions"][:2])
            parts.append(f'<text x="{x + 9}" y="{y + 68.5}" font-size="8.8" font-weight="700" fill="#0F766E">ON {html_lib.escape(jc[:26])}</text>')
        parts.append("</g>")

    for lx, ly, bw, pill_stroke, lbl in label_specs:
        parts.append(f'<rect x="{lx - bw / 2.0:.1f}" y="{ly - 7.8:.1f}" width="{bw:.1f}" height="15.5" rx="4" fill="#FFFFFF" stroke="{pill_stroke}" stroke-width="1"/>')
        parts.append(f'<text x="{lx:.1f}" y="{ly + 3.2:.1f}" text-anchor="middle" font-size="9" font-weight="700" fill="#0B1F44">{lbl}</text>')

    parts.append("</svg>")
    return "".join(parts)


@router.get("/build")
def build_dependency_graph(db: RepositoryManager = Depends(get_db)) -> Dict[str, Any]:
    """Build NetworkX DiGraph, isolate cycles, and compute topological waves."""
    db.set_phase_status("T1", "RUNNING")
    try:
        builder = DependencyGraphBuilder(db)
        graph = builder.build_graph()
        cycles = builder.detect_cycles()
        waves = builder.get_topological_waves()

        summary = {
            "nodes_count": graph.number_of_nodes(),
            "edges_count": graph.number_of_edges(),
            "waves_count": len(waves),
            "cycles_detected": len(cycles),
            "severed_edges_count": len(builder.severed_edges),
        }
        db.set_phase_status("T1", "COMPLETED", summary=summary)
        return {
            "phase": "T1",
            "status": "completed",
            **summary,
            "waves": waves,
            "cycles": cycles,
            "severed_edges": [
                {"source": s, "target": t, "type": tp} for s, t, tp in builder.severed_edges
            ],
        }
    except Exception as exc:
        db.set_phase_status("T1", "ERROR", summary={"error": str(exc)})
        raise


@router.get("/waves")
def get_waves(db: RepositoryManager = Depends(get_db)) -> Dict[str, Any]:
    """Return ordered topological wave batches."""
    builder = DependencyGraphBuilder(db)
    builder.build_graph()
    waves = builder.get_topological_waves()
    return {"waves_count": len(waves), "waves": waves}


@router.get("/cycles")
def get_cycles(db: RepositoryManager = Depends(get_db)) -> Dict[str, Any]:
    """Return any strongly connected components / cycles detected."""
    builder = DependencyGraphBuilder(db)
    builder.build_graph()
    cycles = builder.detect_cycles()
    return {"cycles_count": len(cycles), "cycles": cycles}


@router.get("/dot")
def get_dot_graph(db: RepositoryManager = Depends(get_db)) -> Dict[str, str]:
    """Return Graphviz DOT representation of the dependency graph."""
    builder = DependencyGraphBuilder(db)
    builder.build_graph()
    return {"dot": builder.generate_dot_string()}


@router.get("/status")
def get_graph_status(db: RepositoryManager = Depends(get_db)) -> Dict[str, Any]:
    """Return persisted T1 phase status."""
    phase = db.get_phase_status("T1")
    return {"phase": "T1", "status": phase["status"].lower(), "summary": phase["summary"], "updated_at": phase["updated_at"]}


@router.get("/lineage/{tech_name}")
def get_object_lineage(
    tech_name: str,
    db: RepositoryManager = Depends(get_db),
) -> Dict[str, Any]:
    """Return upstream and downstream lineage, wave assignment, and cycle status for an object."""
    builder = DependencyGraphBuilder(db)
    graph = builder.build_graph()
    cycles = builder.detect_cycles()
    waves = builder.get_topological_waves()

    wave_id = None
    for w in waves:
        if tech_name in w["objects"]:
            wave_id = w["wave_id"]
            break

    if not graph.has_node(tech_name):
        return {
            "tech_name": tech_name,
            "wave_id": wave_id,
            "in_cycle": False,
            "upstream": [],
            "downstream": [],
        }

    upstream = [
        {"tech_name": u, "relationship": graph[u][tech_name].get("type", "DATA_FLOW")}
        for u in graph.predecessors(tech_name)
    ]
    downstream = [
        {"tech_name": v, "relationship": graph[tech_name][v].get("type", "DATA_FLOW")}
        for v in graph.successors(tech_name)
    ]
    in_cycle = any(tech_name in c for c in cycles)

    return {
        "tech_name": tech_name,
        "wave_id": wave_id,
        "in_cycle": in_cycle,
        "upstream": upstream,
        "downstream": downstream,
    }


@router.get("/scope/{tech_name}")
def resolve_top_down_scope(
    tech_name: str,
    db: RepositoryManager = Depends(get_db),
) -> Dict[str, Any]:
    """
    Top-Down Scope Resolver (Query -> Nested CompositeProviders -> ADSOs/Transformations -> InfoObjects).
    Walks downward via repository dependencies plus raw_metadata references (`infoprovider`, `sources`, `tree`),
    then returns Option B staged layers ordered cleanly from base tables up to views and queries.
    """
    all_objs_list = db.get_all_objects()
    all_objs = {o["tech_name"].upper(): o for o in all_objs_list}
    target_up = tech_name.upper().strip()
    if target_up not in all_objs:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail=f"Object '{tech_name}' not found in repository")

    cache_key = (getattr(db, "mutation_version", -1), target_up)
    if cache_key[0] >= 0:
        with _SCOPE_CACHE_LOCK:
            cached_res = _SCOPE_CACHE.get(cache_key)
            if cached_res is not None:
                return cached_res

    deps = db.get_all_dependencies()
    preds_by_target: Dict[str, List[str]] = {}
    for src, tgt, _ in deps:
        preds_by_target.setdefault(str(tgt).upper(), []).append(str(src).upper())

    trfn_by_target: Dict[str, List[str]] = {}
    for tr_up, tr_obj in all_objs.items():
        if tr_obj.get("object_type") == "TRANSFORMATION":
            trm = tr_obj.get("raw_metadata", {})
            tgt_p = str(trm.get("target_provider") or trm.get("target_obj") or "").upper()
            if tgt_p:
                trfn_by_target.setdefault(tgt_p, []).append(tr_up)

    def _collect_tree_sources(node: Any, out: List[str]) -> None:
        if not isinstance(node, dict):
            return
        op = str(node.get("operation", "")).upper()
        if op == "SOURCE":
            s = str(node.get("source", "")).upper().strip()
            if s:
                out.append(s)
        elif op == "JOIN":
            _collect_tree_sources(node.get("left"), out)
            _collect_tree_sources(node.get("right"), out)
        elif op == "UNION":
            for br in node.get("branches", []):
                _collect_tree_sources(br, out)
        elif isinstance(node.get("source"), dict):
            _collect_tree_sources(node.get("source"), out)
        elif isinstance(node.get("source"), str) and node.get("source"):
            out.append(str(node["source"]).upper().strip())

    io_lookup: set[str] = {k for k, v in all_objs.items() if v.get("object_type") == "INFOOBJECT"}

    def _match_io(raw_token: Any) -> List[str]:
        tok = str(raw_token or "").upper().strip()
        if not tok:
            return []
        hits: List[str] = []
        for cand in (tok, f"0{tok.lstrip('0')}"):
            if cand in io_lookup:
                hits.append(cand)
        return hits

    # BFS downward closure from target_up using O(1) deque
    visited: set[str] = set()
    ordered_discovery: List[str] = []
    queue: deque[str] = deque([target_up])
    while queue:
        cur = queue.popleft()
        if cur in visited or cur not in all_objs:
            continue
        visited.add(cur)
        ordered_discovery.append(cur)

        obj = all_objs[cur]
        meta = obj.get("raw_metadata", {})
        next_refs: List[str] = list(preds_by_target.get(cur, []))
        for k in ("infoprovider", "source_provider", "source_obj"):
            if meta.get(k):
                next_refs.append(str(meta[k]).upper().strip())
        for s in meta.get("sources", []):
            next_refs.append(str(s).upper().strip())
        if meta.get("tree"):
            _collect_tree_sources(meta["tree"], next_refs)
        for comp in meta.get("compounding", []):
            next_refs.extend(_match_io(comp))
        for attr in meta.get("attributes", []):
            next_refs.extend(_match_io(attr))
        for asc in meta.get("associations", []):
            if isinstance(asc, dict) and asc.get("target_io"):
                next_refs.extend(_match_io(asc["target_io"]))
        for fld in list(meta.get("fields", [])) + list(meta.get("datasource_schema", [])):
            if isinstance(fld, dict):
                if fld.get("infoobject"):
                    next_refs.extend(_match_io(fld["infoobject"]))
                if fld.get("name"):
                    next_refs.extend(_match_io(fld["name"]))
        # Collect InfoObjects referenced anywhere in BEx Query definitions
        for section_key in ("rows", "free_characteristics", "fixed_filters", "variables", "key_figures"):
            for item in meta.get(section_key, []) or []:
                if isinstance(item, dict):
                    for ik in ("infoobject", "iobjnm", "dimension", "source_name", "tech_name", "name"):
                        if item.get(ik):
                            next_refs.extend(_match_io(item[ik]))
                    restr = item.get("restriction")
                    if isinstance(restr, dict):
                        for rk in restr.keys():
                            next_refs.extend(_match_io(rk))
                else:
                    next_refs.extend(_match_io(item))
        next_refs.extend(trfn_by_target.get(cur, ()))
        for nxt in next_refs:
            if nxt in all_objs and nxt not in visited:
                queue.append(nxt)

    scoped_objs = [all_objs[n] for n in ordered_discovery]
    base_infoobjects = list(reversed([o for o in scoped_objs if o["object_type"] == "INFOOBJECT"]))
    base_datasources = list(reversed([o for o in scoped_objs if o["object_type"] == "DATASOURCE"]))
    base_infosources = list(reversed([o for o in scoped_objs if o["object_type"] == "INFOSOURCE"]))
    base_adsos = list(reversed([o for o in scoped_objs if o["object_type"] == "ADSO"]))
    transformations = list(reversed([o for o in scoped_objs if o["object_type"] == "TRANSFORMATION"]))
    views = [o for o in scoped_objs if o["object_type"] == "COMPOSITE_PROVIDER"]
    queries = [o for o in scoped_objs if o["object_type"] == "BEX_QUERY"]

    # Reverse views so deepest/leaf CompositeProviders compile before top CompositeProviders
    views_ordered = list(reversed(views))

    res = {
        "root_object": all_objs[target_up]["tech_name"],
        "root_type": all_objs[target_up]["object_type"],
        "total_in_scope": len(scoped_objs),
        "scope_names": [o["tech_name"] for o in scoped_objs],
        "stages": {
            "base_infoobjects": [o["tech_name"] for o in base_infoobjects],
            "base_datasources": [o["tech_name"] for o in base_datasources],
            "base_infosources": [o["tech_name"] for o in base_infosources],
            "base_adsos": [o["tech_name"] for o in base_adsos],
            "transformations": [o["tech_name"] for o in transformations],
            "views_ordered": [o["tech_name"] for o in views_ordered],
            "queries": [o["tech_name"] for o in queries],
        },
    }
    if cache_key[0] >= 0:
        with _SCOPE_CACHE_LOCK:
            if len(_SCOPE_CACHE) > 256:
                _SCOPE_CACHE.clear()
            _SCOPE_CACHE[cache_key] = res
    return res


def _classify_field_role(fname: str, bw_type: str, is_key: bool) -> str:
    if is_key:
        return "Key"
    bt = (bw_type or "").upper()
    if bt in ("CURR", "QUAN", "DEC", "FLTP", "cds.Decimal", "cds.Double"):
        return "Measure"
    if any(tok in fname.upper() for tok in BaseCSNGenerator.MEASURE_NAME_TOKENS) and bt in ("INT4", "INT2", "INT8", "cds.Integer"):
        return "Measure"
    return "Dimension"


def _extract_object_fields(
    db: RepositoryManager,
    base_gen: BaseCSNGenerator,
    adso_mig: ADSODataMigrator,
    obj: Optional[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Return normalized field specs (zero SIDs) with CDS type, key flag, and Option B mapping."""
    if not obj:
        return []
    tech = obj["tech_name"]
    otype = obj.get("object_type", "")
    meta = obj.get("raw_metadata", {})
    saved = db.get_object_mapping(tech) if hasattr(db, "get_object_mapping") else {}
    renames = {str(k).upper(): str(v) for k, v in ((saved or {}).get("column_renames") or {}).items() if k and v}
    excluded = {str(x).upper() for x in ((saved or {}).get("excluded_columns") or []) if x}
    for sf in ((saved or {}).get("fields") or []) + ((saved or {}).get("columns") or []):
        if isinstance(sf, dict):
            s_c = str(sf.get("source_name") or sf.get("source_field") or sf.get("name") or "").upper().strip()
            t_c = str(sf.get("target_column") or sf.get("name") or "").strip()
            if s_c:
                if sf.get("include") is False:
                    excluded.add(s_c)
                elif t_c and t_c.upper() != s_c:
                    renames[s_c] = t_c

    raw_fields: List[Dict[str, Any]] = []
    if otype == "ADSO":
        raw_fields = adso_mig._normalize_fields(meta)
    elif otype == "INFOOBJECT":
        pk = {
            "name": tech,
            "type": meta.get("datatype", "CHAR"),
            "length": int(meta.get("length", 10) or 10),
            "decimals": int(meta.get("decimals", 0) or 0),
            "is_key": True,
            "label": obj.get("description", tech),
        }
        raw_fields = [pk] + [
            f if isinstance(f, dict) else {"name": str(f), "type": "CHAR", "length": 30, "is_key": False}
            for f in (meta.get("fields") or [{"name": a, "type": "CHAR", "length": 30} for a in meta.get("attributes", [])])
        ]
    elif otype == "BEX_QUERY":
        for r in meta.get("rows") or meta.get("dimensions") or []:
            rn = r.get("name") if isinstance(r, dict) else str(r)
            rl = r.get("label", rn) if isinstance(r, dict) else rn
            raw_fields.append({"name": rn, "type": "CHAR", "length": 30, "is_key": True, "label": rl})
        for kf in meta.get("key_figures") or []:
            if isinstance(kf, dict):
                raw_fields.append({
                    "name": kf.get("tech_name", ""),
                    "type": "DEC",
                    "length": 17,
                    "decimals": 2,
                    "is_key": False,
                    "label": kf.get("label", kf.get("tech_name", "")),
                    "formula": kf.get("formula"),
                })
    else:
        for f in meta.get("fields", []):
            if isinstance(f, dict):
                raw_fields.append(f)

    out: List[Dict[str, Any]] = []
    seen: Set[str] = set()
    for f in raw_fields:
        fn = str(f.get("name", "")).strip()
        if not fn or fn.upper() in seen or BaseCSNGenerator.is_sid_field(fn):
            continue
        seen.add(fn.upper())
        f_up = fn.upper()
        bw_t = str(f.get("type", "CHAR"))
        length = int(f.get("length", 30) or 30)
        decimals = int(f.get("decimals", 0) or 0)
        is_key = bool(f.get("is_key", False))
        cds_info = base_gen.map_bw_datatype_to_csn(bw_t, length, decimals)
        tgt_col = renames.get(f_up, fn)
        out.append({
            "name": fn,
            "target_column": tgt_col,
            "bw_type": bw_t,
            "length": length,
            "decimals": decimals,
            "cds_type": cds_info.get("type", "cds.String"),
            "is_key": is_key,
            "role": _classify_field_role(fn, bw_t, is_key),
            "label": f.get("label", fn),
            "formula": f.get("formula"),
            "excluded_by_option_b": f_up in excluded,
        })
    return out


def _build_flow_diagram_payload(
    tech_name: str,
    db: RepositoryManager,
    mode: str = "full",
    direction: str = "full",
    trace_column: str = "",
) -> Dict[str, Any]:
    """Build interactive flow, column-level lineage, downstream impact summary, and SVG."""
    all_objs = {o["tech_name"].upper(): o for o in db.get_all_objects()}
    target_up = tech_name.upper().strip()
    root_obj = all_objs.get(target_up)
    if not root_obj:
        raise HTTPException(status_code=404, detail=f"Object '{tech_name}' not found in repository")

    base_gen = BaseCSNGenerator()
    adso_mig = ADSODataMigrator(db)
    hcpr_compiler = CompositeProviderCompiler(db)
    deps = db.get_all_dependencies()

    upstream_map: Dict[str, List[Tuple[str, str]]] = {}
    downstream_map: Dict[str, List[Tuple[str, str]]] = {}
    for src, tgt, dtype in deps:
        s_u, t_u = str(src).upper(), str(tgt).upper()
        upstream_map.setdefault(t_u, []).append((s_u, dtype))
        downstream_map.setdefault(s_u, []).append((t_u, dtype))

    # Index Transformation bridge objects by (source_provider, target_provider)
    trfn_by_pair: Dict[Tuple[str, str], str] = {}
    for oname, orec in all_objs.items():
        if orec.get("object_type") == "TRANSFORMATION":
            orm = orec.get("raw_metadata", {})
            sp = str(orm.get("source_provider") or orm.get("source_obj") or "").upper().strip()
            tp = str(orm.get("target_provider") or orm.get("target_obj") or "").upper().strip()
            if sp and tp:
                trfn_by_pair[(sp, tp)] = orec["tech_name"]

    nodes: Dict[str, Dict[str, Any]] = {}
    edges: List[Dict[str, str]] = []
    edge_keys: Set[Tuple[str, str, str]] = set()
    field_mappings: List[Dict[str, Any]] = []
    infoobjects_seen: Set[str] = set()

    def _add_edge(src_id: str, tgt_id: str, label: str) -> None:
        key = (src_id, tgt_id, label)
        if key not in edge_keys:
            edge_keys.add(key)
            edges.append({"from": src_id, "to": tgt_id, "label": label})

    def _add_flow_edge_with_trfn(up_up: str, down_up: str, rel_label: str) -> None:
        up_nid = _ensure_obj_node(up_up)
        dn_nid = _ensure_obj_node(down_up)
        if not up_nid or not dn_nid or up_nid == dn_nid:
            return
        tr_name = trfn_by_pair.get((up_up, down_up))
        if tr_name and tr_name.upper() != up_up and tr_name.upper() != down_up:
            tr_nid = _ensure_obj_node(tr_name.upper())
            if tr_nid:
                _add_edge(up_nid, tr_nid, "SOURCE")
                _add_edge(tr_nid, dn_nid, rel_label)
                return
        _add_edge(up_nid, dn_nid, rel_label)

    def _ensure_obj_node(obj_up: str) -> Optional[str]:
        obj = all_objs.get(obj_up)
        if not obj:
            nid = f"EXT:{obj_up}"
            if nid not in nodes:
                nodes[nid] = {
                    "id": nid,
                    "label": obj_up,
                    "subtitle": "External BW PartProvider",
                    "node_kind": "ADSO",
                    "tier": 0,
                    "object_ref": obj_up,
                    "fields": [],
                    "join_conditions": [],
                    "metadata": {"external": True},
                }
            return nid
        nid = f"OBJ:{obj['tech_name']}"
        if nid in nodes:
            return nid
        otype = obj.get("object_type", "UNKNOWN")
        meta = obj.get("raw_metadata", {})
        flds = _extract_object_fields(db, base_gen, adso_mig, obj)
        subtitle_map = {
            "DATASOURCE": "BW DataSource (RSDS)",
            "INFOOBJECT": f"InfoObject ({meta.get('io_type', 'CHA')})",
            "TRANSFORMATION": "Transformation (TRFN)",
            "ADSO": f"ADSO {meta.get('adso_type', 'STANDARD')} (*2 Active)",
            "COMPOSITE_PROVIDER": "CompositeProvider (#CUBE)",
            "BEX_QUERY": "BEx Query (Analytic Model)",
            "PROCESS_CHAIN": "Process Chain (Task Chain)",
        }
        is_empty_shell = (
            otype == "BEX_QUERY"
            and not (meta.get("rows") or meta.get("dimensions") or meta.get("free_characteristics") or meta.get("key_figures") or meta.get("variables"))
        )
        nodes[nid] = {
            "id": nid,
            "label": obj["tech_name"],
            "subtitle": subtitle_map.get(otype, otype),
            "node_kind": otype,
            "tier": 0,
            "object_ref": obj["tech_name"],
            "fields": flds,
            "join_conditions": [],
            "metadata": {
                "description": obj.get("description", obj["tech_name"]),
                "status": obj.get("status", "PENDING"),
                "physical_tables": meta.get("physical_tables", {}),
                "is_empty_shell": is_empty_shell,
                "infoprovider": meta.get("infoprovider", ""),
            },
        }
        for fl in flds:
            fn_u = fl["name"].upper()
            if fn_u in all_objs and all_objs[fn_u].get("object_type") == "INFOOBJECT":
                infoobjects_seen.add(all_objs[fn_u]["tech_name"])
            if otype == "INFOOBJECT":
                infoobjects_seen.add(obj["tech_name"])
        for asc in meta.get("associations", []):
            if isinstance(asc, dict) and asc.get("target_io"):
                infoobjects_seen.add(str(asc["target_io"]).upper())
        for rawf in meta.get("fields", []):
            if isinstance(rawf, dict) and rawf.get("infoobject"):
                infoobjects_seen.add(str(rawf["infoobject"]).upper())
        return nid

    def _walk_hcpr_tree(hcpr_obj: Dict[str, Any], node: Dict[str, Any], prefix: str = "") -> str:
        hcpr_name = hcpr_obj["tech_name"]
        meta = hcpr_obj.get("raw_metadata", {})
        op = str(node.get("operation", "PROJECTION")).upper()
        raw_id = node.get("id", f"{hcpr_name}_{op}")
        full_op_id = f"OP:{hcpr_name}:{prefix}{raw_id}"

        if op == "SOURCE":
            src_name = str(node.get("source", "")).strip()
            src_up = src_name.upper()
            src_obj = all_objs.get(src_up)
            if src_obj and src_obj.get("object_type") == "COMPOSITE_PROVIDER" and src_up != hcpr_name.upper():
                sub_meta = src_obj.get("raw_metadata", {})
                sub_tree = sub_meta.get("tree") or hcpr_compiler._build_tree_from_metadata(src_name, sub_meta)
                return _walk_hcpr_tree(src_obj, sub_tree, prefix=f"{src_up}__")
            src_nid = _ensure_obj_node(src_up)
            # Attach complete multi-hop upstream chain (SourceSystem -> RSDS -> TRFN -> InfoSource -> TRFN -> ADSO + Process Chain)
            up_queue = [(src_up, 0)]
            up_seen: Set[str] = {src_up}
            while up_queue:
                cur_u, d = up_queue.pop(0)
                if d >= 4:
                    continue
                for up_name, up_rel in upstream_map.get(cur_u, []):
                    _add_flow_edge_with_trfn(up_name, cur_u, up_rel)
                    if up_name not in up_seen:
                        up_seen.add(up_name)
                        up_queue.append((up_name, d + 1))
            return src_nid or f"EXT:{src_up}"

        op_fields: List[Dict[str, Any]] = []
        for f in node.get("fields") or []:
            if isinstance(f, dict) and f.get("name") and not BaseCSNGenerator.is_sid_field(f["name"]):
                bw_t = str(f.get("type", "CHAR"))
                cds_t = base_gen.map_bw_datatype_to_csn(bw_t, int(f.get("length", 30) or 30), int(f.get("decimals", 0) or 0)).get("type", "cds.String")
                is_k = bool(f.get("is_key", False))
                op_fields.append({
                    "name": f["name"],
                    "target_column": f.get("target_column") or f["name"],
                    "bw_type": bw_t,
                    "length": int(f.get("length", 30) or 30),
                    "cds_type": cds_t,
                    "is_key": is_k,
                    "role": _classify_field_role(f["name"], bw_t, is_k),
                    "source_alias": f.get("source_alias", ""),
                })

        if op == "JOIN":
            l_id = _walk_hcpr_tree(hcpr_obj, node["left"], prefix)
            r_id = _walk_hcpr_tree(hcpr_obj, node["right"], prefix)
            join_type = str(node.get("join_type", "LEFT OUTER")).upper()
            conds = [
                {
                    "left_field": str(c.get("left_field", c.get("field", ""))),
                    "right_field": str(c.get("right_field", c.get("field", ""))),
                }
                for c in (node.get("conditions") or [])
                if not BaseCSNGenerator.is_sid_field(str(c.get("left_field", c.get("field", ""))))
            ]
            nodes[full_op_id] = {
                "id": full_op_id,
                "label": raw_id,
                "subtitle": f"{join_type} JOIN ({len(conds)} key)",
                "node_kind": "JOIN",
                "tier": 0,
                "object_ref": hcpr_name,
                "fields": op_fields,
                "join_conditions": conds,
                "metadata": {"join_type": join_type},
            }
            _add_edge(l_id, full_op_id, "LEFT JOIN INPUT")
            _add_edge(r_id, full_op_id, "RIGHT JOIN INPUT")
        elif op == "UNION":
            br_ids = [_walk_hcpr_tree(hcpr_obj, b, prefix) for b in (node.get("branches") or [])]
            nodes[full_op_id] = {
                "id": full_op_id,
                "label": raw_id,
                "subtitle": f"UNION ALL ({len(br_ids)} branch)",
                "node_kind": "UNION",
                "tier": 0,
                "object_ref": hcpr_name,
                "fields": op_fields,
                "join_conditions": [],
                "metadata": {},
            }
            for idx, bid in enumerate(br_ids, start=1):
                _add_edge(bid, full_op_id, f"UNION #{idx}")
        else:
            src_val = node.get("source", "")
            if isinstance(src_val, dict):
                s_id = _walk_hcpr_tree(hcpr_obj, src_val, prefix)
            else:
                s_id = _walk_hcpr_tree(hcpr_obj, {"id": "SRC", "operation": "SOURCE", "source": src_val}, prefix)
            nodes[full_op_id] = {
                "id": full_op_id,
                "label": raw_id,
                "subtitle": "PROJECTION",
                "node_kind": "PROJECTION",
                "tier": 0,
                "object_ref": hcpr_name,
                "fields": op_fields,
                "join_conditions": [],
                "metadata": {"where": node.get("where", "")},
            }
            _add_edge(s_id, full_op_id, "PROJECT")

        # Record end-to-end field mappings for operator fields
        input_src_names = hcpr_compiler._gather_tree_sources(node)
        src_label = ", ".join(input_src_names) if input_src_names else hcpr_name
        for of in op_fields:
            field_mappings.append({
                "source_object": src_label,
                "source_field": of["name"],
                "operation": f"{op} ({raw_id})",
                "target_object": hcpr_name,
                "target_column": of["target_column"],
                "bw_type": f"{of['bw_type']}({of['length']})",
                "cds_type": of["cds_type"],
                "role": of["role"],
                "is_key": of["is_key"],
            })
        return full_op_id

    # Build flow centered cleanly around root_obj
    root_type = root_obj.get("object_type", "")
    focus_hcpr_obj: Optional[Dict[str, Any]] = None
    root_node_id = _ensure_obj_node(target_up)

    if root_type == "COMPOSITE_PROVIDER":
        focus_hcpr_obj = root_obj
    elif root_type == "BEX_QUERY":
        infoprov = str(root_obj.get("raw_metadata", {}).get("infoprovider") or "").upper().strip()
        if infoprov and infoprov in all_objs:
            prov_obj = all_objs[infoprov]
            if prov_obj.get("object_type") == "COMPOSITE_PROVIDER":
                focus_hcpr_obj = prov_obj
            else:
                prov_nid = _ensure_obj_node(infoprov)
                if prov_nid and root_node_id:
                    _add_edge(prov_nid, root_node_id, "QUERIED_BY")

    if focus_hcpr_obj:
        h_meta = focus_hcpr_obj.get("raw_metadata", {})
        h_tree = h_meta.get("tree") or hcpr_compiler._build_tree_from_metadata(focus_hcpr_obj["tech_name"], h_meta)
        top_op_id = _walk_hcpr_tree(focus_hcpr_obj, h_tree)
        hcpr_nid = _ensure_obj_node(focus_hcpr_obj["tech_name"].upper())
        if hcpr_nid and top_op_id != hcpr_nid:
            _add_edge(top_op_id, hcpr_nid, "#CUBE OUTPUT")
        # Connect downstream BEx Queries on this CompositeProvider
        for ds_name, ds_rel in downstream_map.get(focus_hcpr_obj["tech_name"].upper(), []):
            ds_obj = all_objs.get(ds_name)
            if ds_obj and ds_obj.get("object_type") == "BEX_QUERY":
                q_nid = _ensure_obj_node(ds_name)
                if hcpr_nid and q_nid:
                    _add_edge(hcpr_nid, q_nid, ds_rel)
        if root_type == "BEX_QUERY" and hcpr_nid and root_node_id:
            _add_edge(hcpr_nid, root_node_id, "QUERIED_BY")
    else:
        # Generic BFS upstream (4 hops) + downstream (5 hops) for ADSO, INFOOBJECT, TRANSFORMATION, DATASOURCE
        q_up = [(target_up, 0)]
        seen_up = {target_up}
        while q_up:
            cur, d = q_up.pop(0)
            if d >= 4:
                continue
            for s_u, rel in upstream_map.get(cur, []):
                _add_flow_edge_with_trfn(s_u, cur, rel)
                if s_u not in seen_up:
                    seen_up.add(s_u)
                    q_up.append((s_u, d + 1))

        q_dn = [(target_up, 0)]
        seen_dn = {target_up}
        while q_dn:
            cur, d = q_dn.pop(0)
            if d >= 5:
                continue
            for t_u, rel in downstream_map.get(cur, []):
                _add_flow_edge_with_trfn(cur, t_u, rel)
                if t_u not in seen_dn:
                    seen_dn.add(t_u)
                    q_dn.append((t_u, d + 1))

    # Build end-to-end field_mappings from repo transformations + node fields when empty
    for nid, n in nodes.items():
        if n["node_kind"] == "TRANSFORMATION" and n["object_ref"] in all_objs:
            t_meta = all_objs[n["object_ref"]].get("raw_metadata", {})
            t_src = t_meta.get("source_provider") or t_meta.get("source_obj") or ""
            t_tgt = t_meta.get("target_provider") or t_meta.get("target_obj") or ""
            for m in t_meta.get("field_mappings") or t_meta.get("mappings") or []:
                s_f = (m.get("source_fields") or [m.get("source", "")])[0]
                t_f = (m.get("target_fields") or [m.get("target", "")])[0]
                if BaseCSNGenerator.is_sid_field(str(s_f)) or BaseCSNGenerator.is_sid_field(str(t_f)):
                    continue
                field_mappings.append({
                    "source_object": t_src or n["object_ref"],
                    "source_field": s_f or "(constant)",
                    "operation": f"TRFN {m.get('rule') or m.get('rule_type') or 'DIRECT'}",
                    "target_object": t_tgt or n["object_ref"],
                    "target_column": t_f or s_f,
                    "bw_type": "MAPPED",
                    "cds_type": "cds.String",
                    "role": "Dimension",
                    "is_key": False,
                })

    if not field_mappings and root_node_id and root_node_id in nodes:
        for fl in nodes[root_node_id]["fields"]:
            field_mappings.append({
                "source_object": root_obj["tech_name"],
                "source_field": fl["name"],
                "operation": root_type,
                "target_object": root_obj["tech_name"],
                "target_column": fl["target_column"],
                "bw_type": f"{fl['bw_type']}({fl['length']})",
                "cds_type": fl["cds_type"],
                "role": fl["role"],
                "is_key": fl["is_key"],
            })

    # Compute impact summary & apply Datasphere-style mode/direction filtering
    rev_adj: Dict[str, List[str]] = {}
    fwd_adj: Dict[str, List[str]] = {}
    for e in edges:
        fwd_adj.setdefault(e["from"], []).append(e["to"])
        rev_adj.setdefault(e["to"], []).append(e["from"])

    def _reach(adj_map: Dict[str, List[str]], start_id: Optional[str]) -> Set[str]:
        if not start_id:
            return set()
        vis: Set[str] = {start_id}
        q = [start_id]
        while q:
            u = q.pop(0)
            for v in adj_map.get(u, []):
                if v not in vis:
                    vis.add(v)
                    q.append(v)
        return vis

    ancestors_ids = _reach(rev_adj, root_node_id)
    descendants_ids = _reach(fwd_adj, root_node_id)
    downstream_only = [
        nodes[nid] for nid in descendants_ids if nid != root_node_id and nid in nodes
    ]
    impact_summary = {
        "downstream_count": len(downstream_only),
        "affected_views": [n["label"] for n in downstream_only if n["node_kind"] == "COMPOSITE_PROVIDER"],
        "affected_queries": [n["label"] for n in downstream_only if n["node_kind"] == "BEX_QUERY"],
        "affected_objects": [n["label"] for n in downstream_only],
    }

    dir_clean = (direction or "full").strip().lower()
    mode_clean = (mode or "full").strip().lower()

    active_ids = set(nodes.keys())
    if dir_clean == "lineage" and ancestors_ids:
        active_ids &= ancestors_ids
    elif dir_clean == "impact" and descendants_ids:
        active_ids &= descendants_ids

    data_kinds = {"SOURCE_SYSTEM", "DATASOURCE", "INFOSOURCE", "TRANSFORMATION", "ADSO", "JOIN", "UNION", "PROJECTION", "COMPOSITE_PROVIDER", "BEX_QUERY"}
    dep_kinds = {"INFOOBJECT", "ADSO", "COMPOSITE_PROVIDER", "BEX_QUERY", "PROCESS_CHAIN"}
    if mode_clean == "data":
        active_ids = {nid for nid in active_ids if nodes[nid]["node_kind"] in data_kinds or nid == root_node_id}
    elif mode_clean == "dependency":
        active_ids = {nid for nid in active_ids if nodes[nid]["node_kind"] in dep_kinds or nid == root_node_id}

    filtered_nodes = {nid: dict(nodes[nid]) for nid in active_ids if nid in nodes}
    filtered_edges = [e for e in edges if e["from"] in filtered_nodes and e["to"] in filtered_nodes]

    # Compute left-to-right topological tiers cleanly over filtered subgraph
    indeg: Dict[str, int] = {nid: 0 for nid in filtered_nodes}
    adj: Dict[str, List[str]] = {nid: [] for nid in filtered_nodes}
    for e in filtered_edges:
        adj[e["from"]].append(e["to"])
        indeg[e["to"]] += 1

    tier_map: Dict[str, int] = {nid: 0 for nid in filtered_nodes}
    topo_q = [nid for nid, deg in indeg.items() if deg == 0]
    seen_topo: Set[str] = set()
    while topo_q:
        u = topo_q.pop(0)
        if u in seen_topo:
            continue
        seen_topo.add(u)
        for v in adj.get(u, []):
            tier_map[v] = max(tier_map[v], tier_map[u] + 1)
            indeg[v] -= 1
            if indeg[v] <= 0:
                topo_q.append(v)

    for nid, n in filtered_nodes.items():
        n["tier"] = tier_map.get(nid, 0)

    ordered_nodes = sorted(filtered_nodes.values(), key=lambda x: (x["tier"], x["label"]))

    # Available columns & Column-Level Lineage tracing
    avail_cols: Set[str] = set()
    for n in ordered_nodes:
        for fl in n.get("fields") or []:
            if fl.get("name"):
                avail_cols.add(str(fl["name"]).upper())
            if fl.get("target_column"):
                avail_cols.add(str(fl["target_column"]).upper())
    for fm in field_mappings:
        for fk in ("source_field", "target_column"):
            val = str(fm.get(fk, "")).upper().strip()
            if val and val != "(CONSTANT)":
                avail_cols.add(val)

    trace_up = (trace_column or "").upper().strip()
    highlighted_ids: Set[str] = set()
    highlighted_edge_pairs: Set[Tuple[str, str]] = set()
    column_lineage_trace: List[Dict[str, Any]] = []

    if trace_up:
        for n in ordered_nodes:
            matched_field: Optional[Dict[str, Any]] = None
            for fl in n.get("fields") or []:
                if str(fl.get("name", "")).upper() == trace_up or str(fl.get("target_column", "")).upper() == trace_up:
                    matched_field = fl
                    break
            if not matched_field and n["node_kind"] == "TRANSFORMATION" and n["object_ref"] in all_objs:
                tr_maps = all_objs[n["object_ref"]].get("raw_metadata", {}).get("mappings") or []
                for m in tr_maps:
                    s_list = [str(s).upper() for s in (m.get("source_fields") or [])]
                    t_list = [str(t).upper() for t in (m.get("target_fields") or [])]
                    if trace_up in s_list or trace_up in t_list:
                        matched_field = {"name": trace_up, "target_column": trace_up, "role": "Mapped", "cds_type": "TRFN", "is_key": False}
                        break
            if not matched_field:
                for jc in n.get("join_conditions") or []:
                    if str(jc.get("left_field", "")).upper() == trace_up or str(jc.get("right_field", "")).upper() == trace_up:
                        matched_field = {"name": trace_up, "target_column": trace_up, "role": "Join Key", "cds_type": "KEY", "is_key": True}
                        break
            if matched_field:
                highlighted_ids.add(n["id"])
                column_lineage_trace.append({
                    "tier": n["tier"],
                    "object": n["label"],
                    "node_kind": n["node_kind"],
                    "source_field": matched_field.get("name", trace_up),
                    "target_column": matched_field.get("target_column", trace_up),
                    "role": matched_field.get("role", "Dimension"),
                    "cds_type": matched_field.get("cds_type", ""),
                })
        for e in filtered_edges:
            if e["from"] in highlighted_ids and e["to"] in highlighted_ids:
                highlighted_edge_pairs.add((e["from"], e["to"]))

    flow_svg = render_flow_svg(
        ordered_nodes,
        filtered_edges,
        highlighted_node_ids=highlighted_ids,
        highlighted_edges=highlighted_edge_pairs,
        trace_column=trace_up,
    )

    return {
        "root_object": root_obj["tech_name"],
        "root_type": root_type,
        "description": root_obj.get("description", root_obj["tech_name"]),
        "migration_path": root_obj.get("migration_path", ""),
        "mode": mode_clean,
        "direction": dir_clean,
        "trace_column": trace_up,
        "nodes": ordered_nodes,
        "edges": filtered_edges,
        "field_mappings": field_mappings,
        "infoobjects_summary": sorted(infoobjects_seen),
        "available_columns": sorted(avail_cols),
        "highlighted_node_ids": sorted(highlighted_ids),
        "highlighted_edges": [{"from": a, "to": b} for a, b in sorted(highlighted_edge_pairs)],
        "column_lineage_trace": column_lineage_trace,
        "impact_summary": impact_summary,
        "flow_svg": flow_svg,
    }


@router.get("/flow/{tech_name}")
def get_interactive_flow_diagram(
    tech_name: str,
    mode: str = Query("full", description="full | dependency | data"),
    direction: str = Query("full", description="full | lineage | impact"),
    trace_column: str = Query("", description="Optional column name to trace end-to-end"),
    db: RepositoryManager = Depends(get_db),
) -> Dict[str, Any]:
    """
    Build a Calculation-View-style interactive DAG payload + complete End-to-End Table & Field Mapping Matrix
    with Datasphere-style Dependency vs. Data mode, Upstream Lineage vs. Downstream Impact analysis,
    and Column-Level Lineage tracing + standalone SVG export.
    """
    return _build_flow_diagram_payload(tech_name, db, mode=mode, direction=direction, trace_column=trace_column)


class SaveFlowRequest(BaseModel):
    mode: str = "full"
    direction: str = "full"
    trace_column: str = ""


@router.post("/flow/{tech_name}/save")
def save_flow_snapshot_endpoint(
    tech_name: str,
    req: SaveFlowRequest = SaveFlowRequest(),
    db: RepositoryManager = Depends(get_db),
) -> Dict[str, Any]:
    """Build and persist the current flow / lineage / impact graph & SVG in metadata_repo.db."""
    flow_payload = _build_flow_diagram_payload(
        tech_name=tech_name,
        db=db,
        mode=req.mode,
        direction=req.direction,
        trace_column=req.trace_column,
    )
    saved = db.save_flow_snapshot(
        tech_name=flow_payload["root_object"],
        mode=req.mode,
        direction=req.direction,
        trace_column=req.trace_column,
        flow_json=flow_payload,
        flow_svg=flow_payload.get("flow_svg", ""),
    )
    return {
        "status": "saved",
        "id": saved["id"],
        "tech_name": saved["tech_name"],
        "mode": saved["mode"],
        "direction": saved["direction"],
        "trace_column": saved["trace_column"],
        "updated_at": saved["updated_at"],
        "nodes_count": len(flow_payload.get("nodes", [])),
    }


@router.get("/flow/{tech_name}/svg")
def download_flow_svg(
    tech_name: str,
    mode: str = Query("full"),
    direction: str = Query("full"),
    trace_column: str = Query(""),
    db: RepositoryManager = Depends(get_db),
) -> Response:
    """Download standalone interactive SVG diagram for an object's lineage/impact flow."""
    flow_payload = _build_flow_diagram_payload(
        tech_name=tech_name,
        db=db,
        mode=mode,
        direction=direction,
        trace_column=trace_column,
    )
    svg_text = flow_payload.get("flow_svg", "")
    return Response(
        content=svg_text,
        media_type="image/svg+xml",
        headers={"Content-Disposition": f'attachment; filename="{flow_payload["root_object"]}_flow.svg"'},
    )


@router.get("/flows/saved")
def list_saved_flow_snapshots(
    tech_name: Optional[str] = Query(None),
    db: RepositoryManager = Depends(get_db),
) -> Dict[str, Any]:
    """List persisted flow/lineage/impact snapshots stored in metadata_repo.db."""
    items = db.list_saved_flows(tech_name=tech_name)
    return {"count": len(items), "items": items}
