"""Unit & API Tests for Live BW Parser Fixes (xsi:type, PK Inheritance), Explorer Tree & Unified Scenario Bundle."""

import pytest
from fastapi.testclient import TestClient

from api.dependencies import get_db
from api.main import app
from extractors.bw_dict_parser import reconstruct_from_dictionary_snapshot
from extractors.bwmt_xml_parser import parse_hcpr_xml
from repository.db_manager import RepositoryManager


@pytest.fixture
def explorer_repo(tmp_path):
    mgr = RepositoryManager(db_path=str(tmp_path / "test_explorer.db"), use_duckdb=False)
    snap = {
        "RSDAREA": [{"INFOAREA": "ZAIS_BW", "INFOAREA_P": ""}],
        "RSDAREAT": [{"LANGU": "E", "INFOAREA": "ZAIS_BW", "TXTLG": "BW Common Object"}],
        "RSOADSO": [
            {
                "ADSONM": "ZBW_POIT",
                "INFOAREA": "ZAIS_BW",
                "WRITE_CHANGELOG": "",
                "XML_UI": (
                    '<?xml version="1.0" encoding="utf-8"?>'
                    '<adso:dataStore name="ZBW_POIT" xmlns:adso="http://www.sap.com/bw/modeling/adso.ecore" '
                    'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
                    '<element xsi:type="adso:AdsoElement" name="EBELN"><inlineType name="NUMC" length="11"/></element>'
                    '<element xsi:type="adso:AdsoElement" name="MENGE"><inlineType name="QUAN" length="7" scale="2"/></element>'
                    '<element xsi:type="adso:AdsoElement" name="MEINS"><inlineType name="UNIT" length="3"/></element>'
                    '<keyElement>#///EBELN</keyElement>'
                    '</adso:dataStore>'
                ),
            }
        ],
        "RSOHCPR": [
            {
                "HCPRNM": "ZCP_EKPO",
                "INFOAREA": "ZAIS_BW",
                "XML_UI": (
                    '<?xml version="1.0" encoding="utf-8"?>'
                    '<Composite:compositeView name="ZCP_EKPO" defaultNode="#///U1" '
                    'xmlns:Composite="http://www.sap.com/bw/modeling/CompositeModel.ecore" '
                    'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
                    'xmlns:BwCore="http://www.sap.com/bw/modeling/BwCore.ecore" '
                    'xmlns:Type="http://www.sap.com/ndb/DataModelType.ecore" '
                    'xmlns:View="http://www.sap.com/ndb/ViewModelView.ecore">'
                    '<viewNode xsi:type="View:Union" name="U1">'
                    '<element xsi:type="BwCore:BwElement" name="EBELN" dimension="#///__NON_KEY"><inlineType name="NUMC" length="11"/></element>'
                    '<element xsi:type="BwCore:BwElement" name="MENGE"><inlineType name="QUAN" precision="7" scale="2"/></element>'
                    '<element xsi:type="BwCore:BwElement" name="MEINS" infoObjectName="0UNIT"/>'
                    '<input alias="U1.ADSO.1"><entity>ZBW_POIT.composite#//</entity>'
                    '<mapping xsi:type="Type:ElementMapping" targetName="EBELN" sourceName="4ZBW_POIT-EBELN"/>'
                    '</input></viewNode></Composite:compositeView>'
                ),
            }
        ],
        "RSOHCPRT": [{"HCPRNM": "ZCP_EKPO", "COLNAME": "", "DESCRIPTION": "Purchase CP"}],
        "RSRREPDIR": [
            {"COMPID": "ZBW_Q001", "COMPUID": "U_Q1", "INFOCUBE": "ZCP_EKPO", "COMPTYPE": "REP"},
            {"COMPID": "2C_STD_QUERY", "COMPUID": "U_STD", "INFOCUBE": "ZCP_EKPO", "COMPTYPE": "REP"},
        ],
        "RSZELTDIR": [
            {"ELTUID": "U_Q1", "DEFTP": "REP", "MAPNAME": "ZBW_Q001"},
            {"ELTUID": "U_ROW", "DEFTP": "SEL"},
            {"ELTUID": "U_COL", "DEFTP": "STR"},
            {"ELTUID": "U_K1", "DEFTP": "SEL", "MAPNAME": "MENGE"},
        ],
        "RSZELTTXT": [{"ELTUID": "U_Q1", "TXTLG": "Purchase Query"}],
        "RSZELTXREF": [
            {"SELTUID": "U_Q1", "TELTUID": "U_ROW", "LAYTP": "ROW", "POSN": 1, "INFOCUBE": "ZCP_EKPO"},
            {"SELTUID": "U_Q1", "TELTUID": "U_COL", "LAYTP": "COL", "POSN": 2, "INFOCUBE": "ZCP_EKPO"},
            {"SELTUID": "U_COL", "TELTUID": "U_K1", "LAYTP": "NIL", "POSN": 1, "INFOCUBE": "ZCP_EKPO"},
        ],
        "RSZSELECT": [{"ELTUID": "U_ROW", "IOBJNM": "4ZCP_EKPO-EBELN"}],
        "RSZRANGE": [{"ELTUID": "U_K1", "IOBJNM": "1KYFNM", "LOW": "4ZCP_EKPO-MENGE"}],
        "RSDS": [{"DATASOURCE": "EKPO_ITEM", "LOGSYS": "FILE", "APPLNM": "ZAIS_BW", "DELTA": ""}],
        "RSDST": [{"DATASOURCE": "EKPO_ITEM", "TXTLG": "PO Items Extract"}],
        "RSDSSEGFD": [{"DATASOURCE": "EKPO_ITEM", "POSIT": 1, "FIELDNM": "EBELN", "DATATYPE": "NUMC", "LENG": 11, "DECIMALS": 0, "KEYFIELD": "X"}],
        "RSTRAN": [{"TRANID": "T1", "SOURCENAME": "EKPO_ITEM", "TARGETNAME": "ZBW_POIT", "SOURCETYPE": "RSDS", "TARGETTYPE": "ADSO"}],
        "RSTRANRULE": [{"TRANID": "T1", "RULEID": 1, "RULETYPE": "DIRECT"}],
        "RSTRANFIELD": [
            {"TRANID": "T1", "RULEID": 1, "PARAMTYPE": "0", "FIELDNM": "EBELN"},
            {"TRANID": "T1", "RULEID": 1, "PARAMTYPE": "1", "FIELDNM": "EBELN"},
        ],
        "RSBKDTP": [{"DTP": "DTP_1", "SRC": "EKPO_ITEM", "SRCTP": "DTASRC", "TGT": "ZBW_POIT", "TGTTP": "ADSO"}],
        "RSPCCHAIN": [{"CHAIN_ID": "ZPC_PO", "TYPE": "TRIGGER", "VARIANTE": "DTP_1", "LNR": 1}],
        "RSPCCHAINT": [{"CHAIN_ID": "ZPC_PO", "TXTLG": "PO Daily Chain"}],
    }
    res = reconstruct_from_dictionary_snapshot(snap)
    for o in res["objects"]:
        mgr.insert_object(
            tech_name=o["tech_name"],
            object_type=o["object_type"],
            description=o["description"],
            complexity_score=o["complexity_score"],
            migration_path=o["migration_path"],
            raw_metadata=o["raw_metadata"],
        )
    mgr.insert_object(
        tech_name="0UNIT",
        object_type="INFOOBJECT",
        description="Unit of Measure",
        migration_path="Path 2",
        raw_metadata={"tech_name": "0UNIT", "io_type": "UNI", "datatype": "UNIT", "length": 3, "decimals": 0},
    )
    for s, t, dt in res["dependencies"]:
        if mgr.get_object(s) and mgr.get_object(t):
            mgr.insert_dependency(s, t, dt)
    yield mgr
    mgr.close()


