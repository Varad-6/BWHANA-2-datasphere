"""T0 Live Scan Router (SAP S21 Read-Only Extraction & Genuine BWMT XML Import)."""

from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from pydantic import BaseModel

from api.config import Settings, get_settings
from api.dependencies import get_db
from api.sap.hana_bw_client import HANABWClient
from api.sap.keepalive import candidate_hosts, get_keepalive_manager
from api.sap.odata_client import SAPODataClient
from extractors.bw_dict_parser import generate_eclipse_hana_dump_sql
from extractors.bwmt_xml_parser import detect_and_parse_bwmt_xml
from extractors.package_archive import import_bwmorph_zip
from extractors.t0_bw_scanner import BWInventoryScanner
from repository.db_manager import RepositoryManager

router = APIRouter(prefix="/scan", tags=["T0: Scanner"])


class ImportBWMTXMLRequest(BaseModel):
    object_type: str = "AUTO"
    xml_content: str
    tech_name: str = ""
    description: str = ""


@router.get("/start")
def start_scan(
    mode: str = Query("live", pattern="^live$"),
    limit: int = Query(80, ge=5, le=200),
    include_standard: bool = Query(False),
    settings: Settings = Depends(get_settings),
    db: RepositoryManager = Depends(get_db),
) -> Dict[str, Any]:
    """Run T0 live SAP S21 inventory scan (strictly read-only HTTP GET) and persist phase state."""
    db.set_phase_status("T0", "RUNNING")
    scanner = BWInventoryScanner(db)
    try:
        client = SAPODataClient(settings)
        hana_client = HANABWClient(settings)
        counts = scanner.scan_live_s21(client, max_services=limit, hana_client=hana_client, include_standard=include_standard)

        summary = {
            "mode": mode,
            "counts": counts,
            "total_scanned": sum(counts.values()),
            "sap_sid": settings.sap_sid,
            "hana_used": hana_client.is_configured(),
        }
        db.set_phase_status("T0", "COMPLETED", summary=summary)
        return {"phase": "T0", "status": "completed", **summary}
    except Exception as exc:
        db.set_phase_status("T0", "ERROR", summary={"error": str(exc)})
        raise


@router.get("/status")
def get_scan_status(db: RepositoryManager = Depends(get_db)) -> Dict[str, Any]:
    """Return persisted T0 scan status and summary."""
    phase = db.get_phase_status("T0")
    stats = db.get_stats()
    return {
        "phase": "T0",
        "status": phase["status"].lower(),
        "summary": phase["summary"],
        "total_objects": stats["total_objects"],
        "updated_at": phase["updated_at"],
    }


@router.get("/objects")
def list_scanned_objects(
    page: int = Query(1, ge=1),
    limit: int = Query(50, ge=1, le=500),
    object_type: Optional[str] = None,
    db: RepositoryManager = Depends(get_db),
) -> Dict[str, Any]:
    """Return paginated list of scanned objects."""
    all_objs = db.get_all_objects()
    if object_type:
        all_objs = [o for o in all_objs if o["object_type"] == object_type.upper()]

    total = len(all_objs)
    start = (page - 1) * limit
    items: List[Dict[str, Any]] = all_objs[start : start + limit]
    return {"total": total, "page": page, "limit": limit, "items": items}


@router.get("/bwmt-status")
def check_bwmt_http_status(settings: Settings = Depends(get_settings)) -> Dict[str, Any]:
    """Probe S21 /sap/bw/modeling/repo/is/search in strict HTTP GET mode without mutation."""
    try:
        client = SAPODataClient(settings)
        resp = client.get(
            "/sap/bw/modeling/repo/is/search",
            params={"query": "*", "maxResults": 1},
            headers={"Accept": "application/xml, */*"},
            timeout=6,
        )
        return {
            "bwmt_http_active": resp.status_code == 200,
            "http_status": resp.status_code,
            "endpoint": "/sap/bw/modeling/repo/is/search",
        }
    except Exception as exc:
        return {"bwmt_http_active": False, "http_status": 0, "error": str(exc)}


