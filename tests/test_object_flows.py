"""Unit & API integration tests for Object-Separated BW-to-Datasphere Flows."""

import pytest
from fastapi.testclient import TestClient

from api.dependencies import get_db
from api.main import app
from api.sap.adt_bw_client import ADTBWClient
from extractors.t0_bw_scanner import BWInventoryScanner
from repository.db_manager import RepositoryManager


SAMPLE_ZBW_POIT2_DDL = """@EndUserText.label : 'Active Data Table for DataStore ZBW_POIT'
@AbapCatalog.tableCategory : #TRANSPARENT
define table /bic/azbw_poit2 {

  @EndUserText.label : 'EBELN'
  key ebeln  : abap.numc(11) not null;
  @EndUserText.label : 'EBELP'
  key ebelp  : abap.int1 not null;
  recordmode : rodmupdmod not null;
  @EndUserText.label : 'MATNR'
  matnr      : abap.char(18) not null;
  @EndUserText.label : 'MENGE'
  @Semantics.quantity.unitOfMeasure : '/bic/azbw_poit2.meins'
  menge      : abap.quan(7,2) not null;
  @EndUserText.label : 'MEINS'
  meins      : abap.unit(3) not null;
  @EndUserText.label : 'BRTWR'
  brtwr      : abap.dec(12,2) not null;

}"""


@pytest.fixture
def isolated_client(tmp_path):
    db_file = str(tmp_path / "test_flows.db")
    mgr = RepositoryManager(db_path=db_file, use_duckdb=False)
    BWInventoryScanner(mgr).scan_sample_metadata()
    app.dependency_overrides[get_db] = lambda: mgr
    client = TestClient(app)
    yield client, mgr
    app.dependency_overrides.clear()
    mgr.close()


def test_adt_abap_ddl_parser_zbw_poit2():
    parsed = ADTBWClient.parse_abap_table_ddl(SAMPLE_ZBW_POIT2_DDL)
    assert parsed["table_name"] == "/BIC/AZBW_POIT2"
    assert "ZBW_POIT" in parsed["description"]

    by_name = {f["name"]: f for f in parsed["fields"]}
    assert by_name["EBELN"]["is_key"] is True
    assert by_name["EBELN"]["type"] == "NUMC"
    assert by_name["EBELN"]["length"] == 11
    assert by_name["EBELP"]["is_key"] is True
    assert by_name["MENGE"]["type"] == "QUAN"
    assert by_name["MENGE"]["decimals"] == 2
    assert by_name["MENGE"]["unit_ref"] == "MEINS"


def test_adt_search_xml_parser():
    xml_payload = """<?xml version="1.0" encoding="utf-8"?>
    <adtcore:objectReferences xmlns:adtcore="http://www.sap.com/adt/core">
      <adtcore:objectReference adtcore:uri="/sap/bc/adt/ddic/tables/%2fbic%2fazbw_poit2"
        adtcore:type="TABL/DT" adtcore:name="/BIC/AZBW_POIT2"
        adtcore:packageName="$TMP" adtcore:description="Active Data Table for DataStore ZBW_POIT"/>
    </adtcore:objectReferences>"""
    refs = ADTBWClient.parse_search_xml(xml_payload)
    assert len(refs) == 1
    assert refs[0]["name"] == "/BIC/AZBW_POIT2"
    assert refs[0]["type"] == "TABL/DT"