def test_xsi_type_excluded_and_pk_inherited_from_adso(explorer_repo):
    cp_obj = explorer_repo.get_object("ZCP_EKPO")
    fmap = {f["name"]: f for f in cp_obj["raw_metadata"]["fields"]}
    # Must resolve 0UNIT -> UNIT(3), never BWCORE:BWELEMENT(30)
    assert fmap["MEINS"]["type"] == "UNIT"
    assert fmap["MEINS"]["length"] == 3
    # Primary key inherited from ZBW_POIT despite __NON_KEY on HCPR
    assert fmap["EBELN"]["is_key"] is True

    # Also test CURRENCY -> CUKY(5) directly in parse_hcpr_xml
    hcpr_curr = parse_hcpr_xml(
        '<Composite:compositeView name="ZSO" defaultNode="#///U1" xmlns:Composite="http://www.sap.com/bw/modeling/CompositeModel.ecore" '
        'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xmlns:BwCore="http://www.sap.com/bw/modeling/BwCore.ecore" '
        'xmlns:View="http://www.sap.com/ndb/ViewModelView.ecore"><viewNode xsi:type="View:Union" name="U1">'
        '<element xsi:type="BwCore:BwElement" name="CURRENCY" infoObjectName="0CURRENCY"/></viewNode></Composite:compositeView>'
    )
    assert hcpr_curr["fields"][0]["type"] == "CUKY"
    assert hcpr_curr["fields"][0]["length"] == 5


