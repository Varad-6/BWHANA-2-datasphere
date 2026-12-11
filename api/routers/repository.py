"""Shared Metadata Repository Read API Router."""

from collections import deque
import threading
from typing import Any, Dict, List, Optional, Tuple
from fastapi import APIRouter, Depends, HTTPException, Query

from api.dependencies import get_db
from repository.db_manager import RepositoryManager

router = APIRouter(prefix="/repository", tags=["Repository"])
_EXPLORER_CACHE_LOCK = threading.Lock()
_EXPLORER_CACHE: Dict[Tuple[int, bool], Dict[str, Any]] = {}


@router.get("/objects")
def get_repository_objects(
    page: int = Query(1, ge=1),
    limit: int = Query(50, ge=1, le=500),
    migration_path: Optional[str] = None,
    object_type: Optional[str] = None,
    status: Optional[str] = None,
    db: RepositoryManager = Depends(get_db),
) -> Dict[str, Any]:
    """Return filtered and paginated objects from metadata_repo.db."""
    objs = db.get_all_objects()
    if migration_path:
        objs = [o for o in objs if o["migration_path"] == migration_path]
    if object_type:
        objs = [o for o in objs if o["object_type"] == object_type.upper()]
    if status:
        objs = [o for o in objs if o["status"] == status.upper()]

    total = len(objs)
    start = (page - 1) * limit
    items: List[Dict[str, Any]] = objs[start : start + limit]
    return {"total": total, "page": page, "limit": limit, "items": items}


@router.get("/stats")
def get_repository_stats(db: RepositoryManager = Depends(get_db)) -> Dict[str, Any]:
    """Return aggregated repository counts and complexity stats."""
    return db.get_stats()


@router.get("/object/{tech_name}")
def get_repository_object(
    tech_name: str,
    db: RepositoryManager = Depends(get_db),
) -> Dict[str, Any]:
    """Return full metadata for a single technical object."""
    obj = db.get_object(tech_name)
    if not obj:
        raise HTTPException(status_code=404, detail=f"Object '{tech_name}' not found")
    return obj


@router.get("/phases")
def get_all_phases(db: RepositoryManager = Depends(get_db)) -> Dict[str, Any]:
    """Return completion state for all wizard phases (T0, T2, T1, T5-T7)."""
    statuses = db.get_all_phase_statuses()
    ordered_ids = ["T0", "T2", "T1", "T5", "T6", "T7"]
    phases = []
    for pid in ordered_ids:
        entry = statuses.get(pid, {"phase_id": pid, "status": "PENDING", "summary": {}, "updated_at": None})
        phases.append(entry)
    return {"phases": phases}


@router.get("/mapped-config/{tech_name}")
def get_mapped_config(tech_name: str, db: RepositoryManager = Depends(get_db)) -> Dict[str, Any]:
    """Return persisted Option B mapped_config overrides for a technical object."""
    obj = db.get_object(tech_name)
    if not obj:
        raise HTTPException(status_code=404, detail=f"Object '{tech_name}' not found")
    return {"tech_name": tech_name, "mapped_config": db.get_object_mapping(tech_name)}


@router.post("/mapped-config/{tech_name}")
def save_mapped_config(
    tech_name: str,
    payload: Dict[str, Any],
    db: RepositoryManager = Depends(get_db),
) -> Dict[str, Any]:
    """Persist Option B column renames, exclusions, labels, or overrides in metadata_repo.db."""
    obj = db.get_object(tech_name)
    if not obj:
        raise HTTPException(status_code=404, detail=f"Object '{tech_name}' not found")
    db.save_object_mapping(tech_name, payload)
    return {"status": "saved", "tech_name": tech_name, "mapped_config": db.get_object_mapping(tech_name)}


