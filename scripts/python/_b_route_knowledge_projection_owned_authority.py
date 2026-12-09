"""Knowledge projection owned authority."""

from __future__ import annotations

from typing import Any


def _owned_files(_owner, value: Any) -> list[dict[str, Any]]:
    files = []
    if isinstance(value, dict):
        for item in _owner._as_list(value.get("files")):
            if isinstance(item, dict) and type(item.get("path")) is str:
                files.append(item)
    return files


def _walk_predecessor_receipts(_owner, ctx: _Context, root_path: str | None, root_receipt: Any) -> tuple[list[dict[str, Any]], bool]:
    """Walk predecessor docs/planning/b-route/commits/*.json entries sealed in receipt.authority."""
    if not isinstance(root_receipt, dict) or type(root_path) is not str:
        return [], False
    receipts: list[dict[str, Any]] = [root_receipt]
    queue: list[tuple[str, dict[str, Any]]] = [(root_path, root_receipt)]
    visited: set[str] = {root_path}
    blocked = False
    commits_prefix = _owner.B_ROUTE_BASE + "commits/"
    while queue and len(visited) < 256:
        cur_path, cur_receipt = queue.pop(0)
        for pin in _owner._as_list(cur_receipt.get("authority")):
            if not isinstance(pin, dict):
                continue
            p_rel = _owner._clean_rel(pin.get("path"))
            p_dg = pin.get("after_digest")
            if (
                type(p_rel) is not str
                or not p_rel.startswith(commits_prefix)
                or not p_rel.endswith(".json")
                or type(p_dg) is not str
            ):
                continue
            if p_rel in visited:
                continue
            visited.add(p_rel)
            pred_ref = {
                "path": p_rel,
                "digest": p_dg,
                "schema_version": _owner.RECORD_SCHEMAS["commit"],
                "verification_mode": "raw",
            }
            pred_doc = _owner._resolve_ref(ctx, pred_ref, "commit", cur_path, "/authority")
            if pred_doc is None:
                blocked = True
                continue
            receipts.append(pred_doc)
            queue.append((p_rel, pred_doc))
    return receipts, blocked


def _sealed_log_digests(_owner, ctx: _Context, target_path: str, receipts: Any) -> frozenset[tuple[str, str]]:
    """Return (logs/... path, after_digest) pairs sealed by intact committed head or predecessor receipts."""
    rec_meta = ctx.records.get(target_path)
    target_rel = _owner._clean_rel(target_path)
    if not isinstance(rec_meta, dict) or rec_meta.get("status") != "valid" or target_rel is None:
        return frozenset()
    target_digest = rec_meta.get("digest")
    receipt_list = receipts if isinstance(receipts, list) else ([receipts] if isinstance(receipts, dict) else [])
    sealed: set[tuple[str, str]] = set()
    for receipt in receipt_list:
        if not isinstance(receipt, dict) or receipt.get("schema_version") != _owner.RECORD_SCHEMAS["commit"]:
            continue
        in_targets = any(
            isinstance(t, dict)
            and _owner._clean_rel(t.get("path")) == target_rel
            and t.get("verification_mode") == "immutable_bytes"
            and t.get("after_digest") == target_digest
            for t in _owner._as_list(receipt.get("targets"))
        )
        in_authority = any(
            isinstance(pin, dict)
            and _owner._clean_rel(pin.get("path")) == target_rel
            and pin.get("after_digest") == target_digest
            for pin in _owner._as_list(receipt.get("authority"))
        )
        if not (in_targets or in_authority):
            continue
        for pin in _owner._as_list(receipt.get("authority")):
            if not isinstance(pin, dict):
                continue
            p_rel = _owner._clean_rel(pin.get("path"))
            p_dg = pin.get("after_digest")
            if type(p_rel) is str and p_rel.startswith("logs/") and type(p_dg) is str:
                sealed.add((p_rel, p_dg))
    return frozenset(sealed)


def _check_freshness(
    _owner, ctx: _Context, owned: list[Any], entity: str, locator: str, subject: dict[str, Any],
    *, sealed_logs: frozenset[tuple[str, str]],
) -> bool:
    fresh = True
    for ref in owned:
        for item in _owner._owned_files(ref):
            expected = item.get("raw_digest") or item.get("sha256") or item.get("digest")
            raw = ctx.read_any(item["path"])
            actual = _owner._sha256(raw) if raw is not None else None
            if raw is None and type(expected) is str and sealed_logs:
                clean_p = _owner._clean_rel(item["path"])
                if clean_p is not None and clean_p.startswith("logs/") and (clean_p, expected) in sealed_logs:
                    continue
            if expected and actual != expected:
                fresh = False
                ctx.issue("stale", _owner.codec.ReasonCode.INPUT_STALE, _owner.codec.Stage.TARGET, entity,
                          {"path": item["path"], "digest": expected},
                          {"path": item["path"], "digest": actual}, locator,
                          blocking=False, subject=subject)
    return fresh