def test_infoobject_separated_flow_compounding_and_sid_suppression(isolated_client):
    client, _ = isolated_client
    anat = client.get("/api/v1/generate/flow/infoobject/0REGION")
    assert anat.status_code == 200
    data = anat.json()
    assert "0COUNTRY" in data["compounding"]
    assert any("SREGION" in s for s in data["suppressed_sids"])

    comp = client.post(
        "/api/v1/generate/flow/infoobject/compile",
        json={
            "tech_name": "0REGION",
            "space_name": "",
            "target_name": "DIM_REGION",
            "description": "Region Dimension",
            "datatype": "CHAR",
            "length": 3,
            "compounding": ["0COUNTRY"],
            "attributes": ["0COUNTRY"],
            "include_texts": True,
            "include_time_dependent": False,
            "include_hierarchy": True,
        },
    )
    assert comp.status_code == 200
    defs = comp.json()["csn"]["definitions"]
    assert "DIM_REGION" in defs
    assert "DIM_REGION_TEXT" in defs
    assert "DIM_REGION_HIER" in defs
    # Compounded parent key 0COUNTRY inherits real length=3 from repository
    assert defs["DIM_REGION"]["elements"]["0COUNTRY"]["key"] is True
    assert defs["DIM_REGION"]["elements"]["0COUNTRY"]["length"] == 3


def test_adso_separated_flow_zbw_poit(isolated_client):
    client, _ = isolated_client
    anat = client.get("/api/v1/generate/flow/adso/ZBW_POIT")
    assert anat.status_code == 200
    data = anat.json()
    assert data["physical_tables"]["active"] == "/BIC/AZBW_POIT2"
    assert len(data["upstream_transformations"]) >= 1

    comp = client.post(
        "/api/v1/generate/flow/adso/compile",
        json={
            "tech_name": "ZBW_POIT",
            "space_name": "",
            "target_name": "ZBW_POIT",
            "description": "Purchase Line Item ADSO",
            "adso_type": "STANDARD",
            "include_inbound": True,
            "include_changelog": True,
            "fields": [
                {"name": "EBELN", "type": "NUMC", "length": 11, "decimals": 0, "is_key": True, "label": "PO Doc"},
                {"name": "EBELP", "type": "INT2", "length": 3, "decimals": 0, "is_key": True, "label": "Item"},
                {"name": "MENGE", "type": "QUAN", "length": 7, "decimals": 2, "is_key": False, "label": "Qty", "unit_ref": "MEINS"},
                {"name": "MEINS", "type": "UNIT", "length": 3, "decimals": 0, "is_key": False, "label": "Unit"},
            ],
        },
    )
    assert comp.status_code == 200
    defs = comp.json()["csn"]["definitions"]
    assert "ZBW_POIT" in defs and defs["ZBW_POIT"]["@Analytics.dataCategory"] == "#FACT"
    assert "ZBW_POIT_INBOUND" in defs and defs["ZBW_POIT_INBOUND"]["@Analytics.dataCategory"] == "#STAGING"
    assert "ZBW_POIT_CHANGELOG" in defs and "RECORDMODE" in defs["ZBW_POIT_CHANGELOG"]["elements"]
    assert defs["ZBW_POIT"]["elements"]["MENGE"]["@Semantics.quantity.unitOfMeasure"] == "MEINS"


def test_composite_provider_separated_flow_zcp_ekpo(isolated_client):
    client, _ = isolated_client
    anat = client.get("/api/v1/generate/flow/composite-provider/ZCP_EKPO")
    assert anat.status_code == 200
    data = anat.json()
    assert "ZBW_POIT" in data["part_providers"]

    comp = client.post(
        "/api/v1/generate/flow/composite-provider/compile",
        json={
            "tech_name": "ZCP_EKPO",
            "space_name": "",
            "target_name": "ZCP_EKPO_VIEW",
            "description": "Purchase Virtual View",
            "external_hana_view": False,
            "reusable_in_cp": True,
            "tree": data["tree"],
        },
    )
    assert comp.status_code == 200
    res = comp.json()
    assert not res["sql"].lstrip().upper().startswith("WITH")
    assert "SELECT" in res["sql"]
    assert "ZCP_EKPO_VIEW" in res["csn"]["definitions"]
    cp_def = res["csn"]["definitions"]["ZCP_EKPO_VIEW"]
    assert cp_def["@Analytics.dataCategory"] == "#CUBE"
    assert isinstance(cp_def["query"], dict) and ("SELECT" in cp_def["query"] or "SET" in cp_def["query"])


