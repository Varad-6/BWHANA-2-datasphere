"""Unit tests for SAP BW 7.5 (SAP_BW 750) dictionary parser & real XML_UI reconstruction."""

from extractors.bw_dict_parser import generate_eclipse_hana_dump_sql, reconstruct_from_dictionary_snapshot
from extractors.bwmt_xml_parser import detect_and_parse_bwmt_xml, parse_adso_xml, parse_hcpr_xml


def test_parse_real_sap_bw75_composite_view_xml_multi_layer():
    xml_text = """<?xml version="1.0" encoding="utf-8"?>
    <Composite:compositeView schemaVersion="1.13" name="ZCP_MULTI" defaultNode="#///J1"
      xmlns:Composite="http://www.sap.com/bw/modeling/CompositeModel.ecore"
      xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
      xmlns:BwCore="http://www.sap.com/bw/modeling/BwCore.ecore"
      xmlns:Type="http://www.sap.com/ndb/DataModelType.ecore"
      xmlns:View="http://www.sap.com/ndb/ViewModelView.ecore">
      <viewNode xsi:type="View:Union" name="U1">
        <element xsi:type="BwCore:BwElement" name="EBELN"><inlineType name="NUMC" length="11"/></element>
        <element xsi:type="BwCore:BwElement" name="MENGE"><inlineType name="QUAN" precision="7" scale="2"/><unitCurrencyElement>#///U1/MEINS</unitCurrencyElement><semantics>QUA</semantics></element>
        <element xsi:type="BwCore:BwElement" name="MEINS" infoObjectName="0UNIT"/>
        <input xsi:type="Composite:CompositeInput" alias="U1.ADSO.1">
          <entity>ZBW_POIT.composite#//</entity>
          <mapping xsi:type="Type:ElementMapping" targetName="EBELN" sourceName="4ZBW_POIT-EBELN"/>
          <mapping xsi:type="Type:ElementMapping" targetName="MENGE" sourceName="4ZBW_POIT-MENGE"/>
          <mapping xsi:type="Type:ElementMapping" targetName="MEINS" sourceName="4ZBW_POIT-MEINS"/>
        </input>
      </viewNode>
      <viewNode xsi:type="View:Join" name="J1" joinType="LEFT_OUTER">
        <element xsi:type="BwCore:BwElement" name="EBELN"><inlineType name="NUMC" length="11"/></element>
        <element xsi:type="BwCore:BwElement" name="BUKRS"><inlineType name="CHAR" length="4"/></element>
        <element xsi:type="BwCore:BwElement" name="MENGE"><inlineType name="QUAN" precision="7" scale="2"/></element>
        <joinCondition leftElementName="EBELN" rightElementName="EBELN"/>
        <input xsi:type="Composite:CompositeInput" alias="L"><entity>#///U1</entity></input>
        <input xsi:type="Composite:CompositeInput" alias="R"><entity>ZBW_EKPO.composite#//</entity></input>
      </viewNode>
    </Composite:compositeView>
    """
    parsed = parse_hcpr_xml(xml_text)
    assert parsed["tech_name"] == "ZCP_MULTI"
    assert parsed["tree"]["operation"] == "JOIN"
    assert parsed["tree"]["join_type"] == "LEFT OUTER"
    assert parsed["tree"]["left"]["operation"] == "UNION"
    assert parsed["sources"] == ["ZBW_POIT", "ZBW_EKPO"]
    u_fields = {f["name"]: f for f in parsed["tree"]["left"]["fields"]}
    assert u_fields["MENGE"]["type"] == "QUAN"
    assert u_fields["MENGE"]["decimals"] == 2
    assert u_fields["MENGE"]["unit_ref"] == "MEINS"


def test_parse_real_sap_bw75_adso_xml():
    xml_text = """<?xml version="1.0" encoding="utf-8"?>
    <adso:dataStore name="ZBW_POIT" activateData="true" writeChangelog="true"
      xmlns:adso="http://www.sap.com/bw/modeling/adso.ecore"
      xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
      <element xsi:type="adso:AdsoElement" name="EBELN"><inlineType name="NUMC" length="11"/></element>
      <element xsi:type="adso:AdsoElement" name="MENGE"><inlineType name="QUAN" precision="7" scale="2"/></element>
      <key element="EBELN"/>
    </adso:dataStore>
    """
    adso = detect_and_parse_bwmt_xml(xml_text)
    assert adso["object_type"] == "ADSO"
    assert adso["has_changelog"] is True
    assert adso["keys"] == ["EBELN"]
    assert adso["fields"][0]["length"] == 11


