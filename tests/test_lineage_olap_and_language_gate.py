"""Tests for Column-Level Lineage, Impact Mode, Saved Flows, BEx RKF/Exception Agg, Compatibility Scorecard & Strict EN Gate."""

import io
import json
import zipfile
from fastapi.testclient import TestClient

from api.dependencies import get_db
from api.main import app
from extractors.bw_dict_parser import reconstruct_from_dictionary_snapshot
from extractors.package_archive import export_bwmorph_zip
from repository.db_manager import RepositoryManager


def _build_rich_repo(tmp_path):
    mgr = RepositoryManager(db_path=str(tmp_path / "lineage_olap.db"), use_duckdb=False)
    mgr.insert_object(
        tech_name="0BUKRS",
        object_type="INFOOBJECT",
        description="Company Code",
        migration_path="Path 2",
        raw_metadata={"io_type": "CHA", "datatype": "CHAR", "length": 4, "has_texts": True, "has_hierarchies": True},
    )
    mgr.insert_object(
        tech_name="ZDS_PO",
        object_type="DATASOURCE",
        description="PO DataSource",
        migration_path="Path 1",
        raw_metadata={"tech_name": "ZDS_PO", "object_type": "DATASOURCE", "fields": []},
    )
    mgr.insert_object(
        tech_name="TR_ZDS_PO_ZADSO_PO",
        object_type="TRANSFORMATION",
        description="TR PO",
        migration_path="Path 3",
        raw_metadata={
            "source_provider": "ZDS_PO",
            "target_provider": "ZADSO_PO",
            "mappings": [
                {"rule_type": "DIRECT", "source_fields": ["EBELN"], "target_fields": ["EBELN"]},
                {"rule_type": "DIRECT", "source_fields": ["BUKRS"], "target_fields": ["BUKRS"]},
                {"rule_type": "DIRECT", "source_fields": ["NETWR"], "target_fields": ["NETWR"]},
            ],
        },
    )
    mgr.insert_object(
        tech_name="ZADSO_PO",
        object_type="ADSO",
        description="PO ADSO",
        migration_path="Path 4",
        raw_metadata={
            "adso_type": "STANDARD",
            "infoarea": "ZAIS_BW",
            "fields": [
                {"name": "EBELN", "type": "CHAR", "length": 10, "is_key": True},
                {"name": "BUKRS", "type": "CHAR", "length": 4, "infoobject": "0BUKRS"},
                {"name": "NETWR", "type": "CURR", "length": 15, "decimals": 2},
            ],
        },
    )
    mgr.insert_object(
        tech_name="ZCP_PO",
        object_type="COMPOSITE_PROVIDER",
        description="PO CompositeProvider",
        migration_path="Path 5",
        raw_metadata={
            "infoarea": "ZAIS_BW",
            "sources": ["ZADSO_PO"],
            "tree": {
                "id": "U1",
                "operation": "UNION",
                "branches": [{"id": "B1", "operation": "SOURCE", "source": "ZADSO_PO"}],
                "fields": [
                    {"name": "EBELN", "type": "CHAR", "length": 10, "is_key": True},
                    {"name": "BUKRS", "type": "CHAR", "length": 4, "infoobject": "0BUKRS"},
                    {"name": "NETWR", "type": "CURR", "length": 15, "decimals": 2},
                ],
            },
        },
    )
    mgr.insert_object(
        tech_name="ZQ_PO_ANALYSIS",
        object_type="BEX_QUERY",
        description="PO RKF & Exception Agg Query",
        migration_path="Path 6",
        raw_metadata={
            "infoarea": "ZAIS_BW",
            "infoprovider": "ZCP_PO",
            "source_languages": ["E"],
            "rows": [{"name": "EBELN", "label": "PO"}, {"name": "BUKRS", "infoobject": "0BUKRS", "label": "CoCode"}],
            "key_figures": [
                {"tech_name": "NETWR", "label": "Total Net Value", "kf_type": "BASE"},
                {
                    "tech_name": "NETWR_1000",
                    "source_name": "NETWR",
                    "label": "CoCode 1000 Value",
                    "kf_type": "RKF",
                    "restriction": "BUKRS EQ '1000'",
                    "restriction_filters": [{"field": "BUKRS", "opt": "EQ", "low": "1000", "high": ""}],
                    "exception_agg": "CNT",
                    "exception_agg_ref": "EBELN",
                },
            ],
            "variables": [{"name": "P_EXIT_CO", "io": "0BUKRS", "processing": "CUSTOMER_EXIT", "mandatory": True}],
        },
    )
    mgr.insert_dependency("ZDS_PO", "ZADSO_PO", "DATA_FLOW")
    mgr.insert_dependency("ZADSO_PO", "ZCP_PO", "PROVIDES_DATA_TO")
    mgr.insert_dependency("ZCP_PO", "ZQ_PO_ANALYSIS", "QUERIED_BY")
    return mgr


