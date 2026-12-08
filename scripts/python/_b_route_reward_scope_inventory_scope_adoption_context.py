"""Scope adoption context."""

from __future__ import annotations

from _b_route_reward_scope_inventory_scope_adoption_origins import _read_governed_scope_adoption_origins
from pathlib import Path
from typing import Any


def _detect_post_adoption_context(_owner, root: Path, diagnostics: list[dict[str, Any]]) -> dict[str, Any]:
    """Detect whether Story 5.2 rev-1 adoption has already advanced to governed catalog.revision >= 2."""
    ctx: dict[str, _owner.Any] = {
        "active": False,
        "catalog_revision": None,
        "historical_zero_task_receipt_verified": False,
        "governed_b_task_ids": [],
    }
    catalog_target = root / _owner.CATALOG_PATH
    if not _owner.os.path.lexists(catalog_target):
        return ctx
    try:
        catalog_raw = _owner._safe_read_bytes(root, _owner.CATALOG_PATH, allow_logs=False)
        catalog_doc = _owner.codec.strict_json_loads(catalog_raw)
    except (_owner.codec.CodecError, UnicodeDecodeError, ValueError, OSError):
        return ctx
    if type(catalog_doc) is not dict:
        return ctx
    catalog_rev = catalog_doc.get("revision")
    ctx["catalog_revision"] = catalog_rev
    if type(catalog_rev) is not int or catalog_rev < 2:
        return ctx

    receipt_target = root / _owner.ADOPTION_RECEIPT_PATH
    if not _owner.os.path.lexists(receipt_target):
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            _owner.codec.Stage.CONTENT,
            _owner.ADOPTION_RECEIPT_PATH,
            "committed Story 5.2 rev-1 zero-task adoption receipt when catalog.revision >= 2",
            "missing",
            _owner.ADOPTION_RECEIPT_PATH,
        ))
        return ctx
    try:
        receipt_raw = _owner._safe_read_bytes(root, _owner.ADOPTION_RECEIPT_PATH, allow_logs=False)
        receipt_doc = _owner.codec.strict_json_loads(receipt_raw)
    except _owner.codec.CodecError as exc:
        diagnostics.append(exc.diagnostic.to_dict())
        return ctx
    except (UnicodeDecodeError, ValueError, OSError) as exc:
        diagnostics.append(_owner._diag(
            _owner._classify_read_exc(exc),
            _owner.codec.Stage.CONTENT if isinstance(exc, UnicodeDecodeError) else _owner.codec.Stage.PATH,
            _owner.ADOPTION_RECEIPT_PATH,
            "readable rev-1 adoption receipt JSON",
            str(exc)[:200],
            _owner.ADOPTION_RECEIPT_PATH,
        ))
        return ctx
    scopes = receipt_doc.get("scopes") if type(receipt_doc) is dict else None
    receipt_ok = (
        type(receipt_doc) is dict
        and receipt_doc.get("operation_id") == _owner.EXPECTED_ADOPTION_OPERATION_ID
        and receipt_doc.get("revision") == 1
        and type(scopes) is list
        and len(scopes) > 0
        and not any(isinstance(s, str) and s.startswith("task:") for s in scopes)
    )
    if not receipt_ok:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            _owner.ADOPTION_RECEIPT_PATH,
            "rev-1 OP-reward-52-adopt-20261126 receipt with zero task:* scopes",
            {
                "operation_id": receipt_doc.get("operation_id") if type(receipt_doc) is dict else None,
                "revision": receipt_doc.get("revision") if type(receipt_doc) is dict else None,
            },
            _owner.ADOPTION_RECEIPT_PATH,
        ))
        return ctx
    ctx["historical_zero_task_receipt_verified"] = True

    return _read_governed_scope_adoption_origins(_owner, ctx, root, diagnostics)


def _is_governed_post_adoption_readiness_or_binding(_owner, root: Path, rel: str, extra_tid: int | None, governed_b_task_ids: set[int]) -> bool:
    """Return True only for bindings/readiness explicitly owned by governed post-adoption B tasks."""
    if not governed_b_task_ids:
        return False
    if _owner.re.fullmatch(rf"docs/planning/b-route/bindings/{_owner.re.escape(_owner.EXPECTED_PLAN_ID)}/[1-9][0-9]*\.json", rel):
        return True
    if extra_tid is not None and extra_tid in governed_b_task_ids:
        if _owner.re.fullmatch(r"logs/ci/chapter5/(readiness|reconciliation)/task-[1-9][0-9]*\.json", rel):
            return True
    if _owner.re.fullmatch(r"logs/ci/chapter5/(readiness|reconciliation)/latest\.json", rel) or (
        rel.startswith("logs/ci/") and "chapter5" in rel.lower() and rel.endswith(".json")
    ):
        try:
            doc = _owner.codec.strict_json_loads(_owner._safe_read_bytes(root, rel, allow_logs=True))
            if type(doc) is dict:
                raw_tid = doc.get("task_id")
                doc_tid: int | None = None
                if type(raw_tid) is int and raw_tid > 0:
                    doc_tid = raw_tid
                elif type(raw_tid) is str and raw_tid.isascii() and raw_tid.isdecimal():
                    parsed_tid = int(raw_tid)
                    if parsed_tid > 0:
                        doc_tid = parsed_tid
                if doc_tid is not None and doc_tid in governed_b_task_ids:
                    return True
        except (_owner.codec.CodecError, UnicodeDecodeError, ValueError, OSError):
            return False
    return False