def test_bex_query_separated_flow_zbw_q001_and_customer_exit_warning(isolated_client):
    client, mgr = isolated_client
    anat = client.get("/api/v1/generate/flow/bex-query/ZBW_Q001")
    assert anat.status_code == 200
    data = anat.json()
    assert data["infoprovider"] == "ZCP_EKPO"

    comp = client.post(
        "/api/v1/generate/flow/bex-query/compile",
        json={
            "tech_name": "ZBW_Q001",
            "space_name": "",
            "target_name": "ZBW_Q001_AM",
            "description": "Purchase Analytic Model",
            "infoprovider": "ZCP_EKPO",
            "rows": data["rows"],
            "free_characteristics": data["free_characteristics"],
            "fixed_filters": [],
            "key_figures": [
                {"tech_name": "MENGE", "label": "Quantity", "kf_type": "BASE"},
                {"tech_name": "CKF_PO_AMOUNT", "label": "PO Amount", "kf_type": "CKF", "formula": "ZCP_EKPO-MENGE * 10"},
            ],
            "variables": [
                {"name": "P_EXIT_DATE", "io": "0CALDAY", "processing": "CUSTOMER_EXIT", "mandatory": True, "default_value": ""}
            ],
        },
    )
    assert comp.status_code == 200
    res = comp.json()
    am_def = res["csn"]["definitions"]["ZBW_Q001_AM"]
    assert am_def["kind"] == "entity"
    assert am_def["@Analytics.analyticModel"] is True
    assert am_def["query"]["SELECT"]["from"]["ref"] == ["ZCP_EKPO"]
    assert res["analytic_model_cli_csn"]["definitions"]["ZBW_Q001_AM"]["source"]["ref"] == ["ZCP_EKPO"]
    assert am_def["elements"]["CKF_PO_AMOUNT"]["@Analytics.calculatedMeasure"] == "MENGE * 10"
    assert len(res["warnings"]) == 1
    assert mgr.get_object("ZBW_Q001")["warning_code"] == "COMPLEX_BEX_EXIT"


def test_adt_data_element_xml_parser():
    xml_dtel = """<?xml version="1.0" encoding="utf-8"?>
    <blue:wbobj xmlns:blue="http://www.sap.com/wbobj/dictionary/dtel">
      <dtel:dataElement xmlns:dtel="http://www.sap.com/adt/dictionary/dataelements">
        <dtel:dataType>CHAR</dtel:dataType>
        <dtel:dataTypeLength>000032</dtel:dataTypeLength>
        <dtel:dataTypeDecimals>000000</dtel:dataTypeDecimals>
        <dtel:longFieldLabel>Driving member</dtel:longFieldLabel>
      </dtel:dataElement>
    </blue:wbobj>"""
    parsed = ADTBWClient.parse_data_element_xml(xml_dtel)
    assert parsed is not None
    assert parsed["type"] == "CHAR"
    assert parsed["length"] == 32
    assert parsed["decimals"] == 0
    assert parsed["label"] == "Driving member"