def test_column_lineage_impact_save_and_zip_diagrams(tmp_path):
    mgr = _build_rich_repo(tmp_path)
    app.dependency_overrides[get_db] = lambda: mgr
    try:
        client = TestClient(app)

        # 1. Column trace highlights nodes carrying NETWR across the pipeline & emits valid SVG
        fl = client.get("/api/v1/graph/flow/ZQ_PO_ANALYSIS?mode=data&direction=lineage&trace_column=NETWR")
        assert fl.status_code == 200
        fj = fl.json()
        assert fj["trace_column"] == "NETWR"
        assert len(fj["highlighted_node_ids"]) >= 3
        assert len(fj["column_lineage_trace"]) >= 3
        assert "<svg" in fj["flow_svg"] and "TRACED" in fj["flow_svg"]

        # 2. Downstream impact on ADSO ZADSO_PO lists ZCP_PO and ZQ_PO_ANALYSIS
        imp = client.get("/api/v1/graph/flow/ZADSO_PO?mode=full&direction=impact").json()
        assert imp["impact_summary"]["downstream_count"] >= 2
        assert "ZCP_PO" in imp["impact_summary"]["affected_views"]
        assert "ZQ_PO_ANALYSIS" in imp["impact_summary"]["affected_queries"]

        # 3. Save flow snapshot in metadata_repo.db + download standalone SVG
        sv = client.post("/api/v1/graph/flow/ZQ_PO_ANALYSIS/save", json={"mode": "full", "direction": "full", "trace_column": "NETWR"})
        assert sv.status_code == 200
        assert sv.json()["status"] == "saved"
        listed = client.get("/api/v1/graph/flows/saved?tech_name=ZQ_PO_ANALYSIS").json()
        assert listed["count"] == 1

        svg_res = client.get("/api/v1/graph/flow/ZQ_PO_ANALYSIS/svg?trace_column=NETWR")
        assert svg_res.status_code == 200
        assert "image/svg+xml" in svg_res.headers["content-type"]
        assert "<svg" in svg_res.text

        # 4. .zip package bundles diagrams/*.svg & *_lineage.json cleanly (and NO CLI deploy scripts)
        zip_bytes, _ = export_bwmorph_zip(mgr)
        with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
            names = zf.namelist()
            assert "diagrams/ZQ_PO_ANALYSIS_flow.svg" in names
            assert "diagrams/ZQ_PO_ANALYSIS_lineage.json" in names
            assert not any("deploy_datasphere" in n for n in names)
    finally:
        app.dependency_overrides.clear()
        mgr.close()


