"""Health check router for BW Morph API."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import socket
import threading
import time
from typing import Dict, List, Tuple
from fastapi import APIRouter, Depends
from pydantic import BaseModel

from api.config import Settings, get_settings
from api.dependencies import get_db
from api.sap.keepalive import candidate_hosts, get_keepalive_manager
from repository.db_manager import RepositoryManager

router = APIRouter(tags=["Health"])
_HEALTH_PROBE_TTL_S = 10.0
_PROBE_LOCK = threading.Lock()
_PROBE_CACHE: Dict[str, Any] = {"ts": 0.0, "key": None, "sap_ok": False, "hana_ok": False}


class HealthResponse(BaseModel):
    """Schema for /api/v1/health response."""

    status: str
    service: str
    version: str
    db_connected: bool
    sap_host: str
    sap_sid: str
    sap_read_only: bool
    sap_reachable: bool
    hana_configured: bool = False
    hana_sid: str = ""
    hana_reachable: bool = False
    keepalive_enabled: bool = False
    timestamp: str


def _check_tcp_reachable(host: str, port: int, timeout: float = 0.8) -> bool:
    """Non-intrusive fast TCP port check to verify SAP host reachability."""
    if not host:
        return False
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def _check_any_tcp(hosts: List[str], port: int, timeout: float = 0.8) -> bool:
    """Check one or more hosts concurrently for the same port within <= timeout."""
    clean_hosts = [h for h in hosts if h]
    if not clean_hosts:
        return False
    if len(clean_hosts) == 1:
        return _check_tcp_reachable(clean_hosts[0], port, timeout=timeout)
    with ThreadPoolExecutor(max_workers=len(clean_hosts)) as pool:
        results = list(pool.map(lambda h: _check_tcp_reachable(h, port, timeout=timeout), clean_hosts))
    return any(results)


@router.get("/health", response_model=HealthResponse)
def health_check(
    bypass_cache: bool = False,
    settings: Settings = Depends(get_settings),
    db: RepositoryManager = Depends(get_db),
) -> HealthResponse:
    """Return API, database, and concurrent fast SAP S21 / HANA reachability status (cached TCP probe < 2ms)."""
    db_ok = False
    try:
        rows = db.query_all("SELECT 1")
        db_ok = bool(rows and rows[0][0] == 1)
    except Exception:
        db_ok = False

    sap_host = settings.sap_ashost.strip()
    hana_host = settings.sap_hana_host.strip()
    hana_cfg = bool(hana_host and settings.sap_hana_user.strip() and settings.sap_hana_password)
    hana_port = int(settings.sap_hana_port or (30000 + int(settings.sap_hana_instance or "10") * 100 + 15))

    probe_key = (sap_host, settings.sap_http_port, hana_host, hana_port, hana_cfg)
    now = time.monotonic()
    with _PROBE_LOCK:
        cache_hit = (
            not bypass_cache
            and _PROBE_CACHE["key"] == probe_key
            and (now - _PROBE_CACHE["ts"]) < _HEALTH_PROBE_TTL_S
        )
        sap_ok = bool(_PROBE_CACHE["sap_ok"])
        hana_ok = bool(_PROBE_CACHE["hana_ok"])

    if not cache_hit:
        with ThreadPoolExecutor(max_workers=2) as pool:
            f_sap = pool.submit(_check_tcp_reachable, sap_host, settings.sap_http_port, 0.4)
            f_hana = pool.submit(_check_tcp_reachable, hana_host, hana_port, 0.4) if hana_cfg else None
            sap_ok = bool(f_sap.result())
            hana_ok = bool(f_hana.result()) if f_hana is not None else False
        with _PROBE_LOCK:
            _PROBE_CACHE.update({"ts": time.monotonic(), "key": probe_key, "sap_ok": sap_ok, "hana_ok": hana_ok})

    keepalive_on = bool(get_keepalive_manager().status().get("enabled", False))

    return HealthResponse(
        status="ok" if db_ok else "degraded",
        service="BW Morph Migration Accelerator API",
        version="1.0.0",
        db_connected=db_ok,
        sap_host=settings.sap_ashost,
        sap_sid=settings.sap_sid,
        sap_read_only=settings.sap_read_only,
        sap_reachable=sap_ok,
        hana_configured=hana_cfg,
        hana_sid=settings.sap_hana_sid,
        hana_reachable=hana_ok,
        keepalive_enabled=keepalive_on,
        timestamp=datetime.now(timezone.utc).isoformat(),
    )
