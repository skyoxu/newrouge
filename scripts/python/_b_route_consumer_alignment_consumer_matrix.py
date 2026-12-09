"""Consumer matrix."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _read_consumer_matrix_source(_owner, cid, mod_path, item_diags, sha, root):
    try:
        raw = _owner._safe_read_bytes(root, mod_path, allow_logs=False)
        sha = _owner._sha256_bytes(raw)
    except (OSError, ValueError) as exc:
        item_diags.append(_owner._diag(
            _owner._classify_read_exc(exc),
            _owner.codec.Stage.PATH,
            cid,
            f"readable consumer file {mod_path}",
            str(exc)[:200],
            mod_path,
        ))
        raw = None
    return sha, raw


def _audit_consumer_python_contract(_owner, spec, cid, mod_path, symbol, item_diags, raw):
    try:
        defs, imports, names, strings, stmt_count = _owner._extract_python_ast_info(raw)
    except (SyntaxError, UnicodeDecodeError) as exc:
        item_diags.append(_owner._diag(
            _owner.codec.ReasonCode.INVALID_UTF8 if isinstance(exc, UnicodeDecodeError) else _owner.codec.ReasonCode.INVALID_JSON,
            _owner.codec.Stage.CONTENT,
            cid,
            "valid UTF-8 Python module",
            str(exc)[:200],
            mod_path,
        ))
        defs, imports, names, strings, stmt_count = set(), set(), set(), set(), 0

    if stmt_count < 2:
        item_diags.append(_owner._diag(
            _owner.codec.ReasonCode.SEMANTIC_ERROR,
            _owner.codec.Stage.CONTENT,
            cid,
            "non-stub consumer implementation (summary-only stub rejected)",
            f"stmt_count={stmt_count}",
            mod_path,
        ))

    if symbol and symbol not in (defs | names):
        item_diags.append(_owner._diag(
            _owner.codec.ReasonCode.MISSING_REQUIRED_FIELD,
            _owner.codec.Stage.CONTENT,
            cid,
            f"Python symbol {symbol}",
            "missing",
            mod_path,
        ))

    own_mod = _owner.Path(mod_path).stem
    effective_mods = imports | ({own_mod} if own_mod in _owner.PUBLIC_CONTRACT_MODULES else set())
    public_contracts = sorted(effective_mods & _owner.PUBLIC_CONTRACT_MODULES)

    missing_mods = [m for m in spec["required_contract_modules"] if m not in effective_mods]
    if missing_mods:
        item_diags.append(_owner._diag(
            _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            _owner.codec.Stage.CONTENT,
            cid,
            list(spec["required_contract_modules"]),
            {"missing_contract_modules": missing_mods},
            mod_path,
        ))

    all_tokens = names | strings | imports
    missing_tokens = [tok for tok in spec["required_call_tokens"] if tok not in all_tokens]
    if missing_tokens:
        item_diags.append(_owner._diag(
            _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            _owner.codec.Stage.CONTENT,
            cid,
            list(spec["required_call_tokens"]),
            {"missing_call_tokens": missing_tokens},
            mod_path,
        ))

    shared_task_supported = bool(all_tokens & _owner._SHARED_TASK_TOKENS)
    if spec["shared_task_expected"] and not shared_task_supported:
        item_diags.append(_owner._diag(
            _owner.codec.ReasonCode.SEMANTIC_ERROR,
            _owner.codec.Stage.CONTENT,
            cid,
            "shared-Task multi-scope handling via public resolver/gate/closure",
            "not_detected",
            mod_path,
        ))
    return public_contracts, shared_task_supported


def _audit_consumer_runtime_contract(_owner, spec, cid, mod_path, symbol, item_diags, raw):
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        item_diags.append(_owner._diag(
            _owner.codec.ReasonCode.INVALID_UTF8,
            _owner.codec.Stage.DECODE,
            cid,
            "valid UTF-8 document/script",
            str(exc)[:200],
            mod_path,
        ))
        text = ""
    if not text.strip():
        item_diags.append(_owner._diag(
            _owner.codec.ReasonCode.SEMANTIC_ERROR,
            _owner.codec.Stage.CONTENT,
            cid,
            "nonempty consumer document/script",
            "empty",
            mod_path,
        ))
    if symbol and symbol not in text:
        item_diags.append(_owner._diag(
            _owner.codec.ReasonCode.MISSING_REQUIRED_FIELD,
            _owner.codec.Stage.CONTENT,
            cid,
            f"symbol {symbol}",
            "missing",
            mod_path,
        ))
    missing_tokens = [tok for tok in spec["required_call_tokens"] if tok not in text]
    if missing_tokens:
        item_diags.append(_owner._diag(
            _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            _owner.codec.Stage.CONTENT,
            cid,
            list(spec["required_call_tokens"]),
            {"missing_tokens": missing_tokens},
            mod_path,
        ))
    shared_task_supported = any(tok in text for tok in _owner._SHARED_TASK_TOKENS)
    return shared_task_supported


def _audit_consumer_case_evidence(
    _owner, spec, cid, item_diags, verified_pass_refs, verified_fail_refs, root,
):
    for test_file, sym_name in spec["pass_evidence_refs"]:
        ok_ref, detail = _owner._verify_test_evidence_ref(root, test_file, sym_name)
        if ok_ref:
            verified_pass_refs.append(detail)
        else:
            item_diags.append(_owner._diag(
                _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
                _owner.codec.Stage.REFERENCE,
                cid,
                f"existing pass test evidence {test_file}::{sym_name}",
                detail,
                test_file,
            ))

    for test_file, sym_name in spec["fail_evidence_refs"]:
        ok_ref, detail = _owner._verify_test_evidence_ref(root, test_file, sym_name)
        if ok_ref:
            verified_fail_refs.append(detail)
        else:
            item_diags.append(_owner._diag(
                _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
                _owner.codec.Stage.REFERENCE,
                cid,
                f"existing fail/negative test evidence {test_file}::{sym_name}",
                detail,
                test_file,
            ))


def _record_consumer_matrix_case(
    _owner, diagnostics, entries, group_map, spec, cid, group, mod_path, symbol, runtime_applicable,
    item_diags, sha, public_contracts, shared_task_supported, verified_pass_refs, verified_fail_refs,
):
    if item_diags:
        status = "blocked"
    elif not runtime_applicable:
        status = "not_applicable"
    else:
        status = "passed"
    diagnostics.extend(item_diags)
    row = {
        "consumer_id": cid,
        "group": group,
        "entrypoint_kind": spec["entrypoint_kind"],
        "runtime_gate_applicable": runtime_applicable,
        "module_path": mod_path,
        "symbol": symbol,
        "sha256": sha,
        "actual_read_paths": list(spec["actual_read_paths"]),
        "actual_write_paths": list(spec["actual_write_paths"]),
        "public_contracts_used": public_contracts,
        "shared_task_multi_scope_supported": shared_task_supported,
        "valid_input_contract": spec["valid_input_contract"],
        "pass_evidence_refs": verified_pass_refs,
        "fail_evidence_refs": verified_fail_refs,
        "status": status,
        "remaining_epic5_items": list(spec["remaining_epic5_items"]),
        "diagnostics": item_diags,
    }
    entries.append(row)
    if group in group_map:
        group_map[group].append(row)
    return row


def _summarize_consumer_matrix(_owner, diagnostics, entries, group_names, group_map):
    registered_pairs = {(r["module_path"], r["symbol"]) for r in entries}
    registered_paths = {r["module_path"] for r in entries}
    expected_inventory_pairs: list[tuple[str, str | None]] = [
        (p, s)
        for _g, _d, _a, _e, pairs in _owner.inventory.GROUPS
        for p, s in pairs
    ]
    missing_inventory_pairs = [
        {"path": p, "symbol": s}
        for p, s in expected_inventory_pairs
        if (s is not None and (p, s) not in registered_pairs) or (s is None and p not in registered_paths)
    ]
    if missing_inventory_pairs:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            _owner.codec.Stage.BUNDLE,
            "inventory_groups_coverage",
            f"all {len(expected_inventory_pairs)} (path, symbol) entries from _b_route_inventory.GROUPS",
            {"missing_inventory_entries": missing_inventory_pairs},
            None,
        ))

    missing_groups = [g for g in group_names if not group_map.get(g)]
    if missing_groups:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            _owner.codec.Stage.BUNDLE,
            "consumer_matrix",
            list(group_names),
            {"missing_groups": missing_groups},
            None,
        ))

    passed_count = sum(1 for row in entries if row["status"] == "passed")
    blocked_count = sum(1 for row in entries if row["status"] == "blocked")
    na_count = sum(1 for row in entries if row["status"] == "not_applicable")
    direct_count = sum(1 for row in entries if row["entrypoint_kind"] == "direct_script" and row["status"] == "passed")
    shared_task_count = sum(1 for row in entries if row["shared_task_multi_scope_supported"] and row["status"] == "passed")

    group_summary = {
        g: {
            "total": len(rows),
            "passed": sum(1 for r in rows if r["status"] == "passed"),
            "blocked": sum(1 for r in rows if r["status"] == "blocked"),
            "not_applicable": sum(1 for r in rows if r["status"] == "not_applicable"),
            "consumer_ids": [r["consumer_id"] for r in rows],
        }
        for g, rows in group_map.items()
    }

    return {
        "ok": blocked_count == 0 and not missing_groups and not missing_inventory_pairs,
        "summary_only_claim_rejected": True,
        "groups_expected": len(group_names),
        "groups_covered": sum(1 for g in group_names if group_map.get(g)),
        "inventory_entries_expected": len(expected_inventory_pairs),
        "inventory_entries_covered": len(expected_inventory_pairs) - len(missing_inventory_pairs),
        "total_consumers": len(entries),
        "passed_count": passed_count,
        "blocked_count": blocked_count,
        "not_applicable_count": na_count,
        "direct_underlying_scripts_verified": direct_count,
        "shared_task_multi_scope_consumers_verified": shared_task_count,
        "group_summary": group_summary,
        "consumers": entries,
        "diagnostics": diagnostics,
    }


def _audit_consumer_matrix(_owner, root: Path) -> dict[str, Any]:
    """AC-1: Item-by-item AST/file reconciliation of all 10 groups & 100% of inventory.GROUPS."""
    diagnostics: list[dict[str, _owner.Any]] = []
    entries: list[dict[str, _owner.Any]] = []
    group_names = tuple(row[0] for row in _owner.inventory.GROUPS)
    group_map: dict[str, list[dict[str, _owner.Any]]] = {g: [] for g in group_names}

    for spec in _owner.CONSUMER_REGISTRY:
        cid = spec["consumer_id"]
        group = spec["group"]
        mod_path = spec["module_path"]
        symbol = spec["symbol"]
        runtime_applicable = bool(spec.get("runtime_gate_applicable", True))
        item_diags: list[dict[str, _owner.Any]] = []
        sha = None
        public_contracts: list[str] = []
        shared_task_supported = False
        verified_pass_refs: list[str] = []
        verified_fail_refs: list[str] = []

        sha, raw = _read_consumer_matrix_source(_owner, cid, mod_path, item_diags, sha, root)

        if raw is not None:
            if mod_path.endswith(".py"):
                public_contracts, shared_task_supported = _audit_consumer_python_contract(
                    _owner, spec, cid, mod_path, symbol, item_diags, raw,
                )
            else:
                shared_task_supported = _audit_consumer_runtime_contract(
                    _owner, spec, cid, mod_path, symbol, item_diags, raw,
                )

        _audit_consumer_case_evidence(
            _owner, spec, cid, item_diags, verified_pass_refs, verified_fail_refs, root,
        )

        row = _record_consumer_matrix_case(
            _owner, diagnostics, entries, group_map, spec, cid, group, mod_path, symbol,
            runtime_applicable, item_diags, sha, public_contracts, shared_task_supported,
            verified_pass_refs, verified_fail_refs,
        )

    # Verify 100% of _b_route_inventory.GROUPS (path, symbol) pairs are covered!
    return _summarize_consumer_matrix(_owner, diagnostics, entries, group_names, group_map)