@router.get("/explorer-tree")
def get_bw_explorer_tree(
    include_standard: bool = Query(False),
    db: RepositoryManager = Depends(get_db),
) -> Dict[str, Any]:
    """
    Return SAP BW Modeling Tools hierarchy grouped by InfoArea:
    InfoArea -> End-to-End Scenarios (Rooted at BEx Query / CompositeProvider) & Typed Objects
    (DataSources, InfoSources, Transformations, ADSOs, CompositeProviders, BEx Queries, Process Chains),
    plus referenced 0* InfoObjects. Excludes 2C* S/4HANA standard queries unless include_standard=True.
    """
    cache_key = (getattr(db, "mutation_version", -1), bool(include_standard))
    if cache_key[0] >= 0:
        with _EXPLORER_CACHE_LOCK:
            hit = _EXPLORER_CACHE.get(cache_key)
            if hit is not None:
                return hit

    all_objs = db.get_all_objects()
    objs_by_name = {o["tech_name"].upper(): o for o in all_objs}
    deps = db.get_all_dependencies()

    # Build O(N) downward adjacency and Transformation lookup indexes (eliminates inner O(N^2) scans)
    preds_map: Dict[str, List[str]] = {}
    for src, tgt, _ in deps:
        preds_map.setdefault(str(tgt).upper(), []).append(str(src).upper())

    trfn_by_target: Dict[str, List[str]] = {}
    trfn_by_source: Dict[str, List[Dict[str, Any]]] = {}
    for o in all_objs:
        if o.get("object_type") == "TRANSFORMATION":
            orm = o.get("raw_metadata", {})
            tgt_p = str(orm.get("target_provider", "")).upper()
            src_p = str(orm.get("source_provider", "")).upper()
            if tgt_p:
                trfn_by_target.setdefault(tgt_p, []).append(o["tech_name"].upper())
            if src_p:
                trfn_by_source.setdefault(src_p, []).append(orm)

    def _trace_chain(start_name: str) -> List[str]:
        visited: set[str] = set()
        chain: List[str] = []
        queue = deque([start_name.upper()])
        while queue:
            cur = queue.popleft()
            if cur in visited or cur not in objs_by_name:
                continue
            visited.add(cur)
            chain.append(objs_by_name[cur]["tech_name"])
            o = objs_by_name[cur]
            rm = o.get("raw_metadata", {})
            next_cands = list(preds_map.get(cur, []))
            if rm.get("infoprovider"):
                next_cands.append(str(rm["infoprovider"]).upper())
            for s in rm.get("sources", []):
                next_cands.append(str(s).upper())
            next_cands.extend(trfn_by_target.get(cur, ()))
            for nx in next_cands:
                if nx in objs_by_name and nx not in visited:
                    queue.append(nx)
        return chain

    # Group objects by InfoArea (inheriting from InfoProvider if blank)
    def _resolve_infoarea(obj: Dict[str, Any]) -> Tuple[str, str]:
        otype = obj.get("object_type", "")
        tech = obj["tech_name"].upper()
        rm = obj.get("raw_metadata", {})
        if otype == "INFOOBJECT":
            return ("SHARED_INFOOBJECTS", "Shared InfoObjects & Dimensions")
        if otype == "SOURCE_SYSTEM":
            return ("SOURCE_SYSTEMS", "SAP Source Systems")
        ia = str(rm.get("infoarea") or "").upper().strip()
        ia_lbl = str(rm.get("infoarea_label") or "").strip()
        if not ia and rm.get("infoprovider"):
            prov = objs_by_name.get(str(rm["infoprovider"]).upper())
            if prov:
                ia = str(prov.get("raw_metadata", {}).get("infoarea") or "").upper().strip()
                ia_lbl = str(prov.get("raw_metadata", {}).get("infoarea_label") or ia_lbl).strip()
        if not ia and tech.startswith("2C"):
            return ("S4_STANDARD", "S/4HANA Standard Embedded CDS Queries (2C*)")
        if not ia and otype == "DATASOURCE":
            appl = str(rm.get("applnm") or "").upper().strip()
            if appl and appl != "NODESNOTCONNECTED":
                return (appl, f"DataSource Component {appl}")
            # Inherit from downstream Transformation if placed in an InfoArea
            for orm in trfn_by_source.get(tech, ()):
                tgt_ia = str(orm.get("infoarea") or "").upper().strip()
                if tgt_ia:
                    return (tgt_ia, tgt_ia)
        if not ia:
            return ("UNASSIGNED_BW", "Unassigned BW Modeling Objects")
        return (ia, ia_lbl or ia)

    area_buckets: Dict[str, Dict[str, Any]] = {}
    referenced_iobjs: set[str] = set()
    standard_filtered_count = 0

    for o in all_objs:
        otype = o.get("object_type", "")
        tech = o["tech_name"]
        rm = o.get("raw_metadata", {})
        is_std_q = otype == "BEX_QUERY" and (bool(rm.get("is_standard_s4")) or tech.upper().startswith("2C"))
        if is_std_q and not include_standard:
            standard_filtered_count += 1
            continue

        # Collect InfoObjects actually referenced by custom flows
        if otype in ("ADSO", "COMPOSITE_PROVIDER", "BEX_QUERY", "DATASOURCE"):
            for asc in rm.get("associations", []):
                if isinstance(asc, dict) and asc.get("target_io"):
                    referenced_iobjs.add(str(asc["target_io"]).upper())
            for fld in rm.get("fields", []):
                if isinstance(fld, dict) and fld.get("infoobject"):
                    referenced_iobjs.add(str(fld["infoobject"]).upper())

        ia_code, ia_label = _resolve_infoarea(o)
        if ia_code not in area_buckets:
            area_buckets[ia_code] = {
                "infoarea": ia_code,
                "label": ia_label,
                "objects": [],
                "objects_by_type": {},
                "scenarios": [],
            }
        bucket = area_buckets[ia_code]
        if ia_label and ia_label != ia_code and bucket["label"] == ia_code:
            bucket["label"] = ia_label
        bucket["objects"].append({
            "tech_name": tech,
            "object_type": otype,
            "description": o.get("description", tech),
            "status": o.get("status", "PENDING"),
            "complexity_score": o.get("complexity_score", 1),
            "migration_path": o.get("migration_path", ""),
            "is_empty_shell": bool(
                otype == "BEX_QUERY"
                and not (rm.get("rows") or rm.get("dimensions") or rm.get("free_characteristics") or rm.get("key_figures") or rm.get("variables"))
            ),
            "infoprovider": rm.get("infoprovider", ""),
        })
        bucket["objects_by_type"].setdefault(otype, []).append(tech)

    # Build top-down Scenarios per InfoArea (prioritizing BEx Queries, then CPs without queries, then ADSOs)
    for ia_code, bucket in area_buckets.items():
        if ia_code in ("SHARED_INFOOBJECTS", "SOURCE_SYSTEMS"):
            continue
        covered_in_scenarios: set[str] = set()
        # 1) BEx Queries as top Scenario roots
        for item in bucket["objects"]:
            if item["object_type"] == "BEX_QUERY":
                chain = _trace_chain(item["tech_name"])
                covered_in_scenarios.update(c.upper() for c in chain)
                bucket["scenarios"].append({
                    "scenario_id": item["tech_name"],
                    "root_object": item["tech_name"],
                    "root_type": "BEX_QUERY",
                    "label": item["description"],
                    "infoprovider": item.get("infoprovider", ""),
                    "is_empty_shell": item["is_empty_shell"],
                    "chain_objects": chain,
                    "chain_count": len(chain),
                })
        # 2) CompositeProviders not yet covered as root Scenarios
        for item in bucket["objects"]:
            if item["object_type"] == "COMPOSITE_PROVIDER" and item["tech_name"].upper() not in covered_in_scenarios:
                chain = _trace_chain(item["tech_name"])
                covered_in_scenarios.update(c.upper() for c in chain)
                bucket["scenarios"].append({
                    "scenario_id": item["tech_name"],
                    "root_object": item["tech_name"],
                    "root_type": "COMPOSITE_PROVIDER",
                    "label": item["description"],
                    "infoprovider": "",
                    "is_empty_shell": False,
                    "chain_objects": chain,
                    "chain_count": len(chain),
                })
        # 3) Remaining ADSOs / DataSources not yet covered
        for item in bucket["objects"]:
            if item["object_type"] in ("ADSO", "DATASOURCE") and item["tech_name"].upper() not in covered_in_scenarios:
                chain = _trace_chain(item["tech_name"])
                covered_in_scenarios.update(c.upper() for c in chain)
                bucket["scenarios"].append({
                    "scenario_id": item["tech_name"],
                    "root_object": item["tech_name"],
                    "root_type": item["object_type"],
                    "label": item["description"],
                    "infoprovider": "",
                    "is_empty_shell": False,
                    "chain_objects": chain,
                    "chain_count": len(chain),
                })

    # Order InfoAreas: Business custom areas first, then SD/Other, then Shared InfoObjects
    priority_order = {"ZAIS_BW": 0, "ZSAM_MM_PR": 1, "ZSAM_SO_IA": 2, "ZSAM_SD": 3}
    ordered_areas = sorted(
        area_buckets.values(),
        key=lambda b: (
            2 if b["infoarea"] in ("SHARED_INFOOBJECTS", "SOURCE_SYSTEMS", "S4_STANDARD") else 0,
            priority_order.get(b["infoarea"], 9),
            b["infoarea"],
        ),
    )

    ref_io_objs = [
        o["tech_name"]
        for o in all_objs
        if o["object_type"] == "INFOOBJECT" and (o["tech_name"].upper() in referenced_iobjs or not o["tech_name"].startswith("0"))
    ]

    flat_catalog: List[Dict[str, Any]] = []
    type_priority = {
        "BEX_QUERY": 0,
        "COMPOSITE_PROVIDER": 1,
        "ADSO": 2,
        "DATASOURCE": 3,
        "INFOSOURCE": 4,
        "TRANSFORMATION": 5,
        "INFOOBJECT": 6,
        "PROCESS_CHAIN": 7,
        "SOURCE_SYSTEM": 8,
    }
    for bucket in ordered_areas:
        ia_code = bucket["infoarea"]
        ia_lbl = bucket["label"]
        for item in bucket["objects"]:
            flat_catalog.append({
                **item,
                "infoarea": ia_code,
                "infoarea_label": ia_lbl,
            })
    flat_catalog.sort(key=lambda x: (type_priority.get(x["object_type"], 9), x["tech_name"]))

    result = {
        "include_standard": include_standard,
        "standard_queries_hidden": standard_filtered_count,
        "total_infoareas": len(ordered_areas),
        "total_objects": len(flat_catalog),
        "referenced_infoobjects": sorted(ref_io_objs),
        "all_objects": flat_catalog,
        "infoareas": ordered_areas,
    }
    if cache_key[0] >= 0:
        with _EXPLORER_CACHE_LOCK:
            _EXPLORER_CACHE.clear()
            _EXPLORER_CACHE[cache_key] = result
    return result
