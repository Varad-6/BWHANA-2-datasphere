"""
T8: CompositeProvider / HCPR Compiler (Path 5)
Recursively resolves complex multi-tier CompositeProvider (HCPR) DAGs
spanning arbitrary depth (30+ layers of Joins, Unions, Projections, and nested HCPRs)
with Diamond-DAG memoization, UNION branch CAST(NULL) alignment,
Option B column-edit propagation, Pure-SELECT (Zero WITH) SQL,
and SAP Datasphere CSN v2.0 CQN AST #CUBE / Multi-Tier definitions.
"""

import textwrap
from typing import Any, Dict, FrozenSet, List, Optional, Set, Tuple
from generators.base_generator import BaseCSNGenerator


def _bw_type_to_hana_sql_cast(bw_type: str, length: int = 30, decimals: int = 0) -> str:
    """Return HANA Cloud SQL type string for CAST(NULL AS ...) in aligned UNION branches."""
    t = (bw_type or "CHAR").upper().strip()
    if t in ("CURR", "QUAN", "DEC"):
        p = max(int(length or 17), 1)
        s = max(int(decimals or 0), 0)
        return f"DECIMAL({p}, {s})"
    if t in ("INT1", "INT2", "INT4", "INT8", "INTEGER"):
        return "INTEGER"
    if t in ("FLTP", "DOUBLE"):
        return "DOUBLE"
    if t == "DATS":
        return "DATE"
    if t == "TIMS":
        return "TIME"
    return f"NVARCHAR({max(int(length or 30), 1)})"


def _indent_sql(sql_text: str, spaces: int = 4) -> str:
    """Indent multi-line SQL blocks cleanly without trailing whitespace."""
    return textwrap.indent(sql_text.strip(), " " * spaces)


