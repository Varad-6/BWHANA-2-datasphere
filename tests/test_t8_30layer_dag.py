"""Unit & Stress Tests for 30+ Layer CompositeProviders, Diamond DAGs, UNION Alignment, and Option B Propagation."""

import pytest
from generators.t8_composite_provider import CompositeProviderCompiler
from generators.t9_analytic_model import AnalyticModelMigrator
from repository.db_manager import RepositoryManager


@pytest.fixture
def repo(tmp_path):
    mgr = RepositoryManager(db_path=str(tmp_path / "test_30l.db"), use_duckdb=False)
    yield mgr
    mgr.close()


def test_t8_30_layer_nested_hcpr_and_union_null_alignment(repo):
    """Compile a 30-layer deep CompositeProvider referencing a nested reusable HCPR and mixed-schema UNION branches."""
    repo.insert_object(
        tech_name="ZADSO_A",
        object_type="ADSO",
        migration_path="Path 4",
        raw_metadata={
            "tech_name": "ZADSO_A",
            "fields": [
                {"name": "EBELN", "type": "NUMC", "length": 11, "decimals": 0, "is_key": True, "label": "PO Number"},
                {"name": "MENGE", "type": "QUAN", "length": 7, "decimals": 2, "is_key": False, "label": "Quantity"},
            ],
        },
    )
    repo.insert_object(
        tech_name="ZADSO_B",
        object_type="ADSO",
        migration_path="Path 4",
        raw_metadata={
            "tech_name": "ZADSO_B",
            "fields": [
                {"name": "EBELN", "type": "NUMC", "length": 11, "decimals": 0, "is_key": True, "label": "PO Number"},
                # Note: ZADSO_B intentionally lacks MENGE to test CAST(NULL AS DECIMAL(7, 2)) padding in UNION ALL
                {"name": "BUKRS", "type": "CHAR", "length": 4, "decimals": 0, "is_key": False, "label": "Company Code"},
            ],
        },
    )
    # Nested reusable sub-CompositeProvider (Union of ZADSO_A and ZADSO_B)
    repo.insert_object(
        tech_name="ZCP_SUB",
        object_type="COMPOSITE_PROVIDER",
        migration_path="Path 5",
        raw_metadata={
            "tech_name": "ZCP_SUB",
            "sources": ["ZADSO_A", "ZADSO_B"],
            "tree": {
                "id": "SUB_UNION",
                "operation": "UNION",
                "branches": [
                    {"id": "BR_A", "operation": "SOURCE", "source": "ZADSO_A"},
                    {"id": "BR_B", "operation": "SOURCE", "source": "ZADSO_B"},
                ],
                "fields": [
                    {"name": "EBELN", "type": "NUMC", "length": 11, "is_key": True},
                    {"name": "MENGE", "type": "QUAN", "length": 7, "decimals": 2},
                    {"name": "BUKRS", "type": "CHAR", "length": 4},
                ],
            },
        },
    )

    # Stack 30 layers on top of nested ZCP_SUB
    current = {"id": "NESTED_REF", "operation": "SOURCE", "source": "ZCP_SUB"}
    for layer in range(1, 31):
        if layer % 3 == 1:
            current = {
                "id": f"L{layer}_JOIN",
                "operation": "JOIN",
                "join_type": "LEFT OUTER",
                "left": current,
                "right": {"id": f"R_SRC_{layer}", "operation": "SOURCE", "source": "ZADSO_A"},
                "conditions": [{"left_field": "EBELN", "right_field": "EBELN"}],
                "fields": [
                    {"name": "EBELN", "type": "NUMC", "length": 11, "is_key": True},
                    {"name": "MENGE", "type": "QUAN", "length": 7, "decimals": 2},
                    {"name": "BUKRS", "type": "CHAR", "length": 4},
                ],
            }
        elif layer % 3 == 2:
            current = {
                "id": f"L{layer}_UNION",
                "operation": "UNION",
                "branches": [current, {"id": f"U_BR_{layer}", "operation": "SOURCE", "source": "ZADSO_B"}],
                "fields": [
                    {"name": "EBELN", "type": "NUMC", "length": 11, "is_key": True},
                    {"name": "MENGE", "type": "QUAN", "length": 7, "decimals": 2},
                    {"name": "BUKRS", "type": "CHAR", "length": 4},
                ],
            }
        else:
            current = {
                "id": f"L{layer}_PROJ",
                "operation": "PROJECTION",
                "source": current,
                "fields": [
                    {"name": "EBELN", "type": "NUMC", "length": 11, "is_key": True},
                    {"name": "MENGE", "type": "QUAN", "length": 7, "decimals": 2},
                    {"name": "BUKRS", "type": "CHAR", "length": 4},
                ],
            }

    repo.insert_object(
        tech_name="ZCP_30_LAYERS",
        object_type="COMPOSITE_PROVIDER",
        migration_path="Path 5",
        raw_metadata={"tech_name": "ZCP_30_LAYERS", "tree": current},
    )

    compiler = CompositeProviderCompiler(repo)
    res_cte = compiler.compile_composite_provider("ZCP_30_LAYERS", overrides={"view_mode": "flattened_cte"})
    assert res_cte["layers_resolved"] >= 31
    assert not res_cte["sql"].lstrip().upper().startswith("WITH")
    assert "ZCP_SUB__SUB_UNION" in res_cte["cte_sql_preview"]
    assert "ZADSO_A" in res_cte["sql"] and "ZADSO_B" in res_cte["sql"]
    assert "CAST(NULL AS DECIMAL(7, 2))" in res_cte["sql"]
    assert "CAST(NULL AS NVARCHAR(4))" in res_cte["sql"]
    assert "L30_PROJ" in res_cte["sql"]

    # Also verify Multi-View CSN export emits intermediate #RELATIONAL view entities + top #CUBE
    res_mv = compiler.compile_composite_provider("ZCP_30_LAYERS", overrides={"view_mode": "multi_view"})
    defs = res_mv["csn"]["definitions"]
    assert "ZCP_30_LAYERS" in defs
    assert defs["ZCP_30_LAYERS"]["@Analytics.dataCategory"] == "#CUBE"
    assert len(defs) >= 25
    rel_entities = [k for k, v in defs.items() if v.get("@Analytics.dataCategory") == "#RELATIONAL"]
    assert len(rel_entities) >= 20