def test_infoobject_no_duplicate_zero_stripped_key_and_has_text_association(isolated_client):
    client, mgr = isolated_client
    mgr.insert_object(
        tech_name="0BPCDRVMBR",
        object_type="INFOOBJECT",
        description="Driving member",
        migration_path="Path 2",
        raw_metadata={
            "tech_name": "0BPCDRVMBR",
            "io_type": "CHA",
            "datatype": "CHAR",
            "length": 32,
            "has_texts": True,
            "has_attributes": True,
            "attributes": [],
            "compounding": [],
            "text_fields": ["TXTLG"],
            "fields": [
                {"name": "BPCDRVMBR", "is_key": True, "type": "CHAR", "length": 32},
                {"name": "OBJVERS", "is_key": True, "type": "CHAR", "length": 1},
                {"name": "CHANGED", "is_key": False, "type": "CHAR", "length": 1},
            ],
        },
    )

    comp = client.post(
        "/api/v1/generate/flow/infoobject/compile",
        json={
            "tech_name": "0BPCDRVMBR",
            "space_name": "",
            "target_name": "0BPCDRVMBR",
            "description": "Driving member",
            "datatype": "CHAR",
            "length": 32,
            "compounding": [],
            "attributes": [],
            "include_texts": True,
            "include_time_dependent": False,
            "include_hierarchy": False,
            "text_fields": ["TXTLG"],
        },
    )
    assert comp.status_code == 200
    defs = comp.json()["csn"]["definitions"]
    dim_elems = defs["0BPCDRVMBR"]["elements"]
    txt_elems = defs["0BPCDRVMBR_TEXT"]["elements"]

    # Zero duplicate BPCDRVMBR or internal BW flags
    assert "BPCDRVMBR" not in dim_elems
    assert "OBJVERS" not in dim_elems
    assert "CHANGED" not in dim_elems
    assert dim_elems["0BPCDRVMBR"]["length"] == 32

    # Linked Datasphere Text Association
    assert "_Text" in dim_elems
    assert dim_elems["_Text"]["type"] == "cds.Association"
    assert dim_elems["_Text"]["target"] == "0BPCDRVMBR_TEXT"
    assert dim_elems["0BPCDRVMBR"]["@Common.Text"]["="] == "_Text.TXTLG"

    # Actual T-table columns only (0BPCDRVMBR, LANGUAGE_CODE, TXTLG)
    assert set(txt_elems.keys()) == {"0BPCDRVMBR", "LANGUAGE_CODE", "TXTLG"}


def test_infoobject_self_contained_dependency_bundling_and_validate_gate(isolated_client):
    client, mgr = isolated_client
    # Insert 0MATL_GROUP in repo, leave 0MATL_TYPE absent to verify both cases:
    # - 0MATL_GROUP should be bundled into CSN definitions and keep to_0MATL_GROUP
    # - 0MATL_TYPE is absent so no broken to_0MATL_TYPE association is emitted
    mgr.insert_object(
        tech_name="0TEST_MAT",
        object_type="INFOOBJECT",
        description="Test Material",
        migration_path="Path 2",
        raw_metadata={
            "tech_name": "0TEST_MAT",
            "io_type": "CHA",
            "datatype": "CHAR",
            "length": 18,
            "has_texts": True,
            "has_time_dependent": False,
            "has_hierarchies": False,
            "attributes": ["0MATL_GROUP", "0MATL_TYPE"],
            "compounding": [],
            "text_fields": ["TXTLG"],
            "metadata_source": "S21_ADT_LIVE",
        },
    )
    comp = client.post(
        "/api/v1/generate/flow/infoobject/compile",
        json={
            "tech_name": "0TEST_MAT",
            "space_name": "",
            "target_name": "0TEST_MAT",
            "description": "Test Material",
            "datatype": "CHAR",
            "length": 18,
            "attributes": ["0MATL_GROUP", "0MATL_TYPE"],
            "include_texts": True,
            "strict_mirror": True,
            "text_fields": ["TXTLG"],
        },
    )
    assert comp.status_code == 200
    csn = comp.json()["csn"]
    defs = csn["definitions"]
    assert "0MATL_GROUP" in defs
    assert "to_0MATL_GROUP" in defs["0TEST_MAT"]["elements"]
    assert "to_0MATL_TYPE" not in defs["0TEST_MAT"]["elements"]
    assert "0MATL_TYPE" in defs["0TEST_MAT"]["elements"]

    val_ok = client.post("/api/v1/generate/validate", json={"tech_name": "0TEST_MAT", "csn": csn, "sql": ""})
    assert val_ok.status_code == 200
    assert val_ok.json()["valid"] is True

    # Dangling association must fail Pre-Import Gate
    bad_csn = {
        "$schema": "https://sap.com/csn/v1",
        "definitions": {
            "BROKEN": {
                "kind": "entity",
                "@Analytics.dataCategory": "#DIMENSION",
                "elements": {
                    "ID": {"key": True, "type": "cds.String", "length": 10},
                    "to_MISSING": {"type": "cds.Association", "target": "MISSING_TBL"},
                },
            }
        },
    }
    val_bad = client.post("/api/v1/generate/validate", json={"tech_name": "BROKEN", "csn": bad_csn, "sql": ""})
    assert val_bad.status_code == 200
    assert val_bad.json()["valid"] is False


