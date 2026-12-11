"""Unit & API Tests for Datasphere CSN v2.0 CQN AST, AnalyticModel, Zero-WITH Pure SQL, and /graph/flow/{tech_name}."""

import pytest
from fastapi.testclient import TestClient

from api.dependencies import get_db
from api.main import app
from generators.t8_composite_provider import CompositeProviderCompiler
from generators.t9_analytic_model import AnalyticModelMigrator
from repository.db_manager import RepositoryManager


@pytest.fixture
def flow_repo(tmp_path):
    mgr = RepositoryManager(db_path=str(tmp_path / "test_csn_v2.db"), use_duckdb=False)
    mgr.insert_object(
        tech_name="ZSAM_SO01",
        object_type="ADSO",
        description="Sales Order ADSO",
        migration_path="Path 4",
        raw_metadata={
            "tech_name": "ZSAM_SO01",
            "adso_type": "STANDARD",
            "physical_tables": {"inbound": "/BIC/AZSAM_SO011", "active": "/BIC/AZSAM_SO012", "changelog": "/BIC/AZSAM_SO013"},
            "fields": [
                {"name": "VBELN", "type": "CHAR", "length": 10, "decimals": 0, "is_key": True, "label": "Sales Document"},
                {"name": "POSNR", "type": "NUMC", "length": 6, "decimals": 0, "is_key": True, "label": "Item"},
                {"name": "KUNNR", "type": "CHAR", "length": 10, "decimals": 0, "is_key": False, "label": "Customer"},
                {"name": "NETWR", "type": "CURR", "length": 15, "decimals": 2, "is_key": False, "label": "Net Value"},
            ],
        },
    )
    mgr.insert_object(
        tech_name="ZSAM_CU01",
        object_type="ADSO",
        description="Customer Master ADSO",
        migration_path="Path 4",
        raw_metadata={
            "tech_name": "ZSAM_CU01",
            "fields": [
                {"name": "KUNNR", "type": "CHAR", "length": 10, "is_key": True, "label": "Customer"},
                {"name": "LAND1", "type": "CHAR", "length": 3, "is_key": False, "label": "Country"},
            ],
        },
    )
    mgr.insert_object(
        tech_name="ZSAM_SO_CP",
        object_type="COMPOSITE_PROVIDER",
        description="Sales Order CompositeProvider",
        migration_path="Path 5",
        raw_metadata={
            "tech_name": "ZSAM_SO_CP",
            "sources": ["ZSAM_SO01", "ZSAM_CU01"],
            "tree": {
                "id": "J_SO_CU",
                "operation": "JOIN",
                "join_type": "LEFT OUTER",
                "left": {"id": "L_SO", "operation": "SOURCE", "source": "ZSAM_SO01"},
                "right": {"id": "R_CU", "operation": "SOURCE", "source": "ZSAM_CU01"},
                "conditions": [{"left_field": "KUNNR", "right_field": "KUNNR"}],
                "fields": [
                    {"name": "VBELN", "type": "CHAR", "length": 10, "is_key": True, "source_alias": "L"},
                    {"name": "POSNR", "type": "NUMC", "length": 6, "is_key": True, "source_alias": "L"},
                    {"name": "KUNNR", "type": "CHAR", "length": 10, "source_alias": "L"},
                    {"name": "LAND1", "type": "CHAR", "length": 3, "source_alias": "R"},
                    {"name": "NETWR", "type": "CURR", "length": 15, "decimals": 2, "source_alias": "L"},
                ],
            },
        },
    )
    mgr.insert_object(
        tech_name="ZSAM_PR_Q02",
        object_type="BEX_QUERY",
        description="Empty Draft Purchase Query",
        migration_path="Path 6",
        raw_metadata={
            "tech_name": "ZSAM_PR_Q02",
            "infoprovider": "ZSAM_SO_CP",
            "rows": [],
            "free_characteristics": [],
            "key_figures": [],
            "variables": [],
        },
    )
    mgr.insert_object(
        tech_name="ZSAM_SO_Q01",
        object_type="BEX_QUERY",
        description="Sales Order Reporting Query",
        migration_path="Path 6",
        raw_metadata={
            "tech_name": "ZSAM_SO_Q01",
            "infoprovider": "ZSAM_SO_CP",
            "rows": [{"name": "VBELN", "label": "Sales Document"}, {"name": "LAND1", "label": "Country"}],
            "key_figures": [{"tech_name": "NETWR", "label": "Net Value", "kf_type": "BASE"}],
            "variables": [],
        },
    )
    mgr.insert_dependency("ZSAM_SO01", "ZSAM_SO_CP", "PROVIDES_DATA_TO")
    mgr.insert_dependency("ZSAM_CU01", "ZSAM_SO_CP", "PROVIDES_DATA_TO")
    mgr.insert_dependency("ZSAM_SO_CP", "ZSAM_SO_Q01", "QUERIED_BY")
    mgr.insert_dependency("ZSAM_SO_CP", "ZSAM_PR_Q02", "QUERIED_BY")
    yield mgr
    mgr.close()