@router.post("/import-bwmt-xml")
def import_bwmt_xml_definition(
    req: ImportBWMTXMLRequest,
    db: RepositoryManager = Depends(get_db),
) -> Dict[str, Any]:
    """Parse genuine Eclipse BWMT .hcpr / .ele XML into repository (zero mock data)."""
    if not req.xml_content or not req.xml_content.strip():
        raise HTTPException(status_code=400, detail="XML content cannot be empty.")

    try:
        parsed = detect_and_parse_bwmt_xml(
            req.xml_content,
            object_type=req.object_type,
            fallback_name=req.tech_name,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    tname = parsed["tech_name"]
    desc = req.description.strip() or parsed["description"]
    parsed["description"] = desc
    otype = parsed["object_type"]

    if otype == "COMPOSITE_PROVIDER":
        db.insert_object(
            tech_name=tname,
            object_type="COMPOSITE_PROVIDER",
            description=desc,
            complexity_score=3,
            migration_path="Path 5",
            raw_metadata=parsed,
        )
        for src in parsed.get("sources", []):
            db.insert_dependency(src, tname, "PROVIDES_DATA_TO")
    else:
        db.insert_object(
            tech_name=tname,
            object_type="BEX_QUERY",
            description=desc,
            complexity_score=3 if parsed.get("variables") else 2,
            migration_path="Path 6",
            raw_metadata=parsed,
        )
        if parsed.get("infoprovider"):
            db.insert_dependency(parsed["infoprovider"], tname, "QUERIED_BY")

    return {"status": "imported", "tech_name": tname, "object_type": otype, "metadata": parsed}


@router.get("/hana-status")
def check_hana_connection_status(settings: Settings = Depends(get_settings)) -> Dict[str, Any]:
    """Verify strictly SELECT-only SAP HANA DB (HDD) metadata channel status without exposing credentials."""
    return HANABWClient(settings).ping()


@router.get("/dump-helper-sql")
def get_eclipse_dump_helper_sql(infoarea: str = Query("")) -> Dict[str, str]:
    """Return copy-paste SAPHANADB read-only SELECT queries to dump any BW Package/InfoArea from Eclipse."""
    return {"infoarea": infoarea.upper().strip(), "sql": generate_eclipse_hana_dump_sql(infoarea)}


@router.post("/import-package")
async def import_portable_package(
    file: UploadFile = File(...),
    replace_existing: bool = Query(True),
    db: RepositoryManager = Depends(get_db),
) -> Dict[str, Any]:
    """Upload a portable .zip BW Morph package, Eclipse BWMT XML archive, or SAPHANADB JSON/CSV dump."""
    raw = await file.read()
    try:
        result = import_bwmorph_zip(raw, db, replace_existing=replace_existing)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    stats = db.get_stats()
    summary = {
        "mode": "package_import",
        "filename": file.filename or "package.zip",
        "source_kind": result["source_kind"],
        "counts": result["imported_counts"],
        "total_scanned": result["total_imported"],
    }
    db.set_phase_status("T0", "COMPLETED", summary=summary)
    return {"phase": "T0", "status": "completed", **result, "total_objects": stats["total_objects"]}


class KeepAliveToggleRequest(BaseModel):
    enabled: bool = True


@router.get("/connectivity-check")
def check_sap_connectivity(
    settings: Settings = Depends(get_settings),
    db: RepositoryManager = Depends(get_db),
) -> Dict[str, Any]:
    """Run non-sensitive port & read-only keep-alive diagnostic check across S21 HTTP + HANA."""
    from api.routers.health import _check_any_tcp, _check_tcp_reachable

    hosts = candidate_hosts(settings)
    http_ok = _check_any_tcp(hosts, settings.sap_http_port, timeout=0.8)
    hana_client = HANABWClient(settings)
    hana_port = int(settings.sap_hana_port or hana_client.candidate_ports()[0])
    hana_port_ok = _check_tcp_reachable(settings.sap_hana_host.strip(), hana_port, timeout=0.8) if hana_client.is_configured() else False
    stats = db.get_stats()
    return {
        "http_port_reachable": http_ok,
        "hana_port_reachable": hana_port_ok,
        "read_only": True,
        "cached_objects_count": stats.get("total_objects", 0),
        "keepalive": get_keepalive_manager().status(),
    }


@router.post("/keepalive/toggle")
def toggle_sap_keepalive(req: KeepAliveToggleRequest) -> Dict[str, Any]:
    """Enable or disable the strictly read-only HTTP GET / HANA SELECT 1 heartbeat."""
    return get_keepalive_manager().set_enabled(req.enabled)
