"""
Strictly Read-Only SAP S21 / HANA Keep-Alive Heartbeat
When enabled by the user while connected over LAN/VPN, periodically sends light
non-mutating HTTP GET (via SAPODataClient) and SELECT 1 FROM DUMMY (via HANABWClient)
to prevent idle NAT/session drops. Never emits mutating calls or exposes credentials.
"""

from datetime import datetime, timezone
import socket
import threading
from typing import Any, Dict, List, Optional

from api.config import Settings, get_settings
from api.sap.hana_bw_client import HANABWClient
from api.sap.odata_client import SAPODataClient


def candidate_hosts(settings: Settings) -> List[str]:
    """Return ordered list of unique configured SAP hostnames/IPs."""
    hosts: List[str] = []
    for raw in [settings.sap_ashost] + (settings.sap_fallback_hosts or "").split(","):
        h = raw.strip()
        if h and h not in hosts:
            hosts.append(h)
    return hosts


def _tcp_open(host: str, port: int, timeout: float = 0.6) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


class SAPReadOnlyKeepAlive:
    """Thread-safe optional background read-only heartbeat manager."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._enabled = False
        self._last_ping_at: Optional[str] = None
        self._last_http_status: Optional[int] = None
        self._last_hana_ok: Optional[bool] = None
        self._last_error: Optional[str] = None

    def set_enabled(self, enabled: bool) -> Dict[str, Any]:
        with self._lock:
            self._enabled = bool(enabled)
            if self._enabled:
                self._start_locked()
            else:
                self._stop_locked()
        if self._enabled:
            self.ping_once()
        return self.status()

    def _start_locked(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, name="sap-readonly-keepalive", daemon=True)
        self._thread.start()

    def _stop_locked(self) -> None:
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.0)
        self._thread = None

    def stop(self) -> None:
        with self._lock:
            self._enabled = False
            self._stop_locked()

    def ping_once(self, settings: Optional[Settings] = None) -> Dict[str, Any]:
        """Run one non-mutating read-only ping if SAP ports are reachable."""
        cfg = settings or get_settings()
        hosts = candidate_hosts(cfg)
        http_status: Optional[int] = None
        hana_ok: Optional[bool] = None
        err_msg: Optional[str] = None

        http_host = next((h for h in hosts if _tcp_open(h, cfg.sap_http_port, timeout=0.6)), None)
        if http_host:
            try:
                client = SAPODataClient(cfg)
                resp = client.get("/sap/bc/adt/discovery", headers={"Accept": "application/xml"}, timeout=5)
                http_status = resp.status_code
            except Exception as exc:
                err_msg = str(exc)

        hana_client = HANABWClient(cfg)
        if hana_client.is_configured():
            hana_port = int(cfg.sap_hana_port or hana_client.candidate_ports()[0])
            if _tcp_open(cfg.sap_hana_host, hana_port, timeout=0.6):
                try:
                    rows = hana_client.execute_select("SELECT 1 FROM DUMMY")
                    hana_ok = bool(rows)
                except Exception as exc:
                    hana_ok = False
                    err_msg = err_msg or str(exc)
            else:
                hana_ok = False

        with self._lock:
            self._last_ping_at = datetime.now(timezone.utc).isoformat()
            self._last_http_status = http_status
            self._last_hana_ok = hana_ok
            self._last_error = err_msg
        return self.status()

    def _run_loop(self) -> None:
        interval = max(int(get_settings().sap_keepalive_interval_sec or 60), 15)
        while not self._stop_event.is_set():
            if self._enabled:
                self.ping_once()
            self._stop_event.wait(interval)

    def status(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "enabled": self._enabled,
                "interval_sec": max(int(get_settings().sap_keepalive_interval_sec or 60), 15),
                "last_ping_at": self._last_ping_at,
                "last_http_status": self._last_http_status,
                "last_hana_ok": self._last_hana_ok,
                "last_error": self._last_error,
                "read_only": True,
            }


_KEEPALIVE_SINGLETON = SAPReadOnlyKeepAlive()


def get_keepalive_manager() -> SAPReadOnlyKeepAlive:
    return _KEEPALIVE_SINGLETON
