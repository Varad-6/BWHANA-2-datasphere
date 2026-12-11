"""Unit tests for T8 CompositeProvider Compiler (Path 5)."""

import pytest
from generators.t8_composite_provider import CompositeProviderCompiler
from repository.db_manager import RepositoryManager


@pytest.fixture
def repo(tmp_path):
    mgr = RepositoryManager(db_path=str(tmp_path / "test_t8.db"), use_duckdb=False)
    yield mgr
    mgr.close()


def test_t8_flat_composite_provider(repo):
    repo.insert_object(
        tech_name="HCPR_FLAT",
        object_type="COMPOSITE_PROVIDER",
        migration_path="Path 5",
        raw_metadata={
            "sources": ["ADSO_SALES_1", "ADSO_SALES_2"],
            "fields": [
                {"name": "0CUSTOMER", "type": "CHAR", "length": 10, "is_key": True},
                {"name": "0AMOUNT", "type": "CURR", "length": 17, "decimals": 2},
            ],
            "associations": [
                {"field": "0CUSTOMER", "target_io": "0CUSTOMER"}
            ],
        },
    )

    compiler = CompositeProviderCompiler(repo)
    res = compiler.compile_composite_provider("HCPR_FLAT")

    assert res["tech_name"] == "HCPR_FLAT"
    assert "csn" in res
    assert "sql" in res
    assert res["elements_count"] >= 2

    defs = res["csn"]["definitions"]
    assert "HCPR_FLAT" in defs
    hcpr_def = defs["HCPR_FLAT"]
    assert hcpr_def["@Analytics.dataCategory"] == "#CUBE"
    assert "to_0CUSTOMER" in hcpr_def["elements"]
    assert "UNION ALL" in res["sql"]


def test_t8_deep_20_layer_join_union_tree(repo):
    """Test recursive resolution of a 20-layer stacked Join/Union/Projection DAG."""
    # Construct a 20-layer deep tree:
    # L1: Base sources -> L2: Join -> L3: Projection -> L4: Union -> ... up to L20
    current_node = {"id": "NODE_SRC_0", "operation": "SOURCE", "source": "ADSO_LAYER_0"}

    for layer in range(1, 21):
        if layer % 2 == 1:
            # Join with an adjacent source
            current_node = {
                "id": f"NODE_JOIN_L{layer}",
                "operation": "JOIN",
                "join_type": "LEFT OUTER",
                "left": current_node,
                "right": {"id": f"NODE_SRC_R{layer}", "operation": "SOURCE", "source": f"ADSO_LAYER_{layer}"},
                "conditions": [{"left_field": "CUSTOMER_ID", "right_field": "CUSTOMER_ID"}],
                "fields": [
                    {"name": "CUSTOMER_ID", "type": "CHAR", "length": 10, "is_key": True},
                    {"name": f"VAL_L{layer}", "type": "CURR", "length": 17, "decimals": 2},
                ],
            }
        else:
            # Projection / Filter layer
            current_node = {
                "id": f"NODE_PROJ_L{layer}",
                "operation": "PROJECTION",
                "source": current_node,
                "fields": [
                    {"name": "CUSTOMER_ID", "type": "CHAR", "length": 10, "is_key": True},
                    {"name": f"VAL_L{layer - 1}", "type": "CURR", "length": 17, "decimals": 2},
                ],
                "where": f"CUSTOMER_ID IS NOT NULL",
            }

    repo.insert_object(
        tech_name="HCPR_20_LAYERS",
        object_type="COMPOSITE_PROVIDER",
        migration_path="Path 5",
        raw_metadata={"tree": current_node},
    )

    compiler = CompositeProviderCompiler(repo)
    res = compiler.compile_composite_provider("HCPR_20_LAYERS")

    assert res["tech_name"] == "HCPR_20_LAYERS"
    assert res["layers_resolved"] >= 20
    assert not res["sql"].lstrip().upper().startswith("WITH")
    assert "WITH" in res["cte_sql_preview"]
    assert "NODE_JOIN_L1" in res["sql"]
    assert "NODE_PROJ_L20" in res["sql"]
    hcpr_def = res["csn"]["definitions"]["HCPR_20_LAYERS"]
    assert isinstance(hcpr_def["query"], dict) and "SELECT" in hcpr_def["query"]