def test_explorer_tree_and_unified_scenario_bundle_api(explorer_repo):
    app.dependency_overrides[get_db] = lambda: explorer_repo
    try:
        client = TestClient(app)

        # Default explorer tree hides 2C* standard queries and groups ZAIS_BW cleanly
        tree_def = client.get("/api/v1/repository/explorer-tree?include_standard=false")
        assert tree_def.status_code == 200
        tj = tree_def.json()
        assert tj["standard_queries_hidden"] == 1
        ia_zais = next(ia for ia in tj["infoareas"] if ia["infoarea"] == "ZAIS_BW")
        sc_names = [s["root_object"] for s in ia_zais["scenarios"]]
        assert "ZBW_Q001" in sc_names
        assert "2C_STD_QUERY" not in sc_names
        assert "0UNIT" in tj["referenced_infoobjects"]
        assert tj["total_objects"] == len(tj["all_objects"])
        assert len(tj["all_objects"]) >= 4
        all_names = {o["tech_name"] for o in tj["all_objects"]}
        assert {"ZBW_Q001", "ZCP_EKPO", "ZBW_POIT", "EKPO_ITEM"}.issubset(all_names)
        assert "2C_STD_QUERY" not in all_names

        # Optional toggle exposes 2C* standard queries
        tree_all = client.get("/api/v1/repository/explorer-tree?include_standard=true").json()
        assert tree_all["standard_queries_hidden"] == 0

        # Flow diagram bridges EKPO_ITEM -> TR_EKPO_ITEM_ZBW_POIT -> ZBW_POIT -> U1 -> ZCP_EKPO -> ZBW_Q001
        flow = client.get("/api/v1/graph/flow/ZBW_Q001").json()
        kinds = {n["node_kind"] for n in flow["nodes"]}
        assert {"DATASOURCE", "TRANSFORMATION", "ADSO", "COMPOSITE_PROVIDER", "BEX_QUERY"}.issubset(kinds)

        # Unified Scenario Bundle compiles & validates InfoObject + ADSO + CP + Analytic Model with Option B propagation
        bnd = client.post(
            "/api/v1/generate/scenario/bundle",
            json={
                "root_tech_name": "ZBW_Q001",
                "adso_overrides": {
                    "ZBW_POIT": {
                        "target_name": "ZBW_POIT",
                        "fields": [
                            {"include": True, "source_name": "EBELN", "name": "PURCHASE_ORDER_ID", "type": "NUMC", "length": 11, "is_key": True},
                            {"include": True, "source_name": "MENGE", "name": "MENGE", "type": "QUAN", "length": 7, "decimals": 2},
                            {"include": True, "source_name": "MEINS", "name": "MEINS", "type": "UNIT", "length": 3},
                        ],
                    }
                },
            },
        )
        assert bnd.status_code == 200
        bdata = bnd.json()
        assert bdata["validation"]["valid"] is True
        defs = bdata["csn"]["definitions"]
        assert bdata["csn"]["$version"] == "2.0"
        assert {"0UNIT", "ZBW_POIT", "ZCP_EKPO", "ZBW_Q001"}.issubset(defs.keys())
        assert "PURCHASE_ORDER_ID" in defs["ZCP_EKPO"]["elements"]
        assert "PURCHASE_ORDER_ID" in defs["ZBW_POIT"]["elements"]
        assert defs["ZBW_Q001"]["kind"] == "entity"
        assert defs["ZBW_Q001"]["@Analytics.dataCategory"] == "#CUBE"
        assert defs["ZBW_Q001"]["@Analytics.analyticModel"] is True
        assert defs["ZBW_Q001"]["query"]["SELECT"]["from"]["ref"] == ["ZCP_EKPO"]
        assert bdata["analytic_model_cli_csn"]["definitions"]["ZBW_Q001"]["kind"] == "analyticModel"
        assert not bdata["sql"].lstrip().upper().startswith("WITH")

        # Full PR chain with DataSource -> TR -> InfoSource -> TR -> ADSO -> CP -> BEx + InfoObject closure
        explorer_repo.insert_object(
            tech_name="0MATERIAL",
            object_type="INFOOBJECT",
            description="Material",
            migration_path="Path 2",
            raw_metadata={"io_type": "CHA", "datatype": "CHAR", "length": 18, "has_texts": True},
        )
        explorer_repo.insert_object(
            tech_name="ZSAM_EBAN_DS",
            object_type="DATASOURCE",
            description="PR DataSource",
            migration_path="Path 1",
            raw_metadata={"tech_name": "ZSAM_EBAN_DS", "object_type": "DATASOURCE", "fields": []},
        )
        explorer_repo.insert_object(
            tech_name="ZSAM_PR_IS01",
            object_type="INFOSOURCE",
            description="PR InfoSource",
            migration_path="Path 1",
            raw_metadata={"tech_name": "ZSAM_PR_IS01", "object_type": "INFOSOURCE", "fields": []},
        )
        explorer_repo.insert_object(
            tech_name="TR_ZSAM_EBAN_DS_ZSAM_PR_IS01",
            object_type="TRANSFORMATION",
            description="TR DS->IS",
            migration_path="Path 3",
            raw_metadata={
                "tech_name": "TR_ZSAM_EBAN_DS_ZSAM_PR_IS01",
                "source_provider": "ZSAM_EBAN_DS",
                "target_provider": "ZSAM_PR_IS01",
                "mappings": [
                    {"rule_type": "DIRECT", "source_fields": ["BANFN"], "target_fields": ["BANFN"]},
                    {"rule_type": "DIRECT", "source_fields": ["MATNR"], "target_fields": ["MATNR"]},
                    {"rule_type": "DIRECT", "source_fields": ["MENGE"], "target_fields": ["MENGE"]},
                ],
            },
        )
        explorer_repo.insert_object(
            tech_name="TR_ZSAM_PR_IS01_ZSAM_PR01",
            object_type="TRANSFORMATION",
            description="TR IS->ADSO",
            migration_path="Path 3",
            raw_metadata={
                "tech_name": "TR_ZSAM_PR_IS01_ZSAM_PR01",
                "source_provider": "ZSAM_PR_IS01",
                "target_provider": "ZSAM_PR01",
                "mappings": [
                    {"rule_type": "DIRECT", "source_fields": ["BANFN"], "target_fields": ["BANFN"]},
                    {"rule_type": "DIRECT", "source_fields": ["MATNR"], "target_fields": ["MATNR"]},
                    {"rule_type": "DIRECT", "source_fields": ["MENGE"], "target_fields": ["MENGE"]},
                ],
            },
        )
        explorer_repo.insert_object(
            tech_name="ZSAM_PR01",
            object_type="ADSO",
            description="PR ADSO",
            migration_path="Path 4",
            raw_metadata={
                "adso_type": "STANDARD",
                "infoarea": "ZSAM_MM_PR",
                "fields": [
                    {"name": "BANFN", "type": "CHAR", "length": 10, "is_key": True},
                    {"name": "MATNR", "type": "CHAR", "length": 18, "infoobject": "0MATERIAL"},
                    {"name": "MENGE", "type": "QUAN", "length": 13, "decimals": 3},
                ],
            },
        )
        explorer_repo.insert_object(
            tech_name="ZSAM_PR_CP",
            object_type="COMPOSITE_PROVIDER",
            description="PR CP",
            migration_path="Path 5",
            raw_metadata={
                "infoarea": "ZSAM_MM_PR",
                "sources": ["ZSAM_PR01"],
                "tree": {
                    "id": "U1",
                    "operation": "UNION",
                    "branches": [{"id": "B1", "operation": "SOURCE", "source": "ZSAM_PR01"}],
                    "fields": [
                        {"name": "BANFN", "type": "CHAR", "length": 10, "is_key": True},
                        {"name": "MATNR", "type": "CHAR", "length": 18},
                        {"name": "MENGE", "type": "QUAN", "length": 13, "decimals": 3},
                    ],
                },
            },
        )
        explorer_repo.insert_object(
            tech_name="ZSAM_PR_Q01",
            object_type="BEX_QUERY",
            description="PR Query",
            migration_path="Path 6",
            raw_metadata={
                "infoarea": "ZSAM_MM_PR",
                "infoprovider": "ZSAM_PR_CP",
                "rows": [{"name": "BANFN"}, {"name": "MATNR"}],
                "key_figures": [{"tech_name": "MENGE", "kf_type": "BASE"}],
            },
        )
        explorer_repo.insert_dependency("ZSAM_EBAN_DS", "ZSAM_PR_IS01", "DATA_FLOW")
        explorer_repo.insert_dependency("ZSAM_PR_IS01", "ZSAM_PR01", "DATA_FLOW")
        explorer_repo.insert_dependency("ZSAM_PR01", "ZSAM_PR_CP", "PROVIDES_DATA_TO")
        explorer_repo.insert_dependency("ZSAM_PR_CP", "ZSAM_PR_Q01", "QUERIED_BY")

        pr_bnd = client.post("/api/v1/generate/scenario/bundle", json={"root_tech_name": "ZSAM_PR_Q01"}).json()
        assert pr_bnd["validation"]["valid"] is True
        assert pr_bnd["main_view_name"] == "MAIN_VIEW_ZSAM_PR_Q01"
        pr_defs = pr_bnd["csn"]["definitions"]
        assert "MAIN_VIEW_ZSAM_PR_Q01" in pr_defs
        ds_bnd = client.post("/api/v1/generate/scenario/bundle", json={"root_tech_name": "ZSAM_EBAN_DS"}).json()
        assert ds_bnd["validation"]["valid"] is True and ds_bnd["main_view_name"] == "MAIN_VIEW_ZSAM_EBAN_DS"
        is_bnd = client.post("/api/v1/generate/scenario/bundle", json={"root_tech_name": "ZSAM_PR_IS01"}).json()
        assert is_bnd["validation"]["valid"] is True and is_bnd["main_view_name"] == "MAIN_VIEW_ZSAM_PR_IS01"
        assert {
            "0MATERIAL",
            "ZSAM_EBAN_DS",
            "ZSAM_PR_IS01",
            "V_ZSAM_EBAN_DS_TO_ZSAM_PR_IS01",
            "V_ZSAM_PR_IS01_TO_ZSAM_PR01",
            "ZSAM_PR01",
            "ZSAM_PR_CP",
            "ZSAM_PR_Q01",
        }.issubset(pr_defs.keys())
        assert {"BANFN", "MATNR", "MENGE"}.issubset(pr_defs["ZSAM_EBAN_DS"]["elements"].keys())
        assert {"BANFN", "MATNR", "MENGE"}.issubset(pr_defs["ZSAM_PR_IS01"]["elements"].keys())

        # Validate MUST fail when a View references a missing source entity or missing column
        bad_csn = {
            "$version": "2.0",
            "definitions": {
                "V_BROKEN": {
                    "kind": "entity",
                    "@Analytics.dataCategory": "#CUBE",
                    "elements": {"BANFN": {"key": True, "type": "cds.String", "length": 10}},
                    "query": {"SELECT": {"from": {"ref": ["MISSING_DS"]}, "columns": [{"ref": ["BANFN"]}]}},
                }
            },
        }
        bad_val = client.post("/api/v1/generate/validate", json={"tech_name": "V_BROKEN", "csn": bad_csn, "sql": ""}).json()
        assert bad_val["valid"] is False

        # Validate MUST fail when an entity has empty elements: {}
        empty_csn = {
            "$version": "2.0",
            "definitions": {
                "ZEMPTY_ADSO": {
                    "kind": "entity",
                    "@Analytics.dataCategory": "#FACT",
                    "elements": {},
                }
            },
        }
        empty_val = client.post("/api/v1/generate/validate", json={"tech_name": "ZEMPTY_ADSO", "csn": empty_csn, "sql": ""}).json()
        assert empty_val["valid"] is False
        pk_chk = next(c for c in empty_val["checks"] if c["name"] == "Primary Key Integrity")
        assert pk_chk["passed"] is False
    finally:
        app.dependency_overrides.clear()