def test_exact_mirror_column_filtering_renaming_and_locks(isolated_client):
    client, mgr = isolated_client
    mgr.insert_object(
        tech_name="0TEST_STRICT",
        object_type="INFOOBJECT",
        description="Strict S21 Object",
        migration_path="Path 2",
        raw_metadata={
            "tech_name": "0TEST_STRICT",
            "io_type": "CHA",
            "datatype": "CHAR",
            "length": 20,
            "has_texts": False,
            "has_time_dependent": False,
            "has_hierarchies": False,
            "attributes": [],
            "compounding": [],
            "text_fields": [],
            "fields": [
                {"name": "ATTR_KEEP", "type": "CHAR", "length": 12, "is_key": False, "label": "Keep Attr"},
                {"name": "ATTR_DROP", "type": "CHAR", "length": 8, "is_key": False, "label": "Drop Attr"},
            ],
            "metadata_source": "S21_ADT_LIVE",
        },
    )
    anat = client.get("/api/v1/generate/flow/infoobject/0TEST_STRICT")
    assert anat.status_code == 200
    assert anat.json()["text_fields"] == []

    comp = client.post(
        "/api/v1/generate/flow/infoobject/compile",
        json={
            "tech_name": "0TEST_STRICT",
            "target_name": "STRICT_DIM",
            "description": "Strict Dimension",
            "datatype": "CHAR",
            "length": 20,
            "include_texts": True,
            "include_time_dependent": True,
            "include_hierarchy": True,
            "strict_mirror": True,
            "columns": [
                {"include": True, "source_field": "0TEST_STRICT", "target_column": "STRICT_KEY", "label": "Key"},
                {"include": True, "source_field": "ATTR_KEEP", "target_column": "KEPT_COL", "label": "Kept"},
                {"include": False, "source_field": "ATTR_DROP", "target_column": "ATTR_DROP", "label": "Dropped"},
            ],
        },
    )
    assert comp.status_code == 200
    defs = comp.json()["csn"]["definitions"]
    # Strict mirror: no T/Q/H tables in S21 -> only Dimension emitted
    assert list(defs.keys()) == ["STRICT_DIM"]
    elems = defs["STRICT_DIM"]["elements"]
    assert "STRICT_KEY" in elems and elems["STRICT_KEY"]["length"] == 20
    assert "KEPT_COL" in elems and elems["KEPT_COL"]["length"] == 12
    assert "ATTR_DROP" not in elems


def test_adso_column_filtering_and_renaming(isolated_client):
    client, _ = isolated_client
    comp = client.post(
        "/api/v1/generate/flow/adso/compile",
        json={
            "tech_name": "ZBW_POIT",
            "target_name": "ZBW_POIT",
            "adso_type": "STANDARD",
            "include_inbound": False,
            "include_changelog": False,
            "fields": [
                {"include": True, "source_name": "EBELN", "name": "PO_NUM", "type": "NUMC", "length": 11, "decimals": 0, "is_key": True, "label": "PO Number"},
                {"include": False, "source_name": "MENGE", "name": "MENGE", "type": "QUAN", "length": 7, "decimals": 2, "is_key": False, "label": "Qty"},
            ],
        },
    )
    assert comp.status_code == 200
    res = comp.json()
    elems = res["csn"]["definitions"]["ZBW_POIT"]["elements"]
    assert "PO_NUM" in elems and elems["PO_NUM"]["length"] == 11
    assert "MENGE" not in elems
    assert '"EBELN" AS "PO_NUM"' in res["sql"]