def test_option_b_base_table_edits_propagate_through_hcpr_and_bex(repo):
    """Renaming a column and excluding a join/attribute column on a base ADSO propagates cleanly up to CP & BEx Query."""
    repo.insert_object(
        tech_name="ZBW_POIT",
        object_type="ADSO",
        migration_path="Path 4",
        raw_metadata={
            "tech_name": "ZBW_POIT",
            "fields": [
                {"name": "EBELN", "type": "NUMC", "length": 11, "decimals": 0, "is_key": True, "label": "PO Number"},
                {"name": "LOEKZ", "type": "CHAR", "length": 1, "decimals": 0, "is_key": False, "label": "Del Ind"},
                {"name": "MENGE", "type": "QUAN", "length": 7, "decimals": 2, "is_key": False, "label": "Qty"},
            ],
        },
    )
    repo.insert_object(
        tech_name="ZCP_EKPO",
        object_type="COMPOSITE_PROVIDER",
        migration_path="Path 5",
        raw_metadata={
            "tech_name": "ZCP_EKPO",
            "sources": ["ZBW_POIT"],
            "tree": {
                "id": "J1",
                "operation": "JOIN",
                "join_type": "LEFT OUTER",
                "left": {"id": "L", "operation": "SOURCE", "source": "ZBW_POIT"},
                "right": {"id": "R", "operation": "SOURCE", "source": "ZBW_POIT"},
                "conditions": [{"left_field": "EBELN", "right_field": "EBELN"}],
                "fields": [
                    {"name": "EBELN", "type": "NUMC", "length": 11, "is_key": True},
                    {"name": "LOEKZ", "type": "CHAR", "length": 1},
                    {"name": "MENGE", "type": "QUAN", "length": 7, "decimals": 2},
                ],
            },
        },
    )
    repo.insert_object(
        tech_name="ZBW_Q001",
        object_type="BEX_QUERY",
        migration_path="Path 6",
        raw_metadata={
            "tech_name": "ZBW_Q001",
            "infoprovider": "ZCP_EKPO",
            "rows": [{"name": "EBELN", "label": "PO Number"}],
            "key_figures": [{"tech_name": "MENGE", "label": "Order Qty", "kf_type": "BASE"}],
        },
    )

    # Option B Step 1 edit persisted in DB: rename EBELN -> PURCHASE_ORDER_ID, exclude LOEKZ
    repo.save_object_mapping(
        "ZBW_POIT",
        {
            "column_renames": {"EBELN": "PURCHASE_ORDER_ID"},
            "excluded_columns": ["LOEKZ"],
        },
    )

    hcpr_res = CompositeProviderCompiler(repo).compile_composite_provider("ZCP_EKPO")
    assert 'L."PURCHASE_ORDER_ID" AS "PURCHASE_ORDER_ID"' in hcpr_res["sql"]
    assert 'L."PURCHASE_ORDER_ID" = R."PURCHASE_ORDER_ID"' in hcpr_res["sql"]
    assert "LOEKZ" not in hcpr_res["sql"]
    assert "PURCHASE_ORDER_ID" in hcpr_res["csn"]["definitions"]["ZCP_EKPO"]["elements"]
    assert "LOEKZ" not in hcpr_res["csn"]["definitions"]["ZCP_EKPO"]["elements"]

    bex_res = AnalyticModelMigrator(repo).convert_query("ZBW_Q001")
    bex_elems = bex_res["csn"]["definitions"]["ZBW_Q001"]["elements"]
    assert "PURCHASE_ORDER_ID" in bex_elems
    assert bex_elems["PURCHASE_ORDER_ID"]["length"] == 11
