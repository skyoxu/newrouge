"""Exit catalog publications."""

from __future__ import annotations

from _b_route_a_exit_gate_exit_catalog_plan_and_binding_indexes import _index_exit_catalog_bindings
from _b_route_a_exit_gate_exit_catalog_plan_and_binding_indexes import _index_exit_catalog_plans
from _b_route_a_exit_gate_exit_catalog_receipt_index import _index_exit_catalog_receipt
from pathlib import Path
from typing import Any


def _index_catalog_publications(_owner, root: Path, catalog_doc: dict[str, Any], diagnostics: list[dict[str, Any]]) -> tuple[dict[tuple[str, str], dict[str, Any]], dict[tuple[str, str], dict[str, Any]], dict[str, dict[str, Any]], list[dict[str, Any]], bool]:
    """Verify every published plan_ref, binding_ref, and receipt_ref in catalog.v1.json."""
    published_plans: dict[tuple[str, str], dict[str, _owner.Any]] = {}
    published_bindings: dict[tuple[str, str], dict[str, _owner.Any]] = {}
    receipts_by_op: dict[str, dict[str, _owner.Any]] = {}
    verified_digests: dict[str, str] = {}
    verified_docs: dict[str, dict[str, _owner.Any]] = {}
    corrupt = False

    scope_heads = catalog_doc.get("scope_heads") if isinstance(catalog_doc, dict) else None
    if not isinstance(scope_heads, list):
        return published_plans, published_bindings, receipts_by_op, [], True

    for head in scope_heads:
        if not isinstance(head, dict):
            corrupt = True
            continue
        section_continues, corrupt, receipt_op_id = _index_exit_catalog_receipt(
            _owner, receipts_by_op, verified_digests, verified_docs, corrupt, head, root, diagnostics,
        )
        if section_continues:
            continue

        corrupt = _index_exit_catalog_plans(
            _owner, published_plans, verified_digests, verified_docs, corrupt, head, receipt_op_id, root,
            diagnostics,
        )

        corrupt = _index_exit_catalog_bindings(
            _owner, published_bindings, verified_digests, verified_docs, corrupt, head, receipt_op_id,
            root, diagnostics,
        )

    digest_rows = [{"path": p, "raw_digest": dg} for p, dg in sorted(verified_digests.items())]
    return published_plans, published_bindings, receipts_by_op, digest_rows, corrupt