def test_fiscqrt_compounding_sizing_p_table_dates_and_hierarchy_link(isolated_client):
    client, mgr = isolated_client
    mgr.insert_object(
        tech_name="0FISCQRT",
        object_type="INFOOBJECT",
        description="Fiscal Year/Quarter",
        migration_path="Path 2",
        raw_metadata={
            "tech_name": "0FISCQRT",
            "io_type": "CHA",
            "datatype": "NUMC",
            "length": 5,
            "has_attributes": True,
            "has_texts": False,
            "has_time_dependent": False,
            "has_hierarchies": True,
            "compounding": ["FISCVARNT"],
            "attributes": [],
            "fields": [
                {"name": "FISCVARNT", "is_key": True, "type": "CHAR", "length": 2, "decimals": 0, "label": "Fiscal Year Variant"},
                {"name": "FISCYEAR", "is_key": False, "type": "NUMC", "length": 4, "decimals": 0, "label": "Fiscal year"},
                {"name": "DATEFROM", "is_key": False, "type": "DATS", "length": 8, "decimals": 0, "label": "Start Date"},
                {"name": "DATETO", "is_key": False, "type": "DATS", "length": 8, "decimals": 0, "label": "End Date"},
                {"name": "FISCQRT1", "is_key": False, "type": "NUMC", "length": 1, "decimals": 0, "label": "Fiscal Quarter"},
            ],
            "metadata_source": "S21_ADT_LIVE",
        },
    )

    # 1. Opt-out hierarchy (1 Dimension table only)
    comp_single = client.post(
        "/api/v1/generate/flow/infoobject/compile",
        json={
            "tech_name": "0FISCQRT",
            "target_name": "0FISCQRT",
            "datatype": "NUMC",
            "length": 5,
            "compounding": ["FISCVARNT"],
            "include_texts": False,
            "include_hierarchy": False,
            "strict_mirror": True,
        },
    )
    assert comp_single.status_code == 200
    defs_single = comp_single.json()["csn"]["definitions"]
    assert list(defs_single.keys()) == ["0FISCQRT"]
    elems_single = defs_single["0FISCQRT"]["elements"]
    assert elems_single["FISCVARNT"]["key"] is True
    assert elems_single["FISCVARNT"]["length"] == 2
    assert elems_single["FISCVARNT"]["@EndUserText.label"] == "Fiscal Year Variant"
    assert "DATEFROM" in elems_single and elems_single["DATEFROM"]["type"] == "cds.Date"
    assert "DATETO" in elems_single and elems_single["DATETO"]["type"] == "cds.Date"

    # 2. Opt-in hierarchy -> 2 linked tables with _Hierarchy Association & complete labels
    comp_hier = client.post(
        "/api/v1/generate/flow/infoobject/compile",
        json={
            "tech_name": "0FISCQRT",
            "target_name": "0FISCQRT",
            "datatype": "NUMC",
            "length": 5,
            "compounding": ["FISCVARNT"],
            "include_texts": False,
            "include_hierarchy": True,
            "strict_mirror": True,
        },
    )
    assert comp_hier.status_code == 200
    csn_hier = comp_hier.json()["csn"]
    defs_hier = csn_hier["definitions"]
    assert "0FISCQRT" in defs_hier and "0FISCQRT_HIER" in defs_hier
    assert defs_hier["0FISCQRT"]["elements"]["_Hierarchy"]["type"] == "cds.Association"
    assert defs_hier["0FISCQRT"]["elements"]["_Hierarchy"]["target"] == "0FISCQRT_HIER"
    hier_elems = defs_hier["0FISCQRT_HIER"]["elements"]
    assert hier_elems["VALID_FROM"]["@EndUserText.label"] == "Valid From Date"
    assert hier_elems["VALID_TO"]["@EndUserText.label"] == "Valid To Date"

    val = client.post("/api/v1/generate/validate", json={"tech_name": "0FISCQRT", "csn": csn_hier, "sql": ""})
    assert val.status_code == 200 and val.json()["valid"] is True