def test_colliding_adso_datasource_schema_and_future_pull(explorer_repo):
    """Ensure colliding ADSOs (datasource_schema, empty fields, INT1, no keys) & empty-XML_UI pulls pass CSN v2.0."""
    app.dependency_overrides[get_db] = lambda: explorer_repo
    try:
        client = TestClient(app)
        # 1. Colliding ADSO like ZBW_EKPO: object_type=ADSO with empty fields and datasource_schema (all is_key=False, INT1)
        explorer_repo.insert_object(
            tech_name="ZBW_EKPO",
            object_type="ADSO",
            description="Purchase",
            migration_path="Path 4",
            raw_metadata={
                "tech_name": "ZBW_EKPO",
                "object_type": "DATASOURCE",
                "fields": [],
                "datasource_schema": [
                    {"name": "EBELN", "type": "NUMC", "length": 11, "decimals": 0, "is_key": False},
                    {"name": "EBELP", "type": "INT1", "length": 3, "decimals": 0, "is_key": False},
                    {"name": "AEDAT", "type": "DATS", "length": 8, "decimals": 0, "is_key": False},
                    {"name": "MENGE", "type": "QUAN", "length": 7, "decimals": 2, "is_key": False},
                ],
            },
        )
        explorer_repo.insert_object(
            tech_name="ZAIS_ZEKPO",
            object_type="DATASOURCE",
            description="EKPO DataSource",
            migration_path="Path 1",
            raw_metadata={
                "tech_name": "ZAIS_ZEKPO",
                "object_type": "DATASOURCE",
                "fields": [
                    {"name": "EBELN", "type": "NUMC", "length": 11, "decimals": 0, "is_key": False},
                    {"name": "EBELP", "type": "INT1", "length": 3, "decimals": 0, "is_key": False},
                    {"name": "MENGE", "type": "QUAN", "length": 7, "decimals": 2, "is_key": False},
                ],
            },
        )
        explorer_repo.insert_object(
            tech_name="ZAIS_EKPO",
            object_type="ADSO",
            description="EKPO Purchase data",
            migration_path="Path 4",
            raw_metadata={
                "tech_name": "ZAIS_EKPO",
                "object_type": "ADSO",
                "keys": ["EBELN", "EBELP"],
                "fields": [
                    {"name": "EBELN", "type": "NUMC", "length": 11, "decimals": 0, "is_key": True},
                    {"name": "EBELP", "type": "INT2", "length": 5, "decimals": 0, "is_key": True},
                    {"name": "AEDAT", "type": "CHAR", "length": 10, "decimals": 0, "is_key": False},
                    {"name": "MENGE", "type": "QUAN", "length": 13, "decimals": 3, "is_key": False},
                ],
            },
        )
        explorer_repo.insert_object(
            tech_name="TR_ZAIS_ZEKPO_ZBW_EKPO",
            object_type="TRANSFORMATION",
            description="ZAIS_ZEKPO -> ZBW_EKPO",
            migration_path="Path 3",
            raw_metadata={
                "tech_name": "TR_ZAIS_ZEKPO_ZBW_EKPO",
                "source_provider": "ZAIS_ZEKPO",
                "target_provider": "ZBW_EKPO",
                "mappings": [
                    {"rule_type": "DIRECT", "source_fields": ["EBELN"], "target_fields": ["EBELN"]},
                    {"rule_type": "DIRECT", "source_fields": ["EBELP"], "target_fields": ["EBELP"]},
                    {"rule_type": "DIRECT", "source_fields": ["MENGE"], "target_fields": ["MENGE"]},
                ],
            },
        )
        explorer_repo.insert_object(
            tech_name="TR_ZBW_EKPO_ZAIS_EKPO",
            object_type="TRANSFORMATION",
            description="ZBW_EKPO -> ZAIS_EKPO",
            migration_path="Path 3",
            raw_metadata={
                "tech_name": "TR_ZBW_EKPO_ZAIS_EKPO",
                "source_provider": "ZBW_EKPO",
                "target_provider": "ZAIS_EKPO",
                "mappings": [
                    {"rule_type": "DIRECT", "source_fields": ["EBELN"], "target_fields": ["EBELN"]},
                    {"rule_type": "DIRECT", "source_fields": ["EBELP"], "target_fields": ["EBELP"]},
                    {"rule_type": "DIRECT", "source_fields": ["AEDAT"], "target_fields": ["AEDAT"]},
                    {"rule_type": "DIRECT", "source_fields": ["MENGE"], "target_fields": ["MENGE"]},
                    {"rule_type": "FORMULA", "source_fields": [], "target_fields": ["CALC_FLAG"], "formula_expr": "'OK'"},
                ],
            },
        )
        explorer_repo.insert_dependency("ZAIS_ZEKPO", "ZBW_EKPO", "DATA_FLOW")
        explorer_repo.insert_dependency("ZBW_EKPO", "ZAIS_EKPO", "DATA_FLOW")

        bnd = client.post("/api/v1/generate/scenario/bundle", json={"root_tech_name": "ZAIS_EKPO"}).json()
        assert bnd["validation"]["valid"] is True, bnd["validation"]
        defs = bnd["csn"]["definitions"]
        assert defs["ZBW_EKPO"]["elements"]["EBELN"]["key"] is True
        assert defs["ZBW_EKPO"]["elements"]["EBELP"]["key"] is True
        assert defs["ZBW_EKPO"]["elements"]["EBELP"]["type"] == "cds.Integer"
        assert defs["ZBW_EKPO"]["elements"]["AEDAT"]["type"] == "cds.Date"
        assert defs["ZAIS_ZEKPO"]["elements"]["MENGE"]["precision"] == 13
        assert defs["ZAIS_ZEKPO"]["elements"]["MENGE"]["scale"] == 3
        assert defs["V_ZAIS_ZEKPO_TO_ZBW_EKPO"]["elements"]["MENGE"]["precision"] == 13
        assert defs["V_ZAIS_ZEKPO_TO_ZBW_EKPO"]["elements"]["MENGE"]["scale"] == 3
        assert defs["ZBW_EKPO_CHANGELOG"]["elements"]["EBELN"]["key"] is True
        assert "MENGE" in defs["ZBW_EKPO_CHANGELOG"]["elements"]

        bnd_inb = client.post(
            "/api/v1/generate/scenario/bundle",
            json={"root_tech_name": "ZAIS_EKPO", "adso_overrides": {"ZBW_EKPO": {"include_inbound": True}}, "save_mappings": False},
        ).json()
        assert bnd_inb["validation"]["valid"] is True
        assert "MENGE" in bnd_inb["csn"]["definitions"]["ZBW_EKPO_INBOUND"]["elements"]

        # 2. Simulated future live pull: RSOADSO with empty XML_UI + RSDS collision + RSTRAN
        snap = {
            "RSOADSO": [{"ADSONM": "ZNEW_COLLIDE", "INFOAREA": "ZAIS_BW", "WRITE_CHANGELOG": "X", "XML_UI": ""}],
            "RSDS": [{"DATASOURCE": "ZNEW_COLLIDE", "LOGSYS": "S21", "APPLNM": "ZAIS_BW"}],
            "RSDSSEGFD": [
                {"DATASOURCE": "ZNEW_COLLIDE", "POSIT": 1, "FIELDNM": "DOC_ID", "DATATYPE": "CHAR", "LENG": 10, "KEYFIELD": "X"},
                {"DATASOURCE": "ZNEW_COLLIDE", "POSIT": 2, "FIELDNM": "SEQ_NO", "DATATYPE": "INT1", "LENG": 3, "KEYFIELD": ""},
            ],
        }
        rec = reconstruct_from_dictionary_snapshot(snap)
        adso = next(o for o in rec["objects"] if o["tech_name"] == "ZNEW_COLLIDE")
        assert adso["object_type"] == "ADSO"
        assert [f["name"] for f in adso["raw_metadata"]["fields"]] == ["DOC_ID", "SEQ_NO"]
        assert adso["raw_metadata"]["keys"] == ["DOC_ID"]

        # 3. Universal MAIN_VIEW_<OBJECT> across InfoObject, DataSource, Transformation, ADSO, CP, BEx Query, New Pull & Master Bundle
        explorer_repo.insert_object(
            tech_name=adso["tech_name"],
            object_type=adso["object_type"],
            description=adso["description"],
            complexity_score=adso["complexity_score"],
            migration_path=adso["migration_path"],
            raw_metadata=adso["raw_metadata"],
        )
        for root_obj, expected_mv in [
            ("0UNIT", "MAIN_VIEW_0UNIT"),
            ("EKPO_ITEM", "MAIN_VIEW_EKPO_ITEM"),
            ("TR_ZBW_EKPO_ZAIS_EKPO", "MAIN_VIEW_TR_ZBW_EKPO_ZAIS_EKPO"),
            ("ZAIS_EKPO", "MAIN_VIEW_ZAIS_EKPO"),
            ("ZCP_EKPO", "MAIN_VIEW_ZCP_EKPO"),
            ("ZBW_Q001", "MAIN_VIEW_ZBW_Q001"),
            ("ZNEW_COLLIDE", "MAIN_VIEW_ZNEW_COLLIDE"),
        ]:
            mv_bnd = client.post("/api/v1/generate/scenario/bundle", json={"root_tech_name": root_obj}).json()
            assert mv_bnd["validation"]["valid"] is True, (root_obj, mv_bnd)
            assert mv_bnd["main_view_name"] == expected_mv
            mv_def = mv_bnd["csn"]["definitions"][expected_mv]
            assert mv_def["kind"] == "entity"
            assert mv_def["@Analytics.dataCategory"] == "#CUBE"
            assert "query" in mv_def
            if "SET" in mv_def["query"]:
                args = mv_def["query"]["SET"]["args"]
                assert "where" not in args[0]["SELECT"]
                assert all(a["SELECT"].get("where") == [{"val": 1}, "=", {"val": 0}] for a in args[1:])
                from_refs = {a["SELECT"]["from"]["ref"][0] for a in args}
                assert not any(mv_bnd["csn"]["definitions"].get(r, {}).get("kind") == "analyticModel" for r in from_refs)

        # Single-object endpoint & master bundle also emit MAIN_VIEW_*
        single_res = client.get("/api/v1/generate/object/ZAIS_EKPO").json()
        assert "MAIN_VIEW_ZAIS_EKPO" in single_res["csn"]["definitions"]
        from generators.bundle_exporter import DatasphereBundleExporter
        master_res = DatasphereBundleExporter(explorer_repo).build_master_bundle(output_file=None)
        assert "MAIN_VIEW_DATASPHERE_MASTER" in master_res["csn"]["definitions"]
    finally:
        app.dependency_overrides.clear()