def test_reconstruct_dictionary_isolates_multiple_queries_and_ckfs():
    snapshot = {
        "RSOHCPR": [
            {
                "HCPRNM": "ZCP_TEST",
                "INFOAREA": "ZAIS_BW",
                "XML_UI": '<Composite:compositeView name="ZCP_TEST" defaultNode="#///U1" xmlns:Composite="http://www.sap.com/bw/modeling/CompositeModel.ecore" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xmlns:View="http://www.sap.com/ndb/ViewModelView.ecore" xmlns:BwCore="http://www.sap.com/bw/modeling/BwCore.ecore"><viewNode xsi:type="View:Union" name="U1"><element xsi:type="BwCore:BwElement" name="MENGE"><inlineType name="QUAN" precision="7" scale="2"/></element><input xsi:type="Composite:CompositeInput"><entity>ZBW_POIT.composite#//</entity></input></viewNode></Composite:compositeView>',
            }
        ],
        "RSOHCPRT": [{"HCPRNM": "ZCP_TEST", "COLNAME": "", "DESCRIPTION": "Purchase Test CP"}],
        "RSRREPDIR": [
            {"COMPUID": "Q1", "COMPID": "ZQ_ONE", "INFOCUBE": "ZCP_TEST"},
            {"COMPUID": "Q2", "COMPID": "ZQ_TWO", "INFOCUBE": "ZCP_TEST"},
        ],
        "RSZELTXREF": [
            {"SELTUID": "Q1", "TELTUID": "Q1_SHT", "LAYTP": "SHT", "POSN": 1, "INFOCUBE": ""},
            {"SELTUID": "Q1_SHT", "TELTUID": "Q1_STR", "LAYTP": "COL", "POSN": 1, "INFOCUBE": "ZCP_TEST"},
            {"SELTUID": "Q1_STR", "TELTUID": "Q1_KF1", "LAYTP": "NIL", "POSN": 1, "INFOCUBE": "ZCP_TEST"},
            {"SELTUID": "Q1_STR", "TELTUID": "Q1_FML", "LAYTP": "NIL", "POSN": 2, "INFOCUBE": "ZCP_TEST"},
            {"SELTUID": "Q1_SHT", "TELTUID": "Q1_R1", "LAYTP": "ROW", "POSN": 1, "INFOCUBE": "ZCP_TEST"},
            {"SELTUID": "Q2", "TELTUID": "Q2_SHT", "LAYTP": "SHT", "POSN": 1, "INFOCUBE": ""},
            {"SELTUID": "Q2_SHT", "TELTUID": "Q2_STR", "LAYTP": "COL", "POSN": 1, "INFOCUBE": "ZCP_TEST"},
            {"SELTUID": "Q2_STR", "TELTUID": "Q2_KF2", "LAYTP": "NIL", "POSN": 1, "INFOCUBE": "ZCP_TEST"},
        ],
        "RSZELTDIR": [
            {"ELTUID": "Q1_KF1", "DEFTP": "SEL", "MAPNAME": ""},
            {"ELTUID": "Q1_FML", "DEFTP": "FML", "MAPNAME": "POAMT"},
            {"ELTUID": "Q2_KF2", "DEFTP": "SEL", "MAPNAME": ""},
        ],
        "RSZELTTXT": [
            {"ELTUID": "Q1", "TXTLG": "Query One"},
            {"ELTUID": "Q1_FML", "TXTLG": "PO Amount"},
            {"ELTUID": "Q2", "TXTLG": "Query Two"},
        ],
        "RSZRANGE": [
            {"ELTUID": "Q1_KF1", "IOBJNM": "1KYFNM", "OPT": "EQ", "LOW": "4ZCP_TEST-MENGE"},
            {"ELTUID": "Q2_KF2", "IOBJNM": "1KYFNM", "OPT": "EQ", "LOW": "1ROWCOUNT"},
        ],
        "RSZCALC": [
            {"ELTUID": "Q1_FML", "STEPNR": "001", "OPERA": "*", "O1FLG": "B", "OPER1": "Q1_KF1", "O2FLG": "C", "OPER2": "10"}
        ],
        "RSZSELECT": [{"ELTUID": "Q1_R1", "IOBJNM": "4ZCP_TEST-EBELN"}],
    }
    res = reconstruct_from_dictionary_snapshot(snapshot)
    objs = {o["tech_name"]: o for o in res["objects"]}
    assert "ZCP_TEST" in objs
    assert objs["ZCP_TEST"]["description"] == "Purchase Test CP"
    assert [k["tech_name"] for k in objs["ZQ_ONE"]["raw_metadata"]["key_figures"]] == ["MENGE", "POAMT"]
    assert objs["ZQ_ONE"]["raw_metadata"]["key_figures"][1]["formula"] == "MENGE * 10"
    assert [r["name"] for r in objs["ZQ_ONE"]["raw_metadata"]["rows"]] == ["EBELN"]
    # Q2 must stay completely isolated from Q1
    assert [k["tech_name"] for k in objs["ZQ_TWO"]["raw_metadata"]["key_figures"]] == ["ROWCOUNT"]
    assert objs["ZQ_TWO"]["raw_metadata"]["rows"] == []

    sql_dump = generate_eclipse_hana_dump_sql("ZAIS_BW")
    assert "SAPHANADB.RSOHCPR" in sql_dump
    assert "ZAIS_BW" in sql_dump
