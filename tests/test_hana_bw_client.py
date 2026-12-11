"""Unit tests for strictly SELECT-only SAP HANA BW client and health reporting."""

import pytest
from api.config import Settings, get_settings
from api.sap.hana_bw_client import HANABWClient


def test_hana_client_blocks_mutating_sql():
    settings = Settings(
        sap_read_only=True,
        sap_hana_host="192.168.1.55",
        sap_hana_instance="10",
        sap_hana_user="DINESH_S",
        sap_hana_password="dummy",
    )
    client = HANABWClient(settings)

    for bad_sql in (
        "",
        "INSERT INTO SAPHANADB.RSOHCPR VALUES ('X')",
        "UPDATE SAPHANADB.RSOHCPR SET ACTIVFL = 'X'",
        "DELETE FROM SAPHANADB.RSOHCPR",
        "DROP TABLE SAPHANADB.RSOHCPR",
        "ALTER TABLE SAPHANADB.RSOHCPR ADD (X INT)",
        "CALL SYS.SOME_PROC()",
        "SELECT 1; DROP TABLE X",
        "/* cmt */ GRANT SELECT ON X TO PUBLIC",
    ):
        with pytest.raises(RuntimeError, match="SAP_READ_ONLY"):
            client.assert_select_only(bad_sql)


def test_hana_client_rejects_non_metadata_tables():
    settings = Settings(
        sap_read_only=True,
        sap_hana_host="192.168.1.55",
        sap_hana_instance="10",
        sap_hana_user="DINESH_S",
        sap_hana_password="dummy",
    )
    client = HANABWClient(settings)
    with pytest.raises(RuntimeError, match="allowlist"):
        client.select_metadata_table("/BIC/AZBW_POIT2")
    with pytest.raises(RuntimeError, match="allowlist"):
        client.select_metadata_table("EKKO")


def test_hana_candidate_ports_and_settings_instance_10():
    settings = Settings(
        sap_hana_host="192.168.1.55",
        sap_hana_instance="10",
        sap_hana_port=0,
        sap_hana_user="DINESH_S",
        sap_hana_password="dummy",
    )
    client = HANABWClient(settings)
    assert client.candidate_ports() == [31015, 31013]

    get_settings.cache_clear()
    live_settings = get_settings()
    assert live_settings.sap_read_only is True
    assert live_settings.sap_hana_sid == "HDD"
    assert live_settings.sap_hana_schema == "SAPHANADB"
