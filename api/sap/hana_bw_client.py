"""
SAP HANA DB (HDD) Strictly Read-Only Metadata Client
Connects to SAP HANA via hdbcli and enforces strict SELECT-only access
against SAP BW 7.5 dictionary tables (RSOHCPR*, RSOADSO*, RSZELT*, RSTRAN*, RSDIOBJ*).
Never fetches transactional or master business rows and never logs credentials.
"""

import re
import threading
from typing import Any, Dict, List, Optional, Tuple

from api.config import Settings

try:
    from hdbcli import dbapi as hdb_dbapi
except ImportError:  # pragma: no cover
    hdb_dbapi = None


_FORBIDDEN_SQL_RE = re.compile(
    r"\b(INSERT|UPDATE|DELETE|UPSERT|MERGE|DROP|ALTER|CREATE|TRUNCATE|GRANT|REVOKE|CALL|EXEC|EXECUTE|IMPORT|EXPORT|RENAME|REPLACE|LOCK|COMMENT)\b",
    re.IGNORECASE,
)

# Strict metadata-only dictionary allowlist (zero transactional data tables)
_ALLOWED_METADATA_TABLES = {
    "M_DATABASE",
    "TABLES",
    "TABLE_COLUMNS",
    "RSDIOBJ",
    "RSDIOBJT",
    "RSDCMP",
    "RSHIEDIR",
    "RSDAREA",
    "RSDAREAT",
    "RSOADSO",
    "RSOADSOT",
    "RSOADSOKEY",
    "RSOHCPR",
    "RSOHCPRLOC",
    "RSOHCPRT",
    "RSRREPDIR",
    "RSZELTDIR",
    "RSZELTXREF",
    "RSZELTTXT",
    "RSZCOMPDIR",
    "RSZCALC",
    "RSZRANGE",
    "RSZSELECT",
    "RSZGLOBV",
    "RSTRAN",
    "RSTRANRULE",
    "RSTRANFIELD",
    "RSBKDTP",
    "RSBKDTPT",
    "RSPCCHAIN",
    "RSPCCHAINT",
    "RSIS",
    "RSIST",
    "RSDS",
    "RSDST",
    "RSDSSEGFD",
}


