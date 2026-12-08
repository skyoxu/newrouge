"""Claim validation."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _verify_test_evidence_ref(_owner, root: Path, test_path: str, exact_symbol: str) -> tuple[bool, str]:
    """Require an exact existing test method/function name (reject generic 'test_' prefixes)."""
    if not exact_symbol or exact_symbol in {"test", "test_"}:
        return False, f"generic test ref {exact_symbol!r} rejected; exact test method name required"
    try:
        raw = _owner._safe_read_bytes(root, test_path, allow_logs=False)
    except (OSError, ValueError) as exc:
        return False, f"unreadable test file {test_path}: {exc}"
    if test_path.endswith(".py"):
        dg = _owner.codec.raw_digest(raw)
        with _owner._ALIGN_CACHE_LOCK:
            fn_set = _owner._PY_TEST_FNS_CACHE.get(dg)
        if fn_set is None:
            try:
                text = raw.decode("utf-8-sig", errors="strict")
            except UnicodeDecodeError as exc:
                return False, f"non-utf8 test file {test_path}: {exc}"
            try:
                tree = _owner.ast.parse(text)
            except SyntaxError as exc:
                return False, f"syntax error in {test_path}: {exc}"
            fn_set = frozenset(
                node.name
                for node in _owner.ast.walk(tree)
                if isinstance(node, (_owner.ast.FunctionDef, _owner.ast.AsyncFunctionDef))
            )
            with _owner._ALIGN_CACHE_LOCK:
                if len(_owner._PY_TEST_FNS_CACHE) >= 256:
                    _owner._PY_TEST_FNS_CACHE.clear()
                _owner._PY_TEST_FNS_CACHE[dg] = fn_set
        if exact_symbol not in fn_set:
            return False, f"exact test function {exact_symbol!r} not found in {test_path}"
        return True, f"{test_path}::{exact_symbol}"
    try:
        text = raw.decode("utf-8-sig", errors="strict")
    except UnicodeDecodeError as exc:
        return False, f"non-utf8 test file {test_path}: {exc}"
    fn_pattern = _owner.re.compile(rf"\bfunction\s+{_owner.re.escape(exact_symbol)}\s*\(")
    if fn_pattern.search(text) and "assert" in text:
        return True, f"{test_path}::{exact_symbol}"
    return False, f"exact JS test function {exact_symbol!r} not found in {test_path}"


def validate_consumer_claim(_owner, claim: dict[str, Any]) -> tuple[bool, list[dict[str, Any]]]:
    """Explicitly reject summary-only, workflow.md-only, or dispatcher-only coverage claims."""
    diagnostics: list[dict[str, _owner.Any]] = []
    if not isinstance(claim, dict):
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.INVALID_TYPE,
            _owner.codec.Stage.CONTENT,
            "consumer_claim",
            "dict with itemized consumers array",
            type(claim).__name__,
            None,
        ))
        return False, diagnostics

    claim_basis = str(claim.get("claim_basis") or "").strip().lower()
    if claim_basis in {"summary_only", "workflow_md_only", "dispatcher_only", "story_text_only"}:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.SEMANTIC_ERROR,
            _owner.codec.Stage.CONTENT,
            "consumer_claim",
            "item-by-item verified consumer matrix across all 10 groups",
            claim_basis,
            None,
        ))
        return False, diagnostics

    items = claim.get("consumers")
    if not isinstance(items, list) or len(items) < len(_owner.inventory.GROUPS):
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.MISSING_REQUIRED_FIELD,
            _owner.codec.Stage.CONTENT,
            "consumer_claim",
            f"itemized consumers list covering all {len(_owner.inventory.GROUPS)} groups",
            len(items) if isinstance(items, list) else type(items).__name__,
            None,
        ))
        return False, diagnostics

    covered_groups = {
        row.get("group")
        for row in items
        if isinstance(row, dict) and row.get("status") in {"passed", "not_applicable"}
    }
    expected_groups = {g[0] for g in _owner.inventory.GROUPS}
    missing = sorted(expected_groups - covered_groups)
    if missing:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            _owner.codec.Stage.CONTENT,
            "consumer_claim",
            sorted(expected_groups),
            {"missing_groups": missing},
            None,
        ))
        return False, diagnostics

    kinds = {row.get("entrypoint_kind") for row in items if isinstance(row, dict)}
    if "direct_script" not in kinds:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            _owner.codec.Stage.CONTENT,
            "consumer_claim",
            "must include direct underlying scripts (not dispatcher-only)",
            sorted(k for k in kinds if isinstance(k, str)),
            None,
        ))
        return False, diagnostics

    return True, diagnostics