def test_phase2_bwmt_xml_import_for_hcpr_and_bex_query(isolated_client):
    client, _ = isolated_client
    hcpr_xml = """<?xml version="1.0" encoding="utf-8"?>
    <hcpr:CompositeProvider xmlns:hcpr="http://www.sap.com/bw/modeling/hcpr"
        name="ZCP_XML_TEST" description="Real Imported HCPR" externalHanaView="true" reusable="true">
      <scenario>
        <join id="JOIN_MAIN" joinType="LEFT_OUTER">
          <partProvider name="ZBW_POIT"/>
          <partProvider name="0BPCDRVMBR"/>
          <condition leftField="EBELN" rightField="EBELN"/>
          <element name="EBELN" type="NUMC" length="11" isKey="true" label="Purchasing Doc"/>
          <element name="MENGE" type="QUAN" length="7" decimals="2" label="Order Qty"/>
        </join>
      </scenario>
    </hcpr:CompositeProvider>"""
    imp_h = client.post("/api/v1/scan/import-bwmt-xml", json={"object_type": "COMPOSITE_PROVIDER", "xml_content": hcpr_xml})
    assert imp_h.status_code == 200
    assert imp_h.json()["tech_name"] == "ZCP_XML_TEST"

    bex_xml = """<?xml version="1.0" encoding="utf-8"?>
    <query:Query xmlns:query="http://www.sap.com/bw/modeling/ele"
        name="ZQ_XML_TEST" description="Real Imported BEx Query" infoProvider="ZCP_XML_TEST">
      <rows><characteristic name="EBELN" label="Purchasing Doc"/></rows>
      <freeCharacteristics><characteristic name="MATNR"/></freeCharacteristics>
      <keyFigures>
        <keyFigure name="MENGE" label="Order Qty"/>
        <calculatedKeyFigure name="CKF_VAL" label="Extended Qty" formula="ZCP_XML_TEST-MENGE * 10"/>
      </keyFigures>
      <variables><variable name="P_DOC" infoObject="EBELN" processing="MANUAL" mandatory="true" defaultValue="4500000001"/></variables>
    </query:Query>"""
    imp_q = client.post("/api/v1/scan/import-bwmt-xml", json={"object_type": "BEX_QUERY", "xml_content": bex_xml})
    assert imp_q.status_code == 200
    q_meta = imp_q.json()["metadata"]
    assert q_meta["infoprovider"] == "ZCP_XML_TEST"
    assert len(q_meta["key_figures"]) == 2

    bad_xml = client.post("/api/v1/scan/import-bwmt-xml", json={"object_type": "AUTO", "xml_content": "<invalid>bad"})
    assert bad_xml.status_code == 400


