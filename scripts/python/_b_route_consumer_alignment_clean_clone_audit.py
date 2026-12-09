"""Clean clone audit."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _check_clean_clone_required_files(_owner, diagnostics, root):
    formal_missing: list[str] = []
    for name in _owner.schema_resources.FORMAL:
        rel_s = f"docs/planning/b-route/schemas/{name}.schema.json"
        ok_s, code_s, msg_s = _owner._safe_existing_file(root, rel_s, allow_logs=False)
        if not ok_s:
            formal_missing.append(rel_s)
            diagnostics.append(_owner._diag(
                code_s or _owner.codec.ReasonCode.FILE_NOT_FOUND,
                _owner.codec.Stage.SCHEMA,
                rel_s,
                "7 FORMAL B-route schemas versioned in Git",
                msg_s,
                rel_s,
            ))

    required_gov_files = (
        "docs/workflows/chapter3-source-set.json",
        "docs/gdd/GDD-NEWROUGE-REWARD-PRODUCTION-ADAPTER-V1.md",
        "docs/planning/b-route/reward-scope-baseline.v1.json",
        "docs/planning/b-route/reward-dual-path-evidence.v1.json",
        "docs/planning/b-route/migration-closeout.v1.json",
        *_owner.REQUIRED_WORKFLOW_DOCS,
        "knowledge/policies/source-exclusions.v1.json",
        "knowledge/policies/consumer-policies.v1.json",
    )
    missing_gov_files: list[str] = []
    for mg in required_gov_files:
        ok_g, code_g, msg_g = _owner._safe_existing_file(root, mg, allow_logs=False)
        if not ok_g:
            missing_gov_files.append(mg)
            diagnostics.append(_owner._diag(
                code_g or _owner.codec.ReasonCode.FILE_NOT_FOUND,
                _owner.codec.Stage.PATH,
                mg,
                "versioned minimal governance file",
                msg_g,
                mg,
            ))
    return formal_missing, missing_gov_files


def _verify_clean_clone_exclusions(_owner, diagnostics, root):
    excluded_prefixes: set[str] = set()
    exclusions_ok = False
    builder_excluded_probe: dict[str, bool] = {}
    excl_rel = "knowledge/policies/source-exclusions.v1.json"
    try:
        excl_doc = _owner.codec.strict_json_loads(_owner._safe_read_bytes(root, excl_rel, allow_logs=False))
        for rule in excl_doc.get("rules", []):
            if isinstance(rule, dict) and rule.get("disposition") == "excluded":
                pref = rule.get("path_prefix")
                if isinstance(pref, str):
                    excluded_prefixes.add(pref.strip("/"))
        required_exclusions = {"logs", "backup", "docs/migration"}
        missing_exclusions = sorted(required_exclusions - excluded_prefixes)
        builder_excluded_probe = {
            "logs/ci/x.json": bool(_owner.knowledge_catalog_builder._excluded("logs/ci/x.json", excl_doc)),
            "backup/x.md": bool(_owner.knowledge_catalog_builder._excluded("backup/x.md", excl_doc)),
            "docs/migration/x.md": bool(_owner.knowledge_catalog_builder._excluded("docs/migration/x.md", excl_doc)),
        }
        builder_ok = all(builder_excluded_probe.values())
        exclusions_ok = len(missing_exclusions) == 0 and builder_ok
        if missing_exclusions or not builder_ok:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
                _owner.codec.Stage.CONTENT,
                excl_rel,
                {"required_exclusions": sorted(required_exclusions), "builder_excluded": True},
                {"missing_exclusions": missing_exclusions, "builder_excluded_probe": builder_excluded_probe},
                excl_rel,
            ))
    except (OSError, ValueError, _owner.codec.CodecError) as exc:
        diagnostics.append(_owner._diag(
            _owner._classify_read_exc(exc) if not isinstance(exc, _owner.codec.CodecError) else exc.diagnostic.reason_code,
            _owner.codec.Stage.DECODE,
            excl_rel,
            "valid knowledge/policies/source-exclusions.v1.json",
            str(exc)[:200],
            excl_rel,
        ))
    return excluded_prefixes, exclusions_ok, builder_excluded_probe


def _verify_isolated_clean_clone(_owner, diagnostics, root, probe_temp_contracts):
    clean_clone_verified = False
    clean_clone_details: dict[str, _owner.Any] = {
        "executed": False,
        "clean_clone_verified": False,
        "bundle_valid": False,
        "projection_valid": False,
    }
    if not probe_temp_contracts:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            _owner.codec.Stage.BUNDLE,
            "clean_clone_without_logs",
            "clean-clone probe with empty logs/ executed",
            "skip_live_probes",
            None,
        ))
    else:
        with _owner.tempfile.TemporaryDirectory(prefix="nr-b-clean-clone-") as tmpdir:
            clone_root = _owner.Path(tmpdir) / "clone"
            clone_root.mkdir()
            (clone_root / "logs").mkdir()
            _owner._build_minimal_committed_b_repo(
                clone_root, root, include_task_bindings=True, multi_plan_shared_task=True, include_non_flow_req=True,
            )
            logs_files_count = sum(1 for _ in (clone_root / "logs").rglob("*") if _.is_file())
            clone_schemas_dir = clone_root / "docs/planning/b-route/schemas"
            loaded_schemas = _owner.schema_resources.resources(clone_schemas_dir, auxiliary=True)
            schemas_checked_ok = True
            try:
                import jsonschema

                for name in _owner.schema_resources.FORMAL:
                    s_raw = _owner._safe_read_bytes(clone_root, f"docs/planning/b-route/schemas/{name}.schema.json", allow_logs=False)
                    s_obj = _owner.codec.strict_json_loads(s_raw)
                    jsonschema.Draft202012Validator.check_schema(s_obj)
            except Exception:
                schemas_checked_ok = False
            bundle_res = _owner._validate_probe_bundle(clone_root)
            proj_res = _owner.projection.build_b_route_knowledge_projection(clone_root, mode="workspace_preview")
            clean_clone_verified = (
                logs_files_count == 0
                and len(loaded_schemas) >= len(_owner.schema_resources.FORMAL)
                and schemas_checked_ok
                and bool(bundle_res.ok)
                and proj_res.get("ok") is True
            )
            clean_clone_details = {
                "executed": True,
                "clean_clone_verified": clean_clone_verified,
                "empty_logs_file_count": logs_files_count,
                "schemas_loaded": len(loaded_schemas),
                "clone_schemas_valid": schemas_checked_ok,
                "bundle_valid": bool(bundle_res.ok),
                "projection_valid": proj_res.get("ok") is True,
                "requires_logs_committed_in_git": False,
            }
            if not clean_clone_verified:
                diagnostics.append(_owner._diag(
                    _owner.codec.ReasonCode.CONFLICT,
                    _owner.codec.Stage.BUNDLE,
                    "clean_clone_without_logs",
                    "versioned governance and schemas validate cleanly with empty logs/",
                    clean_clone_details,
                    None,
                ))
    return clean_clone_verified, clean_clone_details


def _audit_codec_file_shape(
    _owner, tree, py_file, rel, ckey_ast, duplicate_codec_violations, reward_hack_violations,
):
    file_dup_viols: list[dict[str, _owner.Any]] = []
    file_rew_viols: list[dict[str, _owner.Any]] = []
    check_codec = py_file.name != "_b_route_codec.py"
    check_json_loads = check_codec and (py_file.name not in _owner.LEGACY_JSON_LOADS_ALLOWLIST)
    check_formal = py_file.name != "_b_route_schema_resources.py"
    check_reward = py_file.name != "_b_route_consumer_alignment.py"

    for node in _owner.ast.walk(tree):
        if check_codec:
            if isinstance(node, _owner.ast.ClassDef) and node.name in {"ReasonCode", "Stage"}:
                file_dup_viols.append({"file": rel, "kind": "duplicate_enum_class", "symbol": node.name})
            elif isinstance(node, _owner.ast.FunctionDef) and node.name == "strict_json_loads":
                file_dup_viols.append({"file": rel, "kind": "duplicate_codec_function", "symbol": node.name})
            elif isinstance(node, (_owner.ast.Assign, _owner.ast.AnnAssign)):
                for var_name, val in _owner._iter_assignment_targets(node):
                    if var_name in {"ReasonCode", "Stage"} and _owner._is_functional_enum_call(val):
                        file_dup_viols.append({"file": rel, "kind": "duplicate_functional_enum", "symbol": var_name})
                    if var_name in {"CODEC_VERSION", "PROJECTION_CODEC"} and isinstance(val, _owner.ast.Constant) and isinstance(val.value, str):
                        file_dup_viols.append({"file": rel, "kind": "duplicate_codec_constant", "symbol": var_name})
            elif (
                check_json_loads
                and isinstance(node, _owner.ast.Call)
                and isinstance(node.func, _owner.ast.Attribute)
                and node.func.attr == "loads"
                and isinstance(node.func.value, _owner.ast.Name)
                and node.func.value.id == "json"
            ):
                file_dup_viols.append({
                    "file": rel,
                    "kind": "unapproved_private_json_loads",
                    "symbol": f"json.loads@L{node.lineno}",
                })
        if check_formal and isinstance(node, (_owner.ast.Assign, _owner.ast.AnnAssign)):
            for var_name, val in _owner._iter_assignment_targets(node):
                if var_name == "FORMAL" and isinstance(val, (_owner.ast.Tuple, _owner.ast.List, _owner.ast.Set)):
                    elems = {
                        e.value for e in val.elts
                        if isinstance(e, _owner.ast.Constant) and isinstance(e.value, str)
                    }
                    if {"common", "policy", "plan", "binding", "origins", "commit", "catalog"} <= elems:
                        file_dup_viols.append({"file": rel, "kind": "duplicate_formal_schema_registry", "symbol": "FORMAL"})
        if check_reward and isinstance(node, (_owner.ast.FunctionDef, _owner.ast.AsyncFunctionDef)):
            lname = node.name.lower()
            if "reward" in lname and any(tok in lname for tok in ("bypass", "exempt", "skip", "hack", "override")):
                file_rew_viols.append({"file": rel, "symbol": node.name, "line": node.lineno})

    stored_audit = (_owner.copy.deepcopy(file_dup_viols), _owner.copy.deepcopy(file_rew_viols))
    with _owner._ALIGN_CACHE_LOCK:
        if len(_owner._PY_CODEC_AUDIT_CACHE) >= 256:
            _owner._PY_CODEC_AUDIT_CACHE.clear()
        _owner._PY_CODEC_AUDIT_CACHE[ckey_ast] = stored_audit
    duplicate_codec_violations.extend(file_dup_viols)
    reward_hack_violations.extend(file_rew_viols)


def _append_codec_audit_diagnostics(_owner, diagnostics, duplicate_codec_violations, reward_hack_violations):
    for viol in duplicate_codec_violations:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.DUPLICATE_OWNER,
            _owner.codec.Stage.CONTENT,
            viol["file"],
            "single canonical codec (_b_route_codec.py) and formal schema registry (_b_route_schema_resources.py)",
            viol,
            viol["file"],
        ))
    for viol in reward_hack_violations:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            viol["file"],
            "generic B-route gates without Reward-only bypass/exemption hacks",
            viol,
            viol["file"],
        ))


def _build_clean_clone_alignment_result(
    _owner, diagnostics, formal_missing, missing_gov_files, excluded_prefixes, exclusions_ok,
    builder_excluded_probe, clean_clone_verified, clean_clone_details, duplicate_codec_violations,
    reward_hack_violations,
):
    return {
        "ok": len(diagnostics) == 0,
        "formal_schemas_present": len(formal_missing) == 0,
        "minimal_governance_files_present": len(missing_gov_files) == 0,
        "logs_excluded_from_knowledge_search": exclusions_ok,
        "excluded_prefixes_checked": sorted(excluded_prefixes & {"logs", "backup", "docs/migration"}),
        "knowledge_builder_excluded_probe": builder_excluded_probe,
        "clean_clone_verified": clean_clone_verified,
        "clean_clone": clean_clone_details,
        "duplicate_codec_violations": duplicate_codec_violations,
        "zero_duplicate_codec_verified": len(duplicate_codec_violations) == 0,
        "generic_b_route_ready_without_reward_hacks": len(reward_hack_violations) == 0,
        "reward_hack_violations": reward_hack_violations,
        "diagnostics": diagnostics,
    }


def _iter_assignment_targets(_owner, node: ast.AST) -> list[tuple[str, ast.AST | None]]:
    """Extract (var_name, value_node) from both ast.Assign and ast.AnnAssign."""
    pairs: list[tuple[str, _owner.ast.AST | None]] = []
    if isinstance(node, _owner.ast.Assign):
        for target in node.targets:
            if isinstance(target, _owner.ast.Name):
                pairs.append((target.id, node.value))
    elif isinstance(node, _owner.ast.AnnAssign) and isinstance(node.target, _owner.ast.Name):
        pairs.append((node.target.id, node.value))
    return pairs


def _is_functional_enum_call(_owner, val: ast.AST | None) -> bool:
    if not isinstance(val, _owner.ast.Call):
        return False
    func = val.func
    if isinstance(func, _owner.ast.Name) and func.id in {"Enum", "StrEnum", "IntEnum"}:
        return True
    if isinstance(func, _owner.ast.Attribute) and func.attr in {"Enum", "StrEnum", "IntEnum"}:
        return True
    return False


def _audit_git_layout_clean_clone_and_codec(_owner, root: Path, *, probe_temp_contracts: bool) -> dict[str, Any]:
    """AC-4: Minimal Git layout vs logs/**, clean-clone check, exclusions, and zero duplicate codec/reward hacks."""
    diagnostics: list[dict[str, _owner.Any]] = []

    # 1. Verify versioned minimal governance tree exists via safe_input + no_reparse.
    formal_missing, missing_gov_files = _check_clean_clone_required_files(_owner, diagnostics, root)

    # 2. Verify Knowledge search exclusions via policy AND live _knowledge_catalog_builder._excluded probe.
    excluded_prefixes, exclusions_ok, builder_excluded_probe = _verify_clean_clone_exclusions(
        _owner, diagnostics, root,
    )

    # 3. Clean-clone verification with an EMPTY logs/ directory (fail-closed when skipped!).
    clean_clone_verified, clean_clone_details = _verify_isolated_clean_clone(
        _owner, diagnostics, root, probe_temp_contracts,
    )

    # 4. Zero duplicate codec / formal schema owners / unapproved json.loads across ALL scripts/python/*b_route*.py.
    duplicate_codec_violations: list[dict[str, _owner.Any]] = []
    reward_hack_violations: list[dict[str, _owner.Any]] = []
    scripts_py, scripts_py_err = _owner._safe_dir_ready(root, "scripts/python")
    if scripts_py_err is not None:
        diagnostics.append(scripts_py_err)
    elif scripts_py is not None:
        for py_file in sorted(scripts_py.glob("*b_route*.py")):
            rel = f"scripts/python/{py_file.name}"
            try:
                raw = _owner._safe_read_bytes(root, rel, allow_logs=False)
                raw_dg = _owner.codec.raw_digest(raw)
                ckey_ast = (rel, raw_dg)
                with _owner._ALIGN_CACHE_LOCK:
                    cached_audit = _owner._PY_CODEC_AUDIT_CACHE.get(ckey_ast)
                if cached_audit is not None:
                    duplicate_codec_violations.extend(_owner.copy.deepcopy(cached_audit[0]))
                    reward_hack_violations.extend(_owner.copy.deepcopy(cached_audit[1]))
                    continue
                tree = _owner.ast.parse(raw.decode("utf-8-sig"))
            except (OSError, ValueError, SyntaxError, UnicodeDecodeError) as exc:
                diagnostics.append(_owner._diag(
                    _owner._classify_read_exc(exc) if not isinstance(exc, SyntaxError) else _owner.codec.ReasonCode.INVALID_JSON,
                    _owner.codec.Stage.CONTENT,
                    rel,
                    "parseable Python module without reparse",
                    str(exc)[:200],
                    rel,
                ))
                continue

            _audit_codec_file_shape(
                _owner, tree, py_file, rel, ckey_ast, duplicate_codec_violations, reward_hack_violations,
            )

    _append_codec_audit_diagnostics(_owner, diagnostics, duplicate_codec_violations, reward_hack_violations)

    return _build_clean_clone_alignment_result(
        _owner, diagnostics, formal_missing, missing_gov_files, excluded_prefixes, exclusions_ok,
        builder_excluded_probe, clean_clone_verified, clean_clone_details, duplicate_codec_violations,
        reward_hack_violations,
    )