def test_csn_v2_cqn_join_union_and_pure_select_sql(flow_repo):
    compiler = CompositeProviderCompiler(flow_repo)
    res = compiler.compile_composite_provider("ZSAM_SO_CP", overrides={"bundle_dependencies": True})

    csn = res["csn"]
    assert csn["$version"] == "2.0"
    assert "$schema" not in csn

    cp_def = csn["definitions"]["ZSAM_SO_CP"]
    assert cp_def["kind"] == "entity"
    assert cp_def["@Analytics.dataCategory"] == "#CUBE"
    assert cp_def["elements"]["VBELN"]["key"] is True
    assert cp_def["elements"]["NETWR"]["@Analytics.measure"] is True
    assert cp_def["elements"]["NETWR"]["@Aggregation.default"] == "#SUM"

    # Query MUST be structured CQN JSON AST, never a raw SQL string
    q_cqn = cp_def["query"]
    assert isinstance(q_cqn, dict) and "SELECT" in q_cqn
    from_clause = q_cqn["SELECT"]["from"]
    assert from_clause["join"] == "left"
    assert from_clause["args"][0]["ref"] == ["ZSAM_SO01"]
    assert from_clause["args"][1]["ref"] == ["ZSAM_CU01"]
    assert {"ref": ["L", "KUNNR"]} in from_clause["on"]

    # Pure SELECT SQL must NEVER start with WITH CTEs
    assert not res["sql"].lstrip().upper().startswith("WITH")
    assert 'LEFT OUTER JOIN "ZSAM_CU01" AS "R"' in res["sql"]


def test_analytic_model_kind_source_and_empty_shell_fallback(flow_repo):
    migrator = AnalyticModelMigrator(flow_repo)

    pop_res = migrator.convert_query("ZSAM_SO_Q01", overrides={"bundle_dependencies": True})
    assert pop_res["is_empty_shell"] is False
    am_def = pop_res["csn"]["definitions"]["ZSAM_SO_Q01"]
    assert am_def["kind"] == "entity"
    assert am_def["@Analytics.dataCategory"] == "#CUBE"
    assert am_def["@Analytics.analyticModel"] is True
    assert am_def["query"]["SELECT"]["from"]["ref"] == ["ZSAM_SO_CP"]
    assert pop_res["analytic_model_cli_csn"]["definitions"]["ZSAM_SO_Q01"]["kind"] == "analyticModel"
    assert am_def["elements"]["VBELN"]["@Analytics.dimension"] is True
    assert am_def["elements"]["NETWR"]["@Analytics.measure"] is True
    assert am_def["elements"]["NETWR"]["@Aggregation.default"] == "#SUM"
    assert "ZSAM_SO_CP" in pop_res["csn"]["definitions"]
    assert "ZSAM_SO01" in pop_res["csn"]["definitions"]

    empty_res = migrator.convert_query("ZSAM_PR_Q02")
    assert empty_res["is_empty_shell"] is True
    empty_def = empty_res["csn"]["definitions"]["ZSAM_PR_Q02"]
    assert empty_def["kind"] == "entity"
    assert empty_def["@Analytics.analyticModel"] is True
    assert empty_def["query"]["SELECT"]["from"]["ref"] == ["ZSAM_SO_CP"]
    assert "VBELN" in empty_def["elements"]


def test_validate_blocks_cte_with_and_graph_flow_endpoint(flow_repo):
    app.dependency_overrides[get_db] = lambda: flow_repo
    try:
        client = TestClient(app)

        # Pure SELECT + CSN v2.0 CQN must pass Pre-Import Validation
        comp = client.post(
            "/api/v1/generate/flow/composite-provider/compile",
            json={"tech_name": "ZSAM_SO_CP", "target_name": "ZSAM_SO_CP", "bundle_dependencies": True},
        )
        assert comp.status_code == 200
        comp_data = comp.json()
        val_ok = client.post(
            "/api/v1/generate/validate",
            json={"tech_name": "ZSAM_SO_CP", "csn": comp_data["csn"], "sql": comp_data["sql"]},
        )
        assert val_ok.status_code == 200
        assert val_ok.json()["valid"] is True

        # Raw WITH CTE SQL must fail SQL & ABAP Readiness gate
        val_with = client.post(
            "/api/v1/generate/validate",
            json={"tech_name": "ZSAM_SO_CP", "csn": comp_data["csn"], "sql": 'WITH "X" AS (SELECT * FROM "ZSAM_SO01")\nSELECT * FROM "X"'},
        )
        assert val_with.status_code == 200
        assert val_with.json()["valid"] is False

        # Interactive Calculation-View-style Flow Endpoint + Field Mappings
        flow_res = client.get("/api/v1/graph/flow/ZSAM_SO_CP")
        assert flow_res.status_code == 200
        flow_json = flow_res.json()
        kinds = {n["node_kind"] for n in flow_json["nodes"]}
        assert {"ADSO", "JOIN", "COMPOSITE_PROVIDER", "BEX_QUERY"}.issubset(kinds)
        assert any(n["metadata"].get("is_empty_shell") for n in flow_json["nodes"] if n["label"] == "ZSAM_PR_Q02")
        assert len(flow_json["edges"]) >= 4
        assert len(flow_json["field_mappings"]) >= 5
        assert any(m["target_column"] == "NETWR" and m["role"] == "Measure" for m in flow_json["field_mappings"])
    finally:
        app.dependency_overrides.clear()
