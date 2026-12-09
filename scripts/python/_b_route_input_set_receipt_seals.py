"""Input set receipt seals."""

from __future__ import annotations

from typing import Any


def _collect_receipt_seal_sources(_owner, catalog, applicable_scope_ids):
    scope_set = set(applicable_scope_ids)
    applicable_plan_ids: set[str] = set()
    if scope_set:
        for head in catalog.get("scope_heads", []):
            if head.get("scope_id") not in scope_set:
                continue
            for pref in head.get("plan_refs", []):
                if type(pref) is dict and pref.get("entity_id"):
                    applicable_plan_ids.add(str(pref["entity_id"]))
            for bref in head.get("binding_refs", []):
                if type(bref) is dict and bref.get("entity_id"):
                    applicable_plan_ids.add(str(bref["entity_id"]))
    seen_receipts: set[tuple[str, str]] = set()
    queue: deque[tuple[str, str, str]] = _owner.deque()
    active_target_digests: dict[str, str] = {}
    for head in catalog.get("scope_heads", []):
        if scope_set and head["scope_id"] not in scope_set:
            shares_plan = any(
                type(pref) is dict and pref.get("entity_id") in applicable_plan_ids
                for pref in head.get("plan_refs", [])
            ) or any(
                type(bref) is dict and bref.get("entity_id") in applicable_plan_ids
                for bref in head.get("binding_refs", [])
            )
            if not shares_plan:
                continue
        for ref_list_key in ("plan_refs", "binding_refs"):
            for fref in head.get(ref_list_key, []):
                if type(fref) is dict and type(fref.get("path")) is str and type(fref.get("digest")) is str:
                    active_target_digests[_owner.preflight.path(fref["path"])] = fref["digest"]
        rref = head["receipt_ref"]
        rpath = _owner.preflight.path(rref["path"])
        rdigest = rref["digest"]
        rmode = rref.get("verification_mode", "raw")
        rkey = (rpath, rdigest)
        if rkey not in seen_receipts:
            seen_receipts.add(rkey)
            queue.append((rpath, rdigest, rmode))
    return seen_receipts, queue, active_target_digests


def _queue_historical_receipt_seals(_owner, observations, active_target_digests, seen_receipts, queue):
    commits_dir = observations.root / "docs/planning/b-route/commits"
    if active_target_digests and commits_dir.is_dir():
        for rcpt_file in sorted(commits_dir.glob("*.json")):
            rel_rcpt = f"docs/planning/b-route/commits/{rcpt_file.name}"
            raw_rcpt = observations.read(rel_rcpt, optional=True)
            if raw_rcpt is None:
                continue
            dg_rcpt = _owner.codec.raw_digest(raw_rcpt)
            if (rel_rcpt, dg_rcpt) in seen_receipts:
                continue
            try:
                doc_rcpt = _owner.codec.strict_json_loads(raw_rcpt)
            except _owner.codec.CodecError:
                continue
            if type(doc_rcpt) is not dict or doc_rcpt.get("schema_version") != "newrouge.b-route-commit.v1":
                continue
            matched_target = any(
                type(t) is dict
                and type(t.get("path")) is str
                and active_target_digests.get(_owner.preflight.path(t["path"])) == t.get("after_digest")
                for t in (doc_rcpt.get("targets") or [])
            )
            if matched_target:
                seen_receipts.add((rel_rcpt, dg_rcpt))
                queue.append((rel_rcpt, dg_rcpt, "raw"))


def _resolve_receipt_seal_ancestors(_owner, observations, queue, seen_receipts, sealed):
    while queue:
        rpath, expected_dg, mode = queue.popleft()
        raw = observations.read(rpath)
        receipt = _owner.codec.strict_json_loads(raw)
        actual_dg = _owner.codec.raw_digest(raw) if mode == "raw" else _owner.codec.canonical_digest(receipt)
        if actual_dg != expected_dg:
            _owner._fail(
                _owner.codec.ReasonCode.DIGEST_MISMATCH,
                stage=_owner.codec.Stage.REFERENCE,
                expected=expected_dg,
                actual=actual_dg,
                resume_ref=rpath,
            )
        if type(receipt) is not dict:
            continue
        for pin in receipt.get("authority", []):
            if type(pin) is not dict:
                continue
            after_dg = pin.get("after_digest")
            if type(after_dg) is str and _owner._DIGEST_RE.fullmatch(after_dg):
                rel = _owner.preflight.path(pin["path"])
                sealed.setdefault(rel, set()).add(after_dg)
                if rel.startswith("docs/planning/b-route/commits/") and rel.endswith(".json"):
                    ancestor_key = (rel, after_dg)
                    if ancestor_key not in seen_receipts:
                        seen_receipts.add(ancestor_key)
                        queue.append((rel, after_dg, "raw"))


def _build_receipt_seal_index(
    _owner,
    observations: preflight.Observations,
    catalog: dict[str, Any],
    applicable_scope_ids: list[str],
) -> dict[str, set[str]]:
    """Map normalized paths to receipt-sealed after_digests transitively across committed receipts."""
    sealed: dict[str, set[str]] = {}
    seen_receipts, queue, active_target_digests = _collect_receipt_seal_sources(_owner, catalog, applicable_scope_ids)
    _queue_historical_receipt_seals(_owner, observations, active_target_digests, seen_receipts, queue)
    _resolve_receipt_seal_ancestors(_owner, observations, queue, seen_receipts, sealed)
    return sealed