class CompositeProviderCompiler(BaseCSNGenerator):
    """Compiles 20-30+ layer BW CompositeProviders (HCPR) into native Datasphere CSN models."""

    MAX_RECURSION_DEPTH = 64

    def __init__(self, repo_manager: Any, space_name: str = "") -> None:
        super().__init__(space_name)
        self.repo = repo_manager

    def _lookup_obj(self, tech_name: str) -> Optional[Dict[str, Any]]:
        if hasattr(self.repo, "get_object"):
            return self.repo.get_object(tech_name)
        return next((o for o in self.repo.get_all_objects() if o["tech_name"] == tech_name), None)

    def _collect_option_b_overrides(
        self, part_providers: List[str]
    ) -> Tuple[Dict[str, str], Dict[str, Dict[str, str]], Dict[str, Set[str]]]:
        """
        Read persisted Option B (Base Table / Dimension / nested HCPR) edits from `mapped_config`:
          - entity_targets[prov] = target_name override
          - col_renames[prov][old_col] = new_col
          - col_excluded[prov] = {old_col, ...}
        """
        entity_targets: Dict[str, str] = {}
        col_renames: Dict[str, Dict[str, str]] = {}
        col_excluded: Dict[str, Set[str]] = {}

        if not hasattr(self.repo, "get_object_mapping"):
            return entity_targets, col_renames, col_excluded

        for pp in dict.fromkeys(part_providers):
            pp_up = pp.upper().strip()
            cfg = self.repo.get_object_mapping(pp) or self.repo.get_object_mapping(pp_up) or {}
            if not cfg:
                continue
            tgt = str(cfg.get("target_name", "")).strip()
            if tgt:
                entity_targets[pp_up] = tgt

            renames: Dict[str, str] = {}
            excluded: Set[str] = set()

            for k, v in (cfg.get("column_renames") or {}).items():
                if k and v:
                    renames[str(k).upper().strip()] = str(v).strip()
            for ex in cfg.get("excluded_columns") or []:
                if ex:
                    excluded.add(str(ex).upper().strip())

            # ADSOFlowRequest.fields & InfoObjectFlowRequest.columns
            for item in (cfg.get("fields") or []) + (cfg.get("columns") or []):
                if not isinstance(item, dict):
                    continue
                src = str(item.get("source_name") or item.get("source_field") or item.get("name") or "").upper().strip()
                tgt_col = str(item.get("target_column") or item.get("name") or "").strip()
                if not src:
                    continue
                if item.get("include") is False:
                    excluded.add(src)
                elif tgt_col and tgt_col.upper() != src:
                    renames[src] = tgt_col

            if cfg.get("key_target_name"):
                renames[pp_up] = str(cfg["key_target_name"]).strip()

            if renames:
                col_renames[pp_up] = renames
            if excluded:
                col_excluded[pp_up] = excluded

        return entity_targets, col_renames, col_excluded

    def _collect_repo_field_specs(self, part_providers: List[str]) -> Dict[str, Dict[str, Any]]:
        """Build exact CSN field metadata lookup from real PartProviders (ADSO/HCPR/DataSource/InfoSource) in repo."""
        from generators.t6_transformation import TransformationTranslator
        from generators.t7_adso import ADSODataMigrator

        field_map: Dict[str, Dict[str, Any]] = {}
        adso_mig = ADSODataMigrator(self.repo, self.space_name)
        tr_mig = TransformationTranslator(self.repo, self.space_name)
        for pp in part_providers:
            obj = self._lookup_obj(pp)
            if not obj:
                continue
            otype = obj.get("object_type", "")
            if otype == "ADSO":
                pp_fields = adso_mig._normalize_fields(obj.get("raw_metadata", {}), adso_tech_name=pp)
            elif otype in ("DATASOURCE", "INFOSOURCE"):
                pp_fields = tr_mig.resolve_staging_fields(pp)
            else:
                pp_fields = obj.get("raw_metadata", {}).get("fields", [])
            for f in pp_fields:
                if isinstance(f, dict) and f.get("name"):
                    fname = str(f["name"]).upper().strip()
                    if fname and fname not in field_map:
                        field_map[fname] = f
        return field_map

    def _gather_tree_sources(self, node: Any, out: Optional[List[str]] = None) -> List[str]:
        acc = out if out is not None else []
        if not isinstance(node, dict):
            return acc
        op = str(node.get("operation", "")).upper()
        if op == "SOURCE":
            src = str(node.get("source", "")).strip()
            if src and src not in acc:
                acc.append(src)
        elif op == "JOIN":
            self._gather_tree_sources(node.get("left"), acc)
            self._gather_tree_sources(node.get("right"), acc)
        elif op == "UNION":
            for br in node.get("branches", []):
                self._gather_tree_sources(br, acc)
        elif isinstance(node.get("source"), dict):
            self._gather_tree_sources(node["source"], acc)
        elif isinstance(node.get("source"), str) and node["source"]:
            if node["source"] not in acc:
                acc.append(node["source"])
        return acc

    def compile_composite_provider(
        self,
        hcpr_name: str,
        overrides: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Compile a CompositeProvider and its entire multi-layer (up to 30+ layer) dependency tree."""
        obj = self._lookup_obj(hcpr_name)
        if not obj:
            raise ValueError(f"CompositeProvider '{hcpr_name}' not found in metadata repository")

        meta = obj.get("raw_metadata", {})
        ov = overrides or {}
        desc = ov.get("description") or obj.get("description", hcpr_name)
        target_base = (ov.get("target_name") or hcpr_name).strip()
        bundle_deps = bool(ov.get("bundle_dependencies", False))
        strict_assocs = bool(ov.get("strict_associations", False))
        view_mode = str(ov.get("view_mode") or "flattened_cte").lower().strip()  # flattened_cte | multi_view

        tree = ov.get("tree") or meta.get("tree")
        if not tree:
            merged_meta = {**meta, **{k: v for k, v in ov.items() if k in ("sources", "fields", "joins", "associations") and v is not None}}
            tree = self._build_tree_from_metadata(hcpr_name, merged_meta)

        seed_sources = list(ov.get("sources") or meta.get("sources") or self._gather_tree_sources(tree))
        # Also include nested reusable CompositeProvider sources so Option B overrides propagate recursively
        expanded_sources: List[str] = []
        queue = list(seed_sources)
        seen_src_expand: Set[str] = set()
        while queue:
            s = queue.pop(0)
            su = s.upper()
            if su in seen_src_expand:
                continue
            seen_src_expand.add(su)
            expanded_sources.append(s)
            sobj = self._lookup_obj(s)
            if sobj and sobj.get("object_type") == "COMPOSITE_PROVIDER":
                smeta = sobj.get("raw_metadata", {})
                for sub_s in smeta.get("sources") or self._gather_tree_sources(smeta.get("tree")):
                    if sub_s.upper() not in seen_src_expand:
                        queue.append(sub_s)

        repo_fields = self._collect_repo_field_specs(expanded_sources)
        entity_targets, col_renames, col_excluded = self._collect_option_b_overrides(expanded_sources)

        cte_statements: List[Tuple[str, str]] = []
        layer_steps: List[Dict[str, Any]] = []
        elements: Dict[str, Any] = {}
        associations: Dict[str, Any] = {}
        memo_alias: Dict[str, str] = {}
        memo_schema: Dict[str, Dict[str, str]] = {}
        node_artifacts: Dict[str, Dict[str, Any]] = {}
        part_providers: List[str] = []
        warnings: List[str] = []

        # Track top-level Option B rename/exclude overrides for this HCPR itself if provided in ov["fields"]
        top_field_overrides: Dict[str, Dict[str, Any]] = {}
        for fld in ov.get("fields") or []:
            if isinstance(fld, dict) and fld.get("name"):
                top_field_overrides[str(fld["name"]).upper().strip()] = fld

        final_node_alias = self._resolve_node_recursive(
            tree,
            cte_statements,
            layer_steps,
            elements,
            associations,
            depth=1,
            ancestors=frozenset({f"ROOT_HCPR:{hcpr_name.upper()}"}),
            memo_alias=memo_alias,
            memo_schema=memo_schema,
            part_providers=part_providers,
            repo_fields=repo_fields,
            entity_targets=entity_targets,
            col_renames=col_renames,
            col_excluded=col_excluded,
            strict_associations=strict_assocs,
            warnings=warnings,
            view_mode=view_mode,
            current_hcpr=hcpr_name.upper(),
            node_prefix="",
            node_artifacts=node_artifacts,
        )

        # Apply any top-level Option B renames/exclusions configured explicitly on this CompositeProvider
        top_select_cqn: Optional[List[Any]] = None
        if top_field_overrides:
            filtered_elements: Dict[str, Any] = {}
            select_remap: List[str] = []
            top_select_cqn = []
            for el_name, el_def in elements.items():
                if el_def.get("type") == "cds.Association":
                    continue
                fov = top_field_overrides.get(el_name.upper())
                if fov and fov.get("include") is False:
                    continue
                tgt_n = str((fov or {}).get("target_column") or el_name).strip() or el_name
                lbl = (fov or {}).get("label")
                new_def = dict(el_def)
                if lbl:
                    new_def["@EndUserText.label"] = lbl
                filtered_elements[tgt_n] = new_def
                select_remap.append(f'    "{el_name}"' if tgt_n == el_name else f'    "{el_name}" AS "{tgt_n}"')
                top_select_cqn.append(self.build_cqn_col(el_name, tgt_n))
            elements = filtered_elements
            top_select = ",\n".join(select_remap) if select_remap else "    *"
        else:
            top_select = "    *"

        if not repo_fields and part_providers:
            repo_fields = self._collect_repo_field_specs(part_providers)

        added_record_count = self.ensure_cube_requirements(elements, add_record_count=True)
        entity_name = self.qualify_name(target_base)
        definitions: Dict[str, Any] = {}
        root_art = node_artifacts.get(final_node_alias, {})

        # Human-readable WITH CTE SQL preview (kept separate from Datasphere Pure-SELECT .sql)
        if cte_statements:
            cte_top_sel = "*" if top_select == "    *" else f"\n{top_select}"
            cte_sql_preview = "WITH\n" + ",\n".join(
                f'  "{alias}" AS (\n{sql}\n  )' for alias, sql in cte_statements
            ) + f'\nSELECT {cte_top_sel.strip()}\nFROM "{final_node_alias}"'
        else:
            cte_sql_preview = f'SELECT *\nFROM "{final_node_alias}"'

        # Pure-SELECT SQL (Zero WITH CTEs — compatible with Datasphere SQL View Editor)
        root_inlined = (root_art.get("inlined_sql") or "").strip()
        if not root_inlined:
            final_sql = f'SELECT *\nFROM "{self.qualify_name(final_node_alias)}"'
        elif len(cte_statements) <= 1 and not top_field_overrides:
            final_sql = root_inlined
        else:
            sel_cols_sql = top_select if top_field_overrides else "    *"
            final_sql = (
                f"SELECT\n{sel_cols_sql}\nFROM (\n{_indent_sql(root_inlined, 4)}\n) AS \"{final_node_alias}\""
            )

        tier_sqls: List[Dict[str, Any]] = [
            {
                "tier": idx + 1,
                "node_id": step["node_id"],
                "view_tech_name": entity_name if idx == len(layer_steps) - 1 else self.qualify_name(step["node_id"]),
                "operation": step["operation"],
                "inputs": step["inputs"],
                "sql": (node_artifacts.get(step["node_id"], {}).get("tier_sql") or step["sql"]).strip(),
            }
            for idx, step in enumerate(layer_steps)
        ]

        if view_mode == "multi_view" and len(cte_statements) > 1:
            # Emit each intermediate layer as its own Datasphere CSN #RELATIONAL CQN view entity
            for idx, (alias, _inner_sql) in enumerate(cte_statements[:-1]):
                inter_name = self.qualify_name(alias)
                inter_art = node_artifacts.get(alias, {})
                inter_elems = dict(inter_art.get("elements") or elements)
                self.ensure_cube_requirements(inter_elems, add_record_count=False)
                definitions[inter_name] = {
                    "kind": "entity",
                    "@EndUserText.label": f"{target_base} Layer {idx + 1} ({alias})",
                    "@Analytics.dataCategory": "#RELATIONAL",
                    "elements": inter_elems,
                    "query": inter_art.get("tier_cqn")
                    or self.build_cqn_select({"ref": self.split_entity_ref(alias)}, ["*"]),
                }

        # Top #CUBE View CQN query (always structured CQN AST, never a raw SQL string)
        base_top_cqn = root_art.get("tier_cqn") if (view_mode == "multi_view" or len(cte_statements) <= 1) else root_art.get("flat_cqn")
        if not base_top_cqn:
            base_top_cqn = self.build_cqn_select({"ref": self.split_entity_ref(final_node_alias)}, ["*"])

        if top_select_cqn:
            from_target = (
                {"ref": self.split_entity_ref(self.qualify_name(final_node_alias))}
                if view_mode == "multi_view" and len(cte_statements) > 1
                else {**base_top_cqn, "as": final_node_alias}
            )
            if added_record_count and not any(isinstance(c, dict) and c.get("as") == "RECORD_COUNT" for c in top_select_cqn):
                top_select_cqn.append({"val": 1, "as": "RECORD_COUNT"})
            top_cqn = self.build_cqn_select(from_target, top_select_cqn)
        else:
            top_cqn = base_top_cqn

        elements.update(associations)

        definition = {
            "kind": "entity",
            "@EndUserText.label": desc,
            "@Analytics.dataCategory": "#CUBE",
            "elements": elements,
            "query": top_cqn,
        }
        definitions[entity_name] = definition

        if bundle_deps:
            from generators.t5_master_data import MasterDataMigrator
            from generators.t7_adso import ADSODataMigrator

            adso_mig = ADSODataMigrator(self.repo, self.space_name)
            io_mig = MasterDataMigrator(self.repo, self.space_name)
            for pp in dict.fromkeys(part_providers):
                pp_obj = self._lookup_obj(pp)
                if not pp_obj:
                    continue
                pp_mapped = self.repo.get_object_mapping(pp) if hasattr(self.repo, "get_object_mapping") else {}
                if pp_obj.get("object_type") == "ADSO":
                    pp_csn = adso_mig.convert_adso(
                        pp,
                        overrides={**(pp_mapped or {}), "include_inbound": False, "include_changelog": False, "_update_status": False},
                    )
                    for dk, dv in pp_csn.get("definitions", {}).items():
                        definitions.setdefault(dk, dv)
                elif pp_obj.get("object_type") == "INFOOBJECT":
                    pp_csn = io_mig.convert_infoobject(pp, overrides={**(pp_mapped or {}), "_update_status": False})
                    for dk, dv in pp_csn.get("definitions", {}).items():
                        definitions.setdefault(dk, dv)
                elif pp_obj.get("object_type") == "COMPOSITE_PROVIDER" and pp != hcpr_name:
                    pp_res = self.compile_composite_provider(
                        pp,
                        overrides={**(pp_mapped or {}), "bundle_dependencies": True, "strict_associations": strict_assocs, "view_mode": view_mode, "_update_status": False},
                    )
                    for dk, dv in pp_res.get("csn", {}).get("definitions", {}).items():
                        definitions.setdefault(dk, dv)

            for assoc_def in associations.values():
                tgt_ent = assoc_def.get("target", "")
                raw_tgt = tgt_ent.split(".")[-1] if "." in tgt_ent else tgt_ent
                io_obj = self._lookup_obj(raw_tgt)
                if io_obj and io_obj.get("object_type") == "INFOOBJECT":
                    io_csn = io_mig.convert_infoobject(raw_tgt, overrides={"_update_status": False})
                    for dk, dv in io_csn.get("definitions", {}).items():
                        definitions.setdefault(dk, dv)

        csn = self.create_csn_document(definitions)

        if hasattr(self.repo, "update_status") and ov.get("_update_status", True):
            warn_code = "OPTION_B_REF_MISMATCH" if warnings else None
            self.repo.update_status(hcpr_name, "GENERATED", warning_code=warn_code)

        return {
            "tech_name": hcpr_name,
            "entity_name": entity_name,
            "csn": csn,
            "sql": final_sql,
            "cte_sql_preview": cte_sql_preview,
            "tier_sqls": tier_sqls,
            "tree": tree,
            "layers": layer_steps,
            "part_providers": sorted(set(part_providers)),
            "external_hana_view": bool(ov.get("external_hana_view", meta.get("external_hana_view", False))),
            "reusable_in_cp": bool(ov.get("reusable_in_cp", meta.get("reusable_in_cp", True))),
            "layers_resolved": len(cte_statements) + 1,
            "elements_count": len(elements),
            "warnings": warnings,
            "view_mode": view_mode,
        }

    def _build_tree_from_metadata(self, hcpr_name: str, meta: Dict[str, Any]) -> Dict[str, Any]:
        """Synthesize a robust multi-node tree when raw metadata contains flat sources."""
        sources = meta.get("sources", [])
        fields = meta.get("fields", [])
        joins = meta.get("joins", [])
        associations = meta.get("associations", [])

        if not sources:
            sources = ["ADSO_DEFAULT"]

        if joins:
            return {
                "id": f"ROOT_{hcpr_name}",
                "operation": "JOIN",
                "join_type": joins[0].get("type", "LEFT OUTER"),
                "left": {"id": "SRC_0", "source": sources[0], "operation": "SOURCE"},
                "right": {"id": "SRC_1", "source": sources[1] if len(sources) > 1 else sources[0], "operation": "SOURCE"},
                "conditions": joins[0].get("conditions", []),
                "fields": fields,
                "associations": associations,
            }
        elif len(sources) > 1:
            return {
                "id": f"ROOT_{hcpr_name}",
                "operation": "UNION",
                "branches": [
                    {"id": f"SRC_{idx}", "source": src, "operation": "SOURCE"}
                    for idx, src in enumerate(sources)
                ],
                "fields": fields,
                "associations": associations,
            }
        else:
            return {
                "id": f"ROOT_{hcpr_name}",
                "operation": "PROJECTION",
                "source": sources[0],
                "fields": fields,
                "associations": associations,
            }

    def _source_col_schema(self, src_name: str) -> Dict[str, str]:
        """Return uppercase field -> actual output name lookup for a base repository object."""
        obj = self._lookup_obj(src_name)
        if not obj:
            return {}
        out: Dict[str, str] = {}
        meta = obj.get("raw_metadata", {})
        if obj.get("object_type") == "ADSO":
            from generators.t7_adso import ADSODataMigrator
            for f in ADSODataMigrator(self.repo, self.space_name)._normalize_fields(meta):
                fn = str(f.get("name", "")).upper().strip()
                if fn:
                    out[fn] = fn
        else:
            for f in meta.get("fields", []):
                if isinstance(f, dict) and f.get("name"):
                    fn = str(f["name"]).upper().strip()
                    out[fn] = fn
        return out

    def _resolve_node_recursive(
        self,
        node: Dict[str, Any],
        ctes: List[Tuple[str, str]],
        layer_steps: List[Dict[str, Any]],
        elements: Dict[str, Any],
        associations: Dict[str, Any],
        depth: int,
        ancestors: FrozenSet[str],
        memo_alias: Dict[str, str],
        memo_schema: Dict[str, Dict[str, str]],
        part_providers: List[str],
        repo_fields: Dict[str, Dict[str, Any]],
        entity_targets: Dict[str, str],
        col_renames: Dict[str, Dict[str, str]],
        col_excluded: Dict[str, Set[str]],
        strict_associations: bool,
        warnings: List[str],
        view_mode: str,
        current_hcpr: str,
        node_prefix: str,
        node_artifacts: Optional[Dict[str, Dict[str, Any]]] = None,
    ) -> str:
        """Recursively resolves join/union/projection/nested-HCPR DAG nodes up to 64 layers deep."""
        if depth > self.MAX_RECURSION_DEPTH:
            raise RecursionError(f"CompositeProvider recursion exceeded maximum depth ({self.MAX_RECURSION_DEPTH})")

        artifacts = node_artifacts if node_artifacts is not None else {}
        raw_node_id = node.get("id", f"NODE_L{depth}")
        node_id = f"{node_prefix}{raw_node_id}" if node_prefix else raw_node_id
        op = node.get("operation", "PROJECTION").upper()

        if node_id in ancestors:
            warnings.append(f"Cycle detected at node '{node_id}' — back-edge truncated cleanly.")
            return node_id

        # Diamond DAG reuse: never emit duplicate CTEs for a shared upstream node
        if op != "SOURCE" and node_id in memo_alias:
            return memo_alias[node_id]

        next_anc = ancestors | {node_id}

        # 1. Base Source Node (Leaf: ADSO, InfoObject, or Nested Reusable CompositeProvider)
        if op == "SOURCE":
            src_name = str(node.get("source", "UNKNOWN_SOURCE")).strip()
            src_up = src_name.upper()
            part_providers.append(src_name)

            # Nested CompositeProvider expansion in flattened_cte mode
            src_obj = self._lookup_obj(src_name)
            if (
                src_obj
                and src_obj.get("object_type") == "COMPOSITE_PROVIDER"
                and src_up != current_hcpr
                and f"HCPR:{src_up}" not in ancestors
            ):
                if view_mode == "flattened_cte":
                    sub_meta = src_obj.get("raw_metadata", {})
                    sub_tree = sub_meta.get("tree") or self._build_tree_from_metadata(src_name, sub_meta)
                    nested_alias = self._resolve_node_recursive(
                        sub_tree,
                        ctes,
                        layer_steps,
                        elements,
                        associations,
                        depth + 1,
                        ancestors | {f"HCPR:{src_up}"},
                        memo_alias,
                        memo_schema,
                        part_providers,
                        repo_fields,
                        entity_targets,
                        col_renames,
                        col_excluded,
                        strict_associations,
                        warnings,
                        view_mode,
                        src_up,
                        node_prefix=f"{src_up}__",
                        node_artifacts=artifacts,
                    )
                    memo_alias[f"SRC:{node_id}:{src_up}"] = nested_alias
                    return nested_alias

            target_tbl = entity_targets.get(src_up, src_name)
            qualified = self.qualify_name(target_tbl)
            base_schema = self._source_col_schema(src_name)
            # Apply Option B base-table column exclusions & renames into branch schema
            excl = col_excluded.get(src_up, set())
            ren = col_renames.get(src_up, {})
            resolved_schema = {
                k: ren.get(k, k)
                for k in base_schema
                if k not in excl
            }
            memo_schema[qualified] = resolved_schema
            return qualified

        # Collect global Option B rename/exclude maps across involved PartProviders for SQL column translation
        combined_renames: Dict[str, str] = {}
        combined_excluded: Set[str] = set()
        for rmap in col_renames.values():
            combined_renames.update(rmap)
        for exs in col_excluded.values():
            combined_excluded.update(exs)

        def _tx_col(raw_col: str, branch_schema: Optional[Dict[str, str]] = None) -> str:
            c_up = raw_col.upper().strip()
            if branch_schema and c_up in branch_schema:
                return branch_schema[c_up]
            return combined_renames.get(c_up, raw_col)

        def _is_excluded(raw_col: str, branch_schema: Optional[Dict[str, str]] = None) -> bool:
            c_up = raw_col.upper().strip()
            if branch_schema is not None and len(branch_schema) > 0:
                return c_up not in branch_schema
            return c_up in combined_excluded

        def _inlined_from_sql(alias: str, as_name: Optional[str] = None) -> str:
            if alias in artifacts and artifacts[alias].get("inlined_sql"):
                inner = _indent_sql(artifacts[alias]["inlined_sql"], 4)
                return f'(\n{inner}\n) AS "{as_name or alias}"'
            return f'"{alias}"' + (f' AS "{as_name}"' if as_name else "")

        def _tier_cqn_ref(alias: str, as_name: Optional[str] = None) -> Dict[str, Any]:
            ent = self.qualify_name(alias) if alias in artifacts else alias
            ref_obj: Dict[str, Any] = {"ref": self.split_entity_ref(ent)}
            if as_name:
                ref_obj["as"] = as_name
            return ref_obj

        def _flat_cqn_source(alias: str, as_name: Optional[str] = None) -> Dict[str, Any]:
            if alias in artifacts and artifacts[alias].get("flat_cqn"):
                return {**artifacts[alias]["flat_cqn"], "as": as_name or alias}
            ref_obj: Dict[str, Any] = {"ref": self.split_entity_ref(alias)}
            if as_name:
                ref_obj["as"] = as_name
            return ref_obj

        node_out_schema: Dict[str, str] = {}
        node_elements: Dict[str, Any] = {}
        tier_sql = ""
        inlined_sql = ""
        tier_cqn: Dict[str, Any] = {}
        flat_cqn: Dict[str, Any] = {}

        # 2. Join Node
        if op == "JOIN":
            left_alias = self._resolve_node_recursive(
                node["left"], ctes, layer_steps, elements, associations, depth + 1, next_anc,
                memo_alias, memo_schema, part_providers, repo_fields, entity_targets,
                col_renames, col_excluded, strict_associations, warnings, view_mode, current_hcpr, node_prefix,
                node_artifacts=artifacts,
            )
            right_alias = self._resolve_node_recursive(
                node["right"], ctes, layer_steps, elements, associations, depth + 1, next_anc,
                memo_alias, memo_schema, part_providers, repo_fields, entity_targets,
                col_renames, col_excluded, strict_associations, warnings, view_mode, current_hcpr, node_prefix,
                node_artifacts=artifacts,
            )
            l_schema = memo_schema.get(left_alias, {})
            r_schema = memo_schema.get(right_alias, {})
            join_type = node.get("join_type", "LEFT OUTER").upper()
            cqn_join_kind = "inner" if "INNER" in join_type else "left"

            conditions = node.get("conditions", [])
            on_cqn = self.build_cqn_join_on(
                conditions,
                left_alias="L",
                right_alias="R",
                transform_left=lambda c_name: _tx_col(c_name, l_schema),
                transform_right=lambda c_name: _tx_col(c_name, r_schema),
            )
            if conditions:
                cond_strs = []
                for c in conditions:
                    lf_raw = str(c.get("left_field", c.get("field", "ID"))).strip()
                    rf_raw = str(c.get("right_field", c.get("field", "ID"))).strip()
                    if self.is_sid_field(lf_raw) or self.is_sid_field(rf_raw):
                        continue
                    if _is_excluded(lf_raw, l_schema):
                        warnings.append(f"Join '{node_id}' left key '{lf_raw}' was excluded in Option B base table.")
                    if _is_excluded(rf_raw, r_schema):
                        warnings.append(f"Join '{node_id}' right key '{rf_raw}' was excluded in Option B base table.")
                    lf_sql = _tx_col(lf_raw, l_schema)
                    rf_sql = _tx_col(rf_raw, r_schema)
                    cond_strs.append(f'    L."{lf_sql}" = R."{rf_sql}"')
                on_clause = " AND\n".join(cond_strs) if cond_strs else "1 = 1"
            else:
                on_clause = "1 = 1"

            fields = node.get("fields", [])
            select_cols: List[str] = []
            cqn_cols: List[Any] = []
            if fields:
                for f in fields:
                    if not f.get("include", True):
                        continue
                    fname = f.get("name", "")
                    if not fname or self.is_sid_field(fname):
                        continue
                    f_up = fname.upper().strip()
                    origin = f.get("source_alias", "L")
                    if origin == "L" and l_schema and f_up not in l_schema and f_up in r_schema:
                        origin = "R"
                    elif origin == "R" and r_schema and f_up not in r_schema and f_up in l_schema:
                        origin = "L"
                    b_schema = r_schema if origin == "R" else l_schema
                    if _is_excluded(fname, b_schema if b_schema else None) and (f_up in combined_excluded):
                        continue
                    src_col = _tx_col(fname, b_schema)
                    tgt = str(f.get("target_column") or fname).strip() or fname
                    if tgt.upper() == f_up and src_col != fname:
                        tgt = src_col
                    select_cols.append(f'    {origin}."{src_col}" AS "{tgt}"')
                    cqn_cols.append(self.build_cqn_col(src_col, tgt, table_alias=origin))
                    node_out_schema[f_up] = tgt
                    self._register_element(f, elements, repo_fields, effective_tgt=tgt)
                    self._register_element(f, node_elements, repo_fields, effective_tgt=tgt)
            if not select_cols:
                select_cols = ["    L.*", "    R.*"]
                cqn_cols = ["*"]

            from_l_tier = self.qualify_name(left_alias) if view_mode == "multi_view" and left_alias in artifacts else left_alias
            from_r_tier = self.qualify_name(right_alias) if view_mode == "multi_view" and right_alias in artifacts else right_alias
            node_sql = (
                f"    SELECT\n"
                + ",\n".join(select_cols)
                + f'\n    FROM "{from_l_tier}" AS L\n'
                + f'    {join_type} JOIN "{from_r_tier}" AS R\n'
                + f"      ON {on_clause}"
            )
            tier_sql = (
                f"SELECT\n"
                + ",\n".join(select_cols)
                + f'\nFROM "{from_l_tier}" AS L\n'
                + f'{join_type} JOIN "{from_r_tier}" AS R\n'
                + f"  ON {on_clause}"
            )
            inlined_sql = (
                f"SELECT\n"
                + ",\n".join(select_cols)
                + f'\nFROM {_inlined_from_sql(left_alias, "L")}\n'
                + f'{join_type} JOIN {_inlined_from_sql(right_alias, "R")}\n'
                + f"  ON {on_clause}"
            )
            tier_cqn = self.build_cqn_select(
                {"join": cqn_join_kind, "args": [_tier_cqn_ref(left_alias, "L"), _tier_cqn_ref(right_alias, "R")], "on": on_cqn},
                cqn_cols,
            )
            flat_cqn = self.build_cqn_select(
                {"join": cqn_join_kind, "args": [_flat_cqn_source(left_alias, "L"), _flat_cqn_source(right_alias, "R")], "on": on_cqn},
                cqn_cols,
            )
            ctes.append((node_id, node_sql))
            layer_steps.append({
                "layer": len(ctes),
                "node_id": node_id,
                "operation": f"{join_type} JOIN",
                "inputs": [left_alias, right_alias],
                "sql": node_sql,
            })

        # 3. Union Node (with Branch Column Alignment & CAST(NULL) padding)
        elif op == "UNION":
            branches = node.get("branches", [])
            branch_aliases = [
                self._resolve_node_recursive(
                    b, ctes, layer_steps, elements, associations, depth + 1, next_anc,
                    memo_alias, memo_schema, part_providers, repo_fields, entity_targets,
                    col_renames, col_excluded, strict_associations, warnings, view_mode, current_hcpr, node_prefix,
                    node_artifacts=artifacts,
                )
                for b in branches
            ]
            fields = node.get("fields", [])
            if not fields and repo_fields:
                fields = list(repo_fields.values())

            union_selects: List[str] = []
            inlined_union_selects: List[str] = []
            tier_union_cqn_branches: List[Dict[str, Any]] = []
            flat_union_cqn_branches: List[Dict[str, Any]] = []

            for b_idx, b_alias in enumerate(branch_aliases):
                b_node = branches[b_idx] if b_idx < len(branches) else {}
                b_map = b_node.get("field_mappings") or {}
                b_schema = memo_schema.get(b_alias, {})
                cols: List[str] = []
                b_cqn_cols: List[Any] = []
                for f in fields:
                    if not f.get("include", True):
                        continue
                    fname = f.get("name", "")
                    if not fname or self.is_sid_field(fname):
                        continue
                    f_up = fname.upper().strip()
                    if f_up in combined_excluded and not b_schema.get(f_up):
                        continue
                    mapped_src = b_map.get(f_up, fname)
                    tgt = str(f.get("target_column") or fname).strip() or fname
                    if str(mapped_src).startswith("'") and str(mapped_src).endswith("'"):
                        cols.append(f'      {mapped_src} AS "{tgt}"')
                        b_cqn_cols.append({"val": str(mapped_src)[1:-1], "as": tgt})
                    elif b_schema and str(mapped_src).upper() not in b_schema and not b_map:
                        rspec = repo_fields.get(f_up, {})
                        sql_t = _bw_type_to_hana_sql_cast(
                            f.get("type") or rspec.get("type", "CHAR"),
                            int(f.get("length") or rspec.get("length") or 30),
                            int(f.get("decimals") if f.get("decimals") is not None else (rspec.get("decimals") or 0)),
                        )
                        cols.append(f'      CAST(NULL AS {sql_t}) AS "{tgt}"')
                        b_cqn_cols.append({"val": None, "as": tgt})
                    else:
                        actual_src = _tx_col(mapped_src, b_schema)
                        if tgt.upper() == f_up and actual_src != fname:
                            tgt = actual_src
                        cols.append(f'      "{actual_src}"' if tgt == actual_src else f'      "{actual_src}" AS "{tgt}"')
                        b_cqn_cols.append(self.build_cqn_col(actual_src, tgt))
                    node_out_schema[f_up] = tgt
                    self._register_element(f, elements, repo_fields, effective_tgt=tgt)
                    self._register_element(f, node_elements, repo_fields, effective_tgt=tgt)
                select_part = ",\n".join(cols) if cols else "      *"
                from_b_tier = self.qualify_name(b_alias) if view_mode == "multi_view" and b_alias in artifacts else b_alias
                union_selects.append(f'    SELECT\n{select_part}\n    FROM "{from_b_tier}"')
                inlined_union_selects.append(f'SELECT\n{select_part}\nFROM {_inlined_from_sql(b_alias)}')
                tier_union_cqn_branches.append(self.build_cqn_select(_tier_cqn_ref(b_alias), b_cqn_cols or ["*"]))
                flat_union_cqn_branches.append(self.build_cqn_select(_flat_cqn_source(b_alias), b_cqn_cols or ["*"]))

            node_sql = "\n    UNION ALL\n".join(union_selects) if union_selects else '    SELECT * FROM "UNKNOWN"'
            tier_sql = "\n\nUNION ALL\n\n".join(s.strip() for s in union_selects) if union_selects else 'SELECT * FROM "UNKNOWN"'
            inlined_sql = "\n\nUNION ALL\n\n".join(inlined_union_selects) if inlined_union_selects else 'SELECT * FROM "UNKNOWN"'
            tier_cqn = self.build_cqn_union(tier_union_cqn_branches, union_all=True) if tier_union_cqn_branches else self.build_cqn_select({"ref": ["UNKNOWN"]}, ["*"])
            flat_cqn = self.build_cqn_union(flat_union_cqn_branches, union_all=True) if flat_union_cqn_branches else self.build_cqn_select({"ref": ["UNKNOWN"]}, ["*"])
            ctes.append((node_id, node_sql))
            layer_steps.append({
                "layer": len(ctes),
                "node_id": node_id,
                "operation": "UNION ALL",
                "inputs": branch_aliases,
                "sql": node_sql,
            })

        # 4. Projection / Aggregation Node
        else:
            src = node.get("source", "UNKNOWN_SOURCE")
            if isinstance(src, dict):
                src_alias = self._resolve_node_recursive(
                    src, ctes, layer_steps, elements, associations, depth + 1, next_anc,
                    memo_alias, memo_schema, part_providers, repo_fields, entity_targets,
                    col_renames, col_excluded, strict_associations, warnings, view_mode, current_hcpr, node_prefix,
                    node_artifacts=artifacts,
                )
            else:
                src_up = str(src).upper().strip()
                part_providers.append(src)
                src_obj = self._lookup_obj(src)
                if (
                    src_obj
                    and src_obj.get("object_type") == "COMPOSITE_PROVIDER"
                    and src_up != current_hcpr
                    and f"HCPR:{src_up}" not in ancestors
                    and view_mode == "flattened_cte"
                ):
                    sub_meta = src_obj.get("raw_metadata", {})
                    sub_tree = sub_meta.get("tree") or self._build_tree_from_metadata(src, sub_meta)
                    src_alias = self._resolve_node_recursive(
                        sub_tree, ctes, layer_steps, elements, associations, depth + 1,
                        ancestors | {f"HCPR:{src_up}"}, memo_alias, memo_schema, part_providers, repo_fields,
                        entity_targets, col_renames, col_excluded, strict_associations, warnings, view_mode,
                        src_up, node_prefix=f"{src_up}__", node_artifacts=artifacts,
                    )
                else:
                    src_alias = self.qualify_name(entity_targets.get(src_up, src))
                    b_schema = self._source_col_schema(src)
                    excl = col_excluded.get(src_up, set())
                    ren = col_renames.get(src_up, {})
                    memo_schema[src_alias] = {k: ren.get(k, k) for k in b_schema if k not in excl}

            s_schema = memo_schema.get(src_alias, {})
            fields = node.get("fields", [])
            where_clause = node.get("where", "")

            cols: List[str] = []
            cqn_cols: List[Any] = []
            if fields:
                for f in fields:
                    if not f.get("include", True):
                        continue
                    fname = f.get("name", "")
                    if not fname or self.is_sid_field(fname):
                        continue
                    f_up = fname.upper().strip()
                    if _is_excluded(fname, s_schema if s_schema else None) and f_up in combined_excluded:
                        continue
                    actual_src = _tx_col(fname, s_schema)
                    tgt = str(f.get("target_column") or fname).strip() or fname
                    if tgt.upper() == f_up and actual_src != fname:
                        tgt = actual_src
                    cols.append(f'    "{actual_src}"' if tgt == actual_src else f'    "{actual_src}" AS "{tgt}"')
                    cqn_cols.append(self.build_cqn_col(actual_src, tgt))
                    node_out_schema[f_up] = tgt
                    self._register_element(f, elements, repo_fields, effective_tgt=tgt)
                    self._register_element(f, node_elements, repo_fields, effective_tgt=tgt)
            if not cols:
                cols = ["    *"]
                cqn_cols = ["*"]

            from_src_tier = self.qualify_name(src_alias) if view_mode == "multi_view" and src_alias in artifacts else src_alias
            node_sql = "    SELECT\n" + ",\n".join(cols) + f'\n    FROM "{from_src_tier}"'
            tier_sql = "SELECT\n" + ",\n".join(cols) + f'\nFROM "{from_src_tier}"'
            inlined_sql = "SELECT\n" + ",\n".join(cols) + f'\nFROM {_inlined_from_sql(src_alias)}'
            if where_clause:
                node_sql += f"\n    WHERE {where_clause}"
                tier_sql += f"\nWHERE {where_clause}"
                inlined_sql += f"\nWHERE {where_clause}"

            tier_cqn = self.build_cqn_select(_tier_cqn_ref(src_alias), cqn_cols)
            flat_cqn = self.build_cqn_select(_flat_cqn_source(src_alias), cqn_cols)

            ctes.append((node_id, node_sql))
            layer_steps.append({
                "layer": len(ctes),
                "node_id": node_id,
                "operation": op,
                "inputs": [src_alias],
                "sql": node_sql,
            })

        artifacts[node_id] = {
            "operation": op,
            "tier_sql": tier_sql,
            "inlined_sql": inlined_sql,
            "tier_cqn": tier_cqn,
            "flat_cqn": flat_cqn,
            "elements": node_elements,
        }
        memo_alias[node_id] = node_id
        memo_schema[node_id] = node_out_schema

        # Process Semantic Associations if defined on the node
        for assoc in node.get("associations", []):
            field = assoc.get("field", "")
            target_io = assoc.get("target_io", "")
            if field and target_io and not self.is_sid_field(field):
                if strict_associations and not self._lookup_obj(target_io):
                    continue
                target_entity = self.qualify_name(target_io)
                eff_field = node_out_schema.get(field.upper(), field)
                associations[f"to_{target_io}"] = {
                    "type": "cds.Association",
                    "target": target_entity,
                    "on": [{"ref": [eff_field]}, "=", {"ref": [f"to_{target_io}", target_io]}],
                }

        return node_id

    def _register_element(
        self,
        field_def: Dict[str, Any],
        elements: Dict[str, Any],
        repo_fields: Optional[Dict[str, Dict[str, Any]]] = None,
        effective_tgt: Optional[str] = None,
    ) -> None:
        """Register field into CSN elements dictionary with real repository/CDS primitive types."""
        src_name = str(field_def.get("name", "")).strip()
        tgt_name = str(effective_tgt or field_def.get("target_column") or src_name).strip()
        if not tgt_name or tgt_name in elements or self.is_sid_field(tgt_name):
            return

        rspec = (repo_fields or {}).get(src_name.upper(), {})
        ftype = field_def.get("type") or rspec.get("type") or "CHAR"
        flen = int(field_def.get("length") or rspec.get("length") or 30)
        fdec = int(field_def.get("decimals") if field_def.get("decimals") is not None else (rspec.get("decimals") or 0))
        is_key = bool(field_def.get("is_key", rspec.get("is_key", False)))
        label = field_def.get("label") or rspec.get("label") or tgt_name

        csn_type_info = self.map_bw_datatype_to_csn(ftype, flen, fdec)
        elem: Dict[str, Any] = {
            **csn_type_info,
            "@EndUserText.label": label,
        }
        if is_key:
            elem["key"] = True
        unit_ref = field_def.get("unit_ref") or rspec.get("unit_ref")
        curr_ref = field_def.get("curr_ref") or rspec.get("curr_ref")
        if unit_ref:
            elem["@Semantics.quantity.unitOfMeasure"] = unit_ref
        if curr_ref:
            elem["@Semantics.amount.currencyCode"] = curr_ref
        if self.is_measure_element(tgt_name, elem):
            elem["@Analytics.measure"] = True
            elem["@Aggregation.default"] = "#SUM"

        elements[tgt_name] = elem