def test_phase2_live_backed_hcpr_and_bex_self_contained_csn(isolated_client):
    client, mgr = isolated_client
    # Reject unknown non-existent PartProvider
    bad_hcpr = client.post(
        "/api/v1/generate/flow/composite-provider/create",
        json={"tech_name": "ZCP_BAD", "operation": "PROJECTION", "sources": ["NON_EXISTENT_ADSO"]},
    )
    assert bad_hcpr.status_code == 400

    # Create HCPR strictly over existing ZBW_POIT ADSO
    mk_hcpr = client.post(
        "/api/v1/generate/flow/composite-provider/create",
        json={"tech_name": "ZCP_REAL_POIT", "description": "Live ZBW_POIT CP", "operation": "PROJECTION", "sources": ["ZBW_POIT"]},
    )
    assert mk_hcpr.status_code == 200

    comp_hcpr = client.post(
        "/api/v1/generate/flow/composite-provider/compile",
        json={
            "tech_name": "ZCP_REAL_POIT",
            "target_name": "ZCP_REAL_POIT",
            "bundle_dependencies": True,
            "strict_associations": True,
            "tree": mk_hcpr.json()["tree"],
        },
    )
    assert comp_hcpr.status_code == 200
    hcpr_csn = comp_hcpr.json()["csn"]
    # Self-contained: ZCP_REAL_POIT #CUBE + ZBW_POIT #FACT bundled together
    assert "ZCP_REAL_POIT" in hcpr_csn["definitions"]
    assert "ZBW_POIT" in hcpr_csn["definitions"]
    # Exact field types inherited from ZBW_POIT instead of CHAR(30)
    assert hcpr_csn["definitions"]["ZCP_REAL_POIT"]["elements"]["MATNR"]["length"] == 18
    assert hcpr_csn["definitions"]["ZCP_REAL_POIT"]["elements"]["INFNR"]["length"] == 11
    assert hcpr_csn["definitions"]["ZCP_REAL_POIT"]["elements"]["MENGE"]["precision"] == 7
    assert hcpr_csn["definitions"]["ZCP_REAL_POIT"]["elements"]["MENGE"]["scale"] == 2

    val_h = client.post("/api/v1/generate/validate", json={"tech_name": "ZCP_REAL_POIT", "csn": hcpr_csn, "sql": comp_hcpr.json()["sql"]})
    assert val_h.status_code == 200 and val_h.json()["valid"] is True

    # Create BEx Query directly over ZCP_REAL_POIT
    mk_bex = client.post(
        "/api/v1/generate/flow/bex-query/create",
        json={"tech_name": "ZQ_REAL_POIT", "description": "Live Query on ZCP_REAL_POIT", "infoprovider": "ZCP_REAL_POIT"},
    )
    assert mk_bex.status_code == 200
    bex_anat = mk_bex.json()
    assert bex_anat["infoprovider"] == "ZCP_REAL_POIT"

    comp_bex = client.post(
        "/api/v1/generate/flow/bex-query/compile",
        json={
            "tech_name": "ZQ_REAL_POIT",
            "target_name": "ZQ_REAL_POIT_AM",
            "infoprovider": "ZCP_REAL_POIT",
            "bundle_dependencies": True,
            "rows": bex_anat["rows"],
            "key_figures": bex_anat["key_figures"],
            "variables": [],
        },
    )
    assert comp_bex.status_code == 200
    bex_csn = comp_bex.json()["csn"]
    # Self-contained Analytic Model + ZCP_REAL_POIT + ZBW_POIT
    assert "ZQ_REAL_POIT_AM" in bex_csn["definitions"]
    assert "ZCP_REAL_POIT" in bex_csn["definitions"]
    assert "ZBW_POIT" in bex_csn["definitions"]
    val_q = client.post("/api/v1/generate/validate", json={"tech_name": "ZQ_REAL_POIT", "csn": bex_csn, "sql": ""})
    assert val_q.status_code == 200 and val_q.json()["valid"] is True

    # Missing @Analytics.baseModel must fail Pre-Import Gate
    broken_am = {
        "$schema": "https://sap.com/csn/v1",
        "definitions": {
            "BROKEN_AM": {
                "kind": "entity",
                "@Analytics.dataCategory": "#CUBE",
                "@Analytics.analyticModel": True,
                "@Analytics.baseModel": "MISSING_PROVIDER",
                "elements": {"REC": {"type": "cds.Integer", "@Analytics.Measure": True}},
            }
        },
    }
    val_bad_am = client.post("/api/v1/generate/validate", json={"tech_name": "BROKEN_AM", "csn": broken_am, "sql": ""})
    assert val_bad_am.status_code == 200 and val_bad_am.json()["valid"] is False
