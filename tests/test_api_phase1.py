"""Unit and integration tests for Phase 1 FastAPI Health & Config."""

import time
import pytest
from fastapi.testclient import TestClient
from api.main import app
from api.config import Settings
from api.sap.keepalive import SAPReadOnlyKeepAlive


def test_settings_enforces_read_only():
    with pytest.raises(ValueError, match="SAP_READ_ONLY"):
        Settings(sap_read_only=False)


def test_health_endpoint():
    client = TestClient(app)
    # Warm up DB singleton first, then assert warm /health call completes rapidly even offline
    client.get("/api/v1/health")
    t0 = time.perf_counter()
    resp = client.get("/api/v1/health")
    elapsed = time.perf_counter() - t0
    assert resp.status_code == 200
    assert elapsed < 1.5
    data = resp.json()
    assert data["status"] == "ok"
    assert data["db_connected"] is True
    assert data["sap_read_only"] is True
    assert data["sap_sid"] == "S21"
    assert data["sap_host"] == "192.168.1.55"
    assert "keepalive_enabled" in data


def test_connectivity_check_and_keepalive_read_only():
    client = TestClient(app)
    conn_resp = client.get("/api/v1/scan/connectivity-check")
    assert conn_resp.status_code == 200
    cdata = conn_resp.json()
    assert cdata["read_only"] is True
    assert "http_port_reachable" in cdata
    assert "hana_port_reachable" in cdata
    assert "cached_objects_count" in cdata

    ka = SAPReadOnlyKeepAlive()
    st = ka.status()
    assert st["read_only"] is True
    assert st["enabled"] is False
