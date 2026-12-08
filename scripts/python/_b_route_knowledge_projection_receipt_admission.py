"""Knowledge projection receipt admission."""

from __future__ import annotations

from typing import Any


def verify_receipt_seal(_owner, receipt: Any) -> bool:
    """Story 4.3/4.4 coverage-receipt.json canonical receipt_id seal."""
    try:
        from _b_route_evidence_reuse import verify_receipt_seal as verify
    except Exception:  # pragma: no cover - fall back to the identical canonical seal
        if not isinstance(receipt, dict) or receipt.get("schema_version") != _owner.RECEIPT_SCHEMA:
            return False
        expected = receipt.get("receipt_id")
        body = {k: v for k, v in receipt.items() if k not in {"receipt_id", "generated_at", "finished_at"}}
        return isinstance(expected, str) and bool(expected) and _owner.codec.canonical_digest(body) == expected
    return bool(verify(receipt))


def _receipt_levels(_owner, receipt: Any) -> list[str]:
    levels: set[str] = set()
    if isinstance(receipt, dict):
        tiers = receipt.get("evidence_tiers")
        if isinstance(tiers, dict):
            for name, bucket in tiers.items():
                if isinstance(bucket, dict) and type(bucket.get("passed")) is int and bucket["passed"] > 0:
                    levels.add(_owner.normalize_evidence_level(name))
        for item in _owner._as_list(receipt.get("executed_tests")):
            if isinstance(item, dict) and item.get("status") == "passed":
                levels.add(_owner.normalize_evidence_level(item.get("evidence_level")))
        for name in _owner._as_list(receipt.get("evidence_levels")):
            levels.add(_owner.normalize_evidence_level(name))
    levels.discard("unverified")
    return sorted(levels, key=_owner.EVIDENCE_LEVELS.index)


def _receipt_scope_kind(_owner, receipt: dict[str, Any]) -> str:
    verified = str(receipt.get("verified_scope") or "").strip().lower()
    strategy = str(receipt.get("execution_strategy_used") or receipt.get("execution_strategy") or "").strip().lower()
    if verified in _owner.CUMULATIVE_SCOPES:
        return "cumulative" if not _owner._as_list(receipt.get("not_run")) else "scoped"
    if verified in _owner.SCOPED_SCOPES or strategy in _owner.SCOPED_SCOPES or _owner._as_list(receipt.get("not_run")):
        return "scoped"
    if strategy in _owner.CUMULATIVE_SCOPES:
        return "cumulative"
    return "scoped"


def _load_receipt(_owner, ctx: _Context, rel: str) -> tuple[str, Any, bytes | None]:
    """Return (state, receipt, raw) where state is absent|valid|invalid; invalid emits a diagnostic."""
    raw = ctx.logs.read(rel)
    if raw is None:
        return "absent", None, None
    receipt = _owner._strict_parse(ctx, raw, rel, blocking=False, status="invalid_evidence",
                            subject={"kind": "runtime_receipt", "id": rel})
    if receipt is _owner._CORRUPT:
        return "invalid", None, raw
    if not isinstance(receipt, dict) or receipt.get("schema_version") != _owner.RECEIPT_SCHEMA:
        ctx.issue("invalid_evidence", _owner.codec.ReasonCode.UNKNOWN_SCHEMA, _owner.codec.Stage.SCHEMA, rel, _owner.RECEIPT_SCHEMA,
                  receipt.get("schema_version") if isinstance(receipt, dict) else type(receipt).__name__, rel,
                  blocking=False, subject={"kind": "runtime_receipt", "id": rel})
        return "invalid", None, raw
    if not _owner.verify_receipt_seal(receipt):
        ctx.issue("invalid_evidence", _owner.codec.ReasonCode.DIGEST_MISMATCH, _owner.codec.Stage.CONTENT, rel,
                  "sealed coverage-receipt.json receipt_id", receipt.get("receipt_id"), rel,
                  blocking=False, subject={"kind": "runtime_receipt", "id": rel})
        return "invalid", None, raw
    return "valid", receipt, raw
