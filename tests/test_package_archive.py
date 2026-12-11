"""Unit tests for Portable .zip Package Export & Offline Import (Round-trip + Eclipse XML + Table Dumps)."""

import io
import json
import zipfile
from extractors.package_archive import export_bwmorph_zip, import_bwmorph_zip
from repository.db_manager import RepositoryManager


def test_portable_zip_round_trip_preserves_metadata_and_option_b_edits(tmp_path):
    src_db = RepositoryManager(db_path=str(tmp_path / "src.db"))
    src_db.insert_object(
        tech_name="ZBW_POIT",
        object_type="ADSO",
        description="Purchase Line Item",
        complexity_score=2,
        migration_path="Path 4",
        raw_metadata={
            "tech_name": "ZBW_POIT",
            "adso_type": "STANDARD",
            "keys": ["EBELN"],
            "fields": [
                {"name": "EBELN", "type": "NUMC", "length": 11, "decimals": 0, "is_key": True, "label": "PO Number"},
                {"name": "MENGE", "type": "QUAN", "length": 7, "decimals": 2, "is_key": False, "label": "Order Qty"},
            ],
        },
    )
    src_db.save_object_mapping("ZBW_POIT", {"column_renames": {"EBELN": "PURCHASE_ORDER_ID"}})
    src_db.insert_object(
        tech_name="ZCP_EKPO",
        object_type="COMPOSITE_PROVIDER",
        description="Purchase CP",
        complexity_score=3,
        migration_path="Path 5",
        raw_metadata={
            "tech_name": "ZCP_EKPO",
            "sources": ["ZBW_POIT"],
            "fields": [
                {"name": "EBELN", "type": "NUMC", "length": 11, "decimals": 0, "is_key": True},
                {"name": "MENGE", "type": "QUAN", "length": 7, "decimals": 2, "is_key": False},
            ],
        },
    )
    src_db.insert_dependency("ZBW_POIT", "ZCP_EKPO", "PROVIDES_DATA_TO")

    zip_bytes, manifest = export_bwmorph_zip(src_db)
    assert manifest["objects_count"] == 2

    dst_db = RepositoryManager(db_path=str(tmp_path / "dst.db"))
    imp = import_bwmorph_zip(zip_bytes, dst_db)
    assert imp["source_kind"] == "BWMORPH_PORTABLE_ZIP"
    assert imp["total_imported"] == 2
    assert dst_db.get_object_mapping("ZBW_POIT") == {"column_renames": {"EBELN": "PURCHASE_ORDER_ID"}}
    assert len(dst_db.get_all_dependencies()) == 1


def test_import_eclipse_xml_and_saphanadb_dump_zip(tmp_path):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(
            "RSOHCPR.json",
            json.dumps([
                {
                    "HCPRNM": "ZCP_DUMP",
                    "XML_UI": '<Composite:compositeView name="ZCP_DUMP" defaultNode="#///U1" xmlns:Composite="http://www.sap.com/bw/modeling/CompositeModel.ecore" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xmlns:View="http://www.sap.com/ndb/ViewModelView.ecore" xmlns:BwCore="http://www.sap.com/bw/modeling/BwCore.ecore"><viewNode xsi:type="View:Union" name="U1"><element xsi:type="BwCore:BwElement" name="EBELN"><inlineType name="NUMC" length="11"/></element><input xsi:type="Composite:CompositeInput"><entity>ZBW_POIT.composite#//</entity></input></viewNode></Composite:compositeView>',
                }
            ]),
        )
        zf.writestr(
            "ZBW_Q_DUMP.ele",
            '<query name="ZBW_Q_DUMP" infoProvider="ZCP_DUMP"><rows><char name="EBELN"/></rows><keyFigures><keyFigure name="ROWCOUNT"/></keyFigures></query>',
        )

    dst_db = RepositoryManager(db_path=str(tmp_path / "dump_dst.db"))
    imp = import_bwmorph_zip(buf.getvalue(), dst_db)
    assert imp["total_imported"] == 2
    assert dst_db.get_object("ZCP_DUMP")["object_type"] == "COMPOSITE_PROVIDER"
    assert dst_db.get_object("ZBW_Q_DUMP")["object_type"] == "BEX_QUERY"