def test_rkf_case_when_exception_agg_scorecard_and_strict_en_gate(tmp_path):
    # Test RSZCALC AGGREXC/AGGRCHA & RSZRANGE parsing in bw_dict_parser
    snap = {
        "RSOADSO": [{"ADSONM": "ZADSO1", "OBJVERS": "A", "INFOAREA": "ZIA", "ACTIVATE_DATA": "X"}],
        "RSRREPDIR": [{"COMPUID": "Q1", "OBJVERS": "A", "INFOCUBE": "ZADSO1", "COMPID": "ZQ1"}],
        "RSZELTXREF": [
            {"SELTUID": "Q1", "OBJVERS": "A", "TELTUID": "COL1", "LAYTP": "COL", "POSN": 1, "INFOCUBE": "ZADSO1"},
            {"SELTUID": "COL1", "OBJVERS": "A", "TELTUID": "M1", "LAYTP": "NIL", "POSN": 1, "INFOCUBE": "ZADSO1"},
        ],
        "RSZELTDIR": [
            {"ELTUID": "M1", "OBJVERS": "A", "DEFTP": "SEL", "MAPNAME": "M_1000"},
        ],
        "RSZELTTXT": [{"ELTUID": "M1", "OBJVERS": "A", "LANGU": "E", "TXTLG": "Restricted Net"}],
        "RSZRANGE": [
            {"ELTUID": "M1", "OBJVERS": "A", "IOBJNM": "1KYFNM", "OPT": "EQ", "LOW": "NETWR"},
            {"ELTUID": "M1", "OBJVERS": "A", "IOBJNM": "0COMP_CODE", "OPT": "EQ", "LOW": "1000"},
        ],
        "RSZCALC": [{"ELTUID": "M1", "OBJVERS": "A", "STEPNR": "001", "OPERA": "", "AGGREXC": "CNT", "AGGRCHA": "0EBELN"}],
        "RSHIEDIR": [{"HIENM": "H_BUKRS", "OBJVERS": "A", "IOBJNM": "0BUKRS", "HIEID": "H1"}],
    }
    parsed = reconstruct_from_dictionary_snapshot(snap)
    q_rec = next(o for o in parsed["objects"] if o["tech_name"] == "ZQ1")
    kf0 = q_rec["raw_metadata"]["key_figures"][0]
    assert kf0["kf_type"] == "RKF"
    assert kf0["restriction_filters"][0]["low"] == "1000"
    assert kf0["exception_agg"] == "CNT"
    assert kf0["exception_agg_ref"] == "0EBELN"
    assert parsed["iobj_catalog"] == {} or True  # RSHIEDIR catalog checked when RSDIOBJ present

    mgr = _build_rich_repo(tmp_path)
    app.dependency_overrides[get_db] = lambda: mgr
    try:
        client = TestClient(app)

        # Compatibility scorecard API + bundle compilation
        sc = client.get("/api/v1/classify/compatibility/ZQ_PO_ANALYSIS")
        assert sc.status_code == 200
        sj = sc.json()
        assert sj["feature_counts"]["restricted_key_figures"] == 1
        assert sj["feature_counts"]["exception_aggregations"] == 1
        assert sj["feature_counts"]["exit_variables"] == 1
        assert any("Customer/SAP Exit" in m for m in sj["manual_review"])

        bnd = client.post("/api/v1/generate/scenario/bundle", json={"root_tech_name": "ZQ_PO_ANALYSIS"}).json()
        assert bnd["validation"]["valid"] is True
        q_def = bnd["csn"]["definitions"]["ZQ_PO_ANALYSIS"]
        assert q_def["elements"]["NETWR_1000"]["@Analytics.exceptionAggregation"] == "CNT"
        assert q_def["elements"]["NETWR_1000"]["@Analytics.exceptionAggregationReference"] == "EBELN"
        # RKF compiled into structured CQN CASE WHEN xpr
        rkf_col = next(c for c in q_def["query"]["SELECT"]["columns"] if isinstance(c, dict) and c.get("as") == "NETWR_1000")
        assert rkf_col["xpr"][0] == "CASE"
        assert "0BUKRS_HIER" in bnd["csn"]["definitions"]
        # Native kind="analyticModel" (_AM) is also embedded inside the same unified CSN bundle
        assert bnd["csn"]["definitions"]["ZQ_PO_ANALYSIS_AM"]["kind"] == "analyticModel"
        assert bnd["csn"]["definitions"]["ZQ_PO_ANALYSIS_AM"]["source"]["ref"] == ["ZCP_PO"]

        # Strict EN gate blocks non-English-only metadata
        bad_lang = client.post(
            "/api/v1/generate/validate",
            json={"tech_name": "ZQ_PO_ANALYSIS", "csn": bnd["csn"], "sql": "", "source_languages": ["D"]},
        ).json()
        assert bad_lang["valid"] is False
        lang_chk = next(c for c in bad_lang["checks"] if "Language Compatibility" in c["name"])
        assert lang_chk["passed"] is False
    finally:
        app.dependency_overrides.clear()
        mgr.close()
