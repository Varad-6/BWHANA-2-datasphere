"""Unit tests for AnalyticModelMigrator (T9) and DatasphereBundleExporter."""

import pytest
from extractors.t0_bw_scanner import BWInventoryScanner
from generators.bundle_exporter import DatasphereBundleExporter
from generators.t9_analytic_model import AnalyticModelMigrator
from graph.t2_classifier import ObjectClassifier
from repository.db_manager import RepositoryManager


@pytest.fixture
def populated_repo(tmp_path):
    mgr = RepositoryManager(db_path=str(tmp_path / "test_bundle.db"), use_duckdb=False)
    scanner = BWInventoryScanner(mgr)
    scanner.scan_sample_metadata()
    classifier = ObjectClassifier(mgr)
    classifier.classify_and_score()
    yield mgr
    mgr.close()


def test_t9_analytic_model_generator(populated_repo):
    migrator = AnalyticModelMigrator(populated_repo)
    res = migrator.convert_query("QUERY_SALES_OVERVIEW")

    assert res["tech_name"] == "QUERY_SALES_OVERVIEW"
    assert "csn" in res
    assert res["measures_count"] >= 1
    assert res["parameters_count"] >= 1

    defs = res["csn"]["definitions"]
    # Datasphere Data Builder Consumption View (Path 6) + CLI Analytic Model JSON
    assert "QUERY_SALES_OVERVIEW" in defs
    q_def = defs["QUERY_SALES_OVERVIEW"]
    assert q_def["kind"] == "entity"
    assert q_def["@Analytics.dataCategory"] == "#CUBE"
    assert q_def["@Analytics.analyticModel"] is True
    assert q_def["query"]["SELECT"]["from"]["ref"] == ["HCPR_SALES_ANALYSIS"]
    assert "0AMOUNT" in q_def["elements"]
    assert q_def["elements"]["0AMOUNT"]["@Analytics.measure"] is True
    assert "params" in q_def
    assert "VAR_CALDAY" in q_def["params"]
    assert res["analytic_model_cli_csn"]["definitions"]["QUERY_SALES_OVERVIEW"]["kind"] == "analyticModel"


def test_master_bundle_exporter(populated_repo):
    exporter = DatasphereBundleExporter(populated_repo, space_name="")
    bundle = exporter.build_master_bundle()

    assert bundle["total_entities"] >= 5
    assert bundle["output_file"].endswith("datasphere_master_bundle.csn.json")
    defs = bundle["csn"]["definitions"]

    # Verify all layers exist in the single master package:
    # Dimensions (Path 2)
    assert "0CUSTOMER" in defs
    assert "0CUSTOMER_TEXT" in defs
    assert defs["0CUSTOMER"]["@Analytics.dataCategory"] == "#DIMENSION"

    # ADSO Local Tables (Path 4)
    assert "ADSO_SALES_CUBE" in defs
    assert defs["ADSO_SALES_CUBE"]["@Analytics.dataCategory"] == "#FACT"

    # CompositeProvider Analytical View (Path 5)
    assert "HCPR_SALES_ANALYSIS" in defs
    assert defs["HCPR_SALES_ANALYSIS"]["@Analytics.dataCategory"] == "#CUBE"

    # Consumption View / Analytic Model (Path 6)
    assert "QUERY_SALES_OVERVIEW" in defs
    assert defs["QUERY_SALES_OVERVIEW"]["kind"] == "entity"
    assert defs["QUERY_SALES_OVERVIEW"]["@Analytics.analyticModel"] is True