class HANABWClient:
    """Thread-safe SAP HANA SQL client locked strictly to read-only metadata SELECTs."""

    def __init__(self, settings: Settings) -> None:
        if not settings.sap_read_only:
            raise RuntimeError("SAP_READ_ONLY must be True before creating HANABWClient")
        self.settings = settings
        self._lock = threading.Lock()
        self._resolved_port: Optional[int] = None

    def is_configured(self) -> bool:
        """Return True when HANA host, user, and password are set in Settings."""
        return bool(
            hdb_dbapi is not None
            and self.settings.sap_hana_host.strip()
            and self.settings.sap_hana_user.strip()
            and self.settings.sap_hana_password
        )

    def candidate_ports(self) -> List[int]:
        """Compute ordered candidate SQL ports from explicit port + instance number."""
        ports: List[int] = []
        if self.settings.sap_hana_port and int(self.settings.sap_hana_port) > 0:
            ports.append(int(self.settings.sap_hana_port))
        try:
            inst = int(str(self.settings.sap_hana_instance or "00").strip())
            tenant_port = 30000 + inst * 100 + 15
            sys_port = 30000 + inst * 100 + 13
            for p in (tenant_port, sys_port):
                if p not in ports:
                    ports.append(p)
        except ValueError:
            pass
        return ports or [31015, 31013]

    @staticmethod
    def _strip_comments(sql: str) -> str:
        no_block = re.sub(r"/\*.*?\*/", " ", sql, flags=re.DOTALL)
        no_line = re.sub(r"--[^\n]*", " ", no_block)
        return no_line.strip()

    @classmethod
    def assert_select_only(cls, sql: str) -> None:
        """Hard barrier blocking all non-SELECT or multi-statement SQL before execution."""
        cleaned = cls._strip_comments(sql or "")
        if not cleaned:
            raise RuntimeError("SAP_READ_ONLY: Empty SQL blocked")
        upper = cleaned.upper()
        if not (upper.startswith("SELECT ") or upper.startswith("WITH ")):
            raise RuntimeError("SAP_READ_ONLY: Mutating or non-SELECT SQL blocked")
        if ";" in cleaned.rstrip("; "):
            raise RuntimeError("SAP_READ_ONLY: Multi-statement SQL blocked")
        if _FORBIDDEN_SQL_RE.search(upper):
            raise RuntimeError("SAP_READ_ONLY: Mutating SQL keyword blocked")

    def _connect(self) -> Tuple[Any, int]:
        """Open a fresh read-only-intended HANA DBAPI connection."""
        if hdb_dbapi is None:
            raise RuntimeError("hdbcli driver is not installed in Python environment")
        if not self.is_configured():
            raise RuntimeError("HANA connection settings are not configured in .env")

        ports = (
            [self._resolved_port] + [p for p in self.candidate_ports() if p != self._resolved_port]
            if self._resolved_port
            else self.candidate_ports()
        )
        last_exc: Optional[Exception] = None
        for port in ports:
            try:
                conn = hdb_dbapi.connect(
                    address=self.settings.sap_hana_host.strip(),
                    port=port,
                    user=self.settings.sap_hana_user.strip(),
                    password=self.settings.sap_hana_password,
                    connectTimeout=5000,
                )
                self._resolved_port = port
                return conn, port
            except Exception as exc:
                last_exc = exc
        raise ConnectionError(f"Unable to connect to SAP HANA host={self.settings.sap_hana_host}: {last_exc}")

    @staticmethod
    def _decode_value(val: Any) -> Any:
        if isinstance(val, (bytes, bytearray, memoryview)):
            raw = bytes(val)
            try:
                return raw.decode("utf-8", errors="replace")
            except Exception:
                return raw.hex()
        return val

    def execute_select(self, sql: str, params: Optional[Tuple[Any, ...]] = None) -> List[Dict[str, Any]]:
        """Execute a strictly SELECT-only statement and return rows as dictionaries."""
        self.assert_select_only(sql)
        with self._lock:
            conn, _ = self._connect()
            try:
                cur = conn.cursor()
                cur.execute(sql, params or ())
                cols = [d[0] for d in (cur.description or [])]
                rows = cur.fetchall()
                return [
                    {col: self._decode_value(val) for col, val in zip(cols, row)}
                    for row in rows
                ]
            finally:
                try:
                    conn.close()
                except Exception:
                    pass

    def ping(self) -> Dict[str, Any]:
        """Verify live read-only HANA connectivity without exposing credentials."""
        if not self.is_configured():
            return {"configured": False, "reachable": False, "sid": self.settings.sap_hana_sid}
        try:
            rows = self.execute_select("SELECT CURRENT_USER, CURRENT_SCHEMA, DATABASE_NAME FROM SYS.M_DATABASE")
            info = rows[0] if rows else {}
            return {
                "configured": True,
                "reachable": True,
                "sid": info.get("DATABASE_NAME", self.settings.sap_hana_sid),
                "port": self._resolved_port or self.candidate_ports()[0],
                "schema": self.settings.sap_hana_schema,
                "read_only": True,
            }
        except Exception as exc:
            return {
                "configured": True,
                "reachable": False,
                "sid": self.settings.sap_hana_sid,
                "schema": self.settings.sap_hana_schema,
                "error": str(exc),
                "read_only": True,
            }

    def available_tables(self, schema: Optional[str] = None) -> set[str]:
        """Return set of existing BW dictionary table names inside schema."""
        target_schema = re.sub(r"[^A-Z0-9_]", "", (schema or self.settings.sap_hana_schema or "SAPHANADB").upper())
        rows = self.execute_select(
            "SELECT TABLE_NAME FROM SYS.TABLES WHERE SCHEMA_NAME = ?",
            (target_schema,),
        )
        return {str(r.get("TABLE_NAME", "")).upper() for r in rows}

    def select_metadata_table(
        self,
        table_name: str,
        columns: str = "*",
        where_sql: str = "",
        params: Optional[Tuple[Any, ...]] = None,
        limit: int = 500,
    ) -> List[Dict[str, Any]]:
        """Query an allowlisted SAP BW metadata dictionary table safely."""
        tbl = re.sub(r"[^A-Z0-9_]", "", table_name.upper().strip())
        if tbl not in _ALLOWED_METADATA_TABLES:
            raise RuntimeError(f"SAP_READ_ONLY: Table '{tbl}' is outside BW metadata allowlist")
        schema = re.sub(r"[^A-Z0-9_]", "", (self.settings.sap_hana_schema or "SAPHANADB").upper())
        where_part = f" WHERE {where_sql}" if where_sql.strip() else ""
        sql = f'SELECT {columns} FROM "{schema}"."{tbl}"{where_part} LIMIT {int(limit)}'
        return self.execute_select(sql, params=params)

    def fetch_bw_dictionary_snapshot(
        self,
        custom_only: bool = True,
        include_standard: bool = False,
    ) -> Dict[str, List[Dict[str, Any]]]:
        """Extract active ('A') BW 7.5 metadata dictionary tables from SAPHANADB."""
        existing = self.available_tables()
        snapshot: Dict[str, List[Dict[str, Any]]] = {}

        # 0. InfoAreas (RSDAREA + RSDAREAT)
        if "RSDAREA" in existing:
            where = "OBJVERS = ?" + (" AND (INFOAREA LIKE ? OR INFOAREA LIKE ?)" if custom_only and not include_standard else "")
            params_ia: Tuple[Any, ...] = ("A", "Z%", "NODES%") if custom_only and not include_standard else ("A",)
            snapshot["RSDAREA"] = self.select_metadata_table(
                "RSDAREA",
                "INFOAREA, OBJVERS, INFOAREA_P, INFOAREA_N, TSTPNM",
                where_sql=where,
                params=params_ia,
                limit=500,
            )
        if "RSDAREAT" in existing:
            where = "OBJVERS = ? AND LANGU = ?"
            snapshot["RSDAREAT"] = self.select_metadata_table(
                "RSDAREAT",
                "LANGU, INFOAREA, OBJVERS, TXTSH, TXTLG",
                where_sql=where,
                params=("A", "E"),
                limit=500,
            )

        # 1. CompositeProviders (RSOHCPR + RSOHCPRT)
        if "RSOHCPR" in existing:
            where = "OBJVERS = ?" + (" AND HCPRNM LIKE ?" if custom_only else "")
            params: Tuple[Any, ...] = ("A", "Z%") if custom_only else ("A",)
            snapshot["RSOHCPR"] = self.select_metadata_table(
                "RSOHCPR",
                "HCPRNM, OBJVERS, INFOAREA, STACKABLE, XML_MODEL_VERSION, XML_DEF, XML_UI",
                where_sql=where,
                params=params,
                limit=200,
            )
        if "RSOHCPRT" in existing:
            where = "OBJVERS = ? AND LANGU = ?" + (" AND HCPRNM LIKE ?" if custom_only else "")
            params = ("A", "E", "Z%") if custom_only else ("A", "E")
            snapshot["RSOHCPRT"] = self.select_metadata_table(
                "RSOHCPRT",
                "LANGU, HCPRNM, OBJVERS, COLNAME, DESCRIPTION",
                where_sql=where,
                params=params,
                limit=2000,
            )

        # 2. ADSOs (RSOADSO + optional RSOADSOT)
        if "RSOADSO" in existing:
            where = "OBJVERS = ?" + (" AND ADSONM LIKE ?" if custom_only else "")
            params = ("A", "Z%") if custom_only else ("A",)
            snapshot["RSOADSO"] = self.select_metadata_table(
                "RSOADSO",
                "ADSONM, OBJVERS, INFOAREA, ACTIVATE_DATA, WRITE_CHANGELOG, CUBEDELTAONLY, DIRECT_UPDATE, XML_UI",
                where_sql=where,
                params=params,
                limit=300,
            )
        if "RSOADSOT" in existing:
            where = "OBJVERS = ? AND LANGU = ?" + (" AND ADSONM LIKE ?" if custom_only else "")
            params = ("A", "E", "Z%") if custom_only else ("A", "E")
            snapshot["RSOADSOT"] = self.select_metadata_table(
                "RSOADSOT",
                "LANGU, ADSONM, OBJVERS, TTYP, COLNAME, DESCRIPTION",
                where_sql=where,
                params=params,
                limit=1500,
            )

        # 3. BEx Queries & Query Elements (RSRREPDIR, RSZELTDIR, RSZELTXREF, RSZELTTXT, RSZCALC, RSZRANGE, RSZSELECT, RSZGLOBV)
        if "RSRREPDIR" in existing:
            if include_standard:
                where = "OBJVERS = ? AND COMPID NOT LIKE ?"
                params = ("A", "!%")
            elif custom_only:
                where = "OBJVERS = ? AND COMPID LIKE ?"
                params = ("A", "Z%")
            else:
                where = "OBJVERS = ?"
                params = ("A",)
            queries = self.select_metadata_table(
                "RSRREPDIR",
                "COMPUID, OBJVERS, INFOCUBE, COMPID, COMPTYPE, AUTHOR",
                where_sql=where,
                params=params,
                limit=400,
            )
            snapshot["RSRREPDIR"] = queries
            cubes = tuple({str(q["INFOCUBE"]) for q in queries if q.get("INFOCUBE")})
            compuids = tuple({str(q["COMPUID"]) for q in queries if q.get("COMPUID")})
            if (cubes or compuids) and "RSZELTXREF" in existing:
                clauses: List[str] = []
                x_params: List[Any] = ["A"]
                if cubes:
                    ph_c = ",".join(["?" for _ in cubes])
                    clauses.append(f"INFOCUBE IN ({ph_c})")
                    x_params.extend(cubes)
                if compuids:
                    ph_q = ",".join(["?" for _ in compuids])
                    clauses.append(f"SELTUID IN ({ph_q})")
                    x_params.extend(compuids)
                xrefs = self.select_metadata_table(
                    "RSZELTXREF",
                    "SELTUID, OBJVERS, TELTUID, LAYTP, POSN, INFOCUBE, OPTIONAL, FLAT_POSN",
                    where_sql=f"OBJVERS = ? AND ({' OR '.join(clauses)})",
                    params=tuple(x_params),
                    limit=5000,
                )
                snapshot["RSZELTXREF"] = xrefs
                elt_uids = tuple(
                    {str(q["COMPUID"]) for q in queries if q.get("COMPUID")}
                    | {str(x["SELTUID"]) for x in xrefs if x.get("SELTUID")}
                    | {str(x["TELTUID"]) for x in xrefs if x.get("TELTUID")}
                )
                if elt_uids:
                    for batch_tbl, cols in (
                        ("RSZELTDIR", "ELTUID, OBJVERS, DEFTP, SUBDEFTP, REUSABLE, ISCELL, DEFAULTTEXT, MAPNAME"),
                        ("RSZELTTXT", "ELTUID, OBJVERS, LANGU, TXTSH, TXTLG"),
                        ("RSZCALC", "ELTUID, OBJVERS, STEPNR, OPERA, O1FLG, OPER1, O2FLG, OPER2, AGGREXC, AGGRCHA"),
                        ("RSZRANGE", "ELTUID, OBJVERS, IOBJNM, SELTP, SIGN, OPT, LOW, HIGH"),
                        ("RSZSELECT", "ELTUID, OBJVERS, IOBJNM, SOTP"),
                    ):
                        if batch_tbl in existing:
                            rows_acc: List[Dict[str, Any]] = []
                            for idx in range(0, len(elt_uids), 200):
                                chunk = elt_uids[idx : idx + 200]
                                cph = ",".join(["?" for _ in chunk])
                                extra = " AND LANGU = 'E'" if batch_tbl == "RSZELTTXT" else ""
                                rows_acc.extend(
                                    self.select_metadata_table(
                                        batch_tbl,
                                        cols,
                                        where_sql=f"OBJVERS = ? AND ELTUID IN ({cph}){extra}",
                                        params=("A",) + chunk,
                                        limit=2000,
                                    )
                                )
                            snapshot[batch_tbl] = rows_acc

        if "RSZGLOBV" in existing:
            where = "OBJVERS = ?" + (" AND VNAM LIKE ?" if custom_only else "")
            params = ("A", "Z%") if custom_only else ("A",)
            snapshot["RSZGLOBV"] = self.select_metadata_table(
                "RSZGLOBV",
                "VARUNIID, OBJVERS, VNAM, VARTYP, VPROCTP, IOBJNM, VPARSEL, ENTRYTP, LOW, HIGH",
                where_sql=where,
                params=params,
                limit=500,
            )

        # 4. Transformations (RSTRAN + RSTRANRULE + RSTRANFIELD)
        if "RSTRAN" in existing:
            where = "OBJVERS = ?" + (" AND (TARGETNAME LIKE ? OR SOURCENAME LIKE ?)" if custom_only else "")
            params = ("A", "Z%", "Z%") if custom_only else ("A",)
            trans = self.select_metadata_table(
                "RSTRAN",
                "TRANID, OBJVERS, SOURCETYPE, SOURCENAME, TARGETTYPE, TARGETNAME, STARTROUTINE, ENDROUTINE, EXPERT",
                where_sql=where,
                params=params,
                limit=300,
            )
            snapshot["RSTRAN"] = trans
            tran_ids = tuple({str(t["TRANID"]) for t in trans if t.get("TRANID")})
            if tran_ids:
                for rt_tbl, cols in (
                    ("RSTRANRULE", "TRANID, OBJVERS, RULEID, GROUPID, RULETYPE, AGGR, AMDP, ABAP"),
                    ("RSTRANFIELD", "TRANID, OBJVERS, SEGID, RULEID, STEPID, PARAMTYPE, FIELDNM, KEYFLAG"),
                ):
                    if rt_tbl in existing:
                        rows_acc = []
                        for idx in range(0, len(tran_ids), 100):
                            chunk = tran_ids[idx : idx + 100]
                            cph = ",".join(["?" for _ in chunk])
                            rows_acc.extend(
                                self.select_metadata_table(
                                    rt_tbl,
                                    cols,
                                    where_sql=f"OBJVERS = ? AND TRANID IN ({cph})",
                                    params=("A",) + chunk,
                                    limit=2000,
                                )
                            )
                        snapshot[rt_tbl] = rows_acc

        # 5. InfoObjects (RSDIOBJ + RSDIOBJT)
        if "RSDIOBJ" in existing:
            snapshot["RSDIOBJ"] = self.select_metadata_table(
                "RSDIOBJ",
                "IOBJNM, OBJVERS, IOBJTP, FIELDNM, MTINFOAREA",
                where_sql="OBJVERS = ?",
                params=("A",),
                limit=1000,
            )
        if "RSDIOBJT" in existing:
            snapshot["RSDIOBJT"] = self.select_metadata_table(
                "RSDIOBJT",
                "LANGU, IOBJNM, OBJVERS, TXTSH, TXTLG",
                where_sql="OBJVERS = ? AND LANGU = ?",
                params=("A", "E"),
                limit=1000,
            )

        # 6. DataSources & Segments (RSDS + RSDST + RSDSSEGFD)
        if "RSDS" in existing:
            where = "OBJVERS = ?" + (" AND (DATASOURCE LIKE ? OR DATASOURCE LIKE ? OR APPLNM LIKE ?)" if custom_only and not include_standard else "")
            params_ds: Tuple[Any, ...] = ("A", "Z%", "EKPO%", "Z%") if custom_only and not include_standard else ("A",)
            rsds_rows = self.select_metadata_table(
                "RSDS",
                "DATASOURCE, LOGSYS, OBJVERS, TYPE, APPLNM, DELTA",
                where_sql=where,
                params=params_ds,
                limit=300,
            )
            snapshot["RSDS"] = rsds_rows
            ds_names = tuple({str(d["DATASOURCE"]) for d in rsds_rows if d.get("DATASOURCE")})
            if ds_names:
                dph = ",".join(["?" for _ in ds_names])
                if "RSDST" in existing:
                    snapshot["RSDST"] = self.select_metadata_table(
                        "RSDST",
                        "LANGU, DATASOURCE, LOGSYS, OBJVERS, TXTSH, TXTMD, TXTLG",
                        where_sql=f"OBJVERS = ? AND LANGU = ? AND DATASOURCE IN ({dph})",
                        params=("A", "E") + ds_names,
                        limit=500,
                    )
                if "RSDSSEGFD" in existing:
                    snapshot["RSDSSEGFD"] = self.select_metadata_table(
                        "RSDSSEGFD",
                        "DATASOURCE, LOGSYS, OBJVERS, SEGID, POSIT, FIELDNM, DATATYPE, LENG, DECIMALS, KEYFIELD, IOBJNM",
                        where_sql=f"OBJVERS = ? AND DATASOURCE IN ({dph})",
                        params=("A",) + ds_names,
                        limit=2000,
                    )

        # 7. Data Transfer Processes (RSBKDTP + RSBKDTPT)
        if "RSBKDTP" in existing:
            where = "OBJVERS = ?" + (" AND (SRC LIKE ? OR TGT LIKE ? OR SRC LIKE ?)" if custom_only and not include_standard else "")
            params_dtp: Tuple[Any, ...] = ("A", "Z%", "Z%", "EKPO%") if custom_only and not include_standard else ("A",)
            dtp_rows = self.select_metadata_table(
                "RSBKDTP",
                "DTP, OBJVERS, SRC, SRCTP, TGT, TGTTP, UPDMODE, PROCESSMODE",
                where_sql=where,
                params=params_dtp,
                limit=300,
            )
            snapshot["RSBKDTP"] = dtp_rows
            dtp_ids = tuple({str(d["DTP"]) for d in dtp_rows if d.get("DTP")})
            if dtp_ids and "RSBKDTPT" in existing:
                dph = ",".join(["?" for _ in dtp_ids[:200]])
                snapshot["RSBKDTPT"] = self.select_metadata_table(
                    "RSBKDTPT",
                    "LANGU, DTP, OBJVERS, TXTLG",
                    where_sql=f"OBJVERS = ? AND LANGU = ? AND DTP IN ({dph})",
                    params=("A", "E") + dtp_ids[:200],
                    limit=500,
                )

        # 8. Process Chains (RSPCCHAIN + RSPCCHAINT)
        if "RSPCCHAIN" in existing:
            where = "OBJVERS = ?" + (" AND (CHAIN_ID LIKE ? OR VARIANTE LIKE ?)" if custom_only and not include_standard else "")
            params_pc: Tuple[Any, ...] = ("A", "Z%", "Z%") if custom_only and not include_standard else ("A",)
            pc_rows = self.select_metadata_table(
                "RSPCCHAIN",
                "CHAIN_ID, OBJVERS, TYPE, VARIANTE, LNR",
                where_sql=where,
                params=params_pc,
                limit=300,
            )
            snapshot["RSPCCHAIN"] = pc_rows
            if pc_rows and "RSPCCHAINT" in existing:
                cids = tuple({str(p["CHAIN_ID"]) for p in pc_rows if p.get("CHAIN_ID")})
                cph = ",".join(["?" for _ in cids[:200]])
                snapshot["RSPCCHAINT"] = self.select_metadata_table(
                    "RSPCCHAINT",
                    "LANGU, CHAIN_ID, OBJVERS, TXTLG",
                    where_sql=f"OBJVERS = ? AND LANGU = ? AND CHAIN_ID IN ({cph})",
                    params=("A", "E") + cids[:200],
                    limit=500,
                )

        # 9. InfoObject Hierarchies Directory (RSHIEDIR)
        if "RSHIEDIR" in existing:
            snapshot["RSHIEDIR"] = self.select_metadata_table(
                "RSHIEDIR",
                "HIENM, OBJVERS, IOBJNM, HIEID",
                where_sql="OBJVERS = ?",
                params=("A",),
                limit=500,
            )

        return snapshot
