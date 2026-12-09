"""Knowledge projection catalog scope chain."""

from __future__ import annotations

from typing import Any


def _read_published_scope_heads(_owner, ctx, heads, scope_filter, chain):
    for index, head in enumerate(heads):
        pointer = f"/scope_heads/{index}"
        if not isinstance(head, dict) or _owner._id(head.get("scope_id")) is None:
            ctx.issue("blocked", _owner.codec.ReasonCode.INVALID_TYPE, _owner.codec.Stage.SCHEMA, _owner.CATALOG_PATH,
                      "scope head object with scope_id", type(head).__name__, _owner.CATALOG_PATH + "#" + pointer)
            chain["status"] = "blocked"
            continue
        scope_id = _owner._id(head.get("scope_id"))
        chain["all_scope_ids"].append(scope_id)
        if scope_filter is not None and scope_id != scope_filter:
            continue
        scope = {"scope_id": scope_id, "status": "valid", "plans": [], "bindings": [], "receipt": None,
                 "plan_ids": []}
        receipt = None
        scope_receipts: list[dict[str, Any]] = []
        pred_blocked = False
        if head.get("receipt_ref") is not None:
            receipt = _owner._resolve_ref(ctx, head.get("receipt_ref"), "commit", _owner.CATALOG_PATH, pointer + "/receipt_ref")
            receipt_ref = head.get("receipt_ref")
            scope["receipt"] = receipt_ref.get("path") if isinstance(receipt_ref, dict) else None
            if receipt is None:
                scope["status"] = "blocked"
            else:
                scope_receipts, pred_blocked = _owner._walk_predecessor_receipts(ctx, scope["receipt"], receipt)
                if pred_blocked:
                    scope["status"] = "blocked"
        else:
            scope["status"] = "blocked"
            ctx.issue("blocked", _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING, _owner.codec.Stage.REFERENCE, scope_id,
                      "committed receipt_ref for scope head", None, _owner.CATALOG_PATH + "#" + pointer)
        for list_name in ("plan_refs", "binding_refs"):
            if not isinstance(head.get(list_name, []), list):
                scope["status"] = "blocked"
                ctx.issue("blocked", _owner.codec.ReasonCode.INVALID_TYPE, _owner.codec.Stage.SCHEMA, scope_id,
                          f"{list_name} list", type(head.get(list_name)).__name__,
                          _owner.CATALOG_PATH + f"#{pointer}/{list_name}")
        for p_index, ref in enumerate(_owner._as_list(head.get("plan_refs"))):
            plan = _owner._resolve_ref(ctx, ref, "plan", _owner.CATALOG_PATH, f"{pointer}/plan_refs/{p_index}")
            path = ref.get("path") if isinstance(ref, dict) else None
            scope["plans"].append(path)
            if plan is None:
                scope["status"] = "blocked"
                continue
            scope["plan_ids"].append(_owner._id(plan.get("plan_id")))
            existing_plan = chain["plans"].get(path)
            merged_receipts = list(scope_receipts)
            if isinstance(existing_plan, dict):
                for r_item in existing_plan.get("receipts") or []:
                    if r_item not in merged_receipts:
                        merged_receipts.append(r_item)
            chain["plans"][path] = {"plan": plan, "scope_id": scope_id, "path": path,
                                    "scope_blocked": receipt is None or pred_blocked,
                                    "receipt": receipt, "receipts": merged_receipts}
        for b_index, ref in enumerate(_owner._as_list(head.get("binding_refs"))):
            binding = _owner._resolve_ref(ctx, ref, "binding", _owner.CATALOG_PATH, f"{pointer}/binding_refs/{b_index}")
            path = ref.get("path") if isinstance(ref, dict) else None
            scope["bindings"].append(path)
            if binding is None:
                scope["status"] = "blocked"
                continue
            plan_ref = binding.get("plan_ref")
            if plan_ref is not None and _owner._resolve_ref(ctx, plan_ref, "plan", path, "/plan_ref") is None:
                scope["status"] = "blocked"
            existing_bind = chain["bindings"].get(path)
            merged_b_receipts = list(scope_receipts)
            if isinstance(existing_bind, dict):
                for r_item in existing_bind.get("receipts") or []:
                    if r_item not in merged_b_receipts:
                        merged_b_receipts.append(r_item)
            chain["bindings"][path] = {"binding": binding, "scope_id": scope_id, "path": path,
                                       "receipt": receipt, "receipts": merged_b_receipts}
        chain["scopes"].append(scope)


def _load_catalog_chain(_owner, ctx: _Context, scope_filter: str | None) -> dict[str, Any]:
    chain: dict[str, Any] = {"present": False, "status": "absent", "scopes": [], "policy": None,
                             "policy_valid": False, "origins": None, "plans": {}, "bindings": {},
                             "task_index": [], "all_scope_ids": []}
    raw = ctx.reader.read(_owner.CATALOG_PATH)
    if raw is None:
        return chain
    chain["present"] = True

    def block() -> dict[str, Any]:
        chain["status"] = "blocked"
        return chain

    catalog = _owner._strict_parse(ctx, raw, _owner.CATALOG_PATH)
    if catalog is _owner._CORRUPT:
        return block()
    if not isinstance(catalog, dict) or catalog.get("schema_version") != _owner.RECORD_SCHEMAS["catalog"]:
        ctx.issue("blocked", _owner.codec.ReasonCode.UNKNOWN_SCHEMA, _owner.codec.Stage.SCHEMA, _owner.CATALOG_PATH,
                  _owner.RECORD_SCHEMAS["catalog"],
                  catalog.get("schema_version") if isinstance(catalog, dict) else type(catalog).__name__,
                  _owner.CATALOG_PATH)
        return block()
    heads = catalog.get("scope_heads")
    if not isinstance(heads, list):
        ctx.issue("blocked", _owner.codec.ReasonCode.INVALID_TYPE, _owner.codec.Stage.SCHEMA, _owner.CATALOG_PATH,
                  "scope_heads list", type(heads).__name__, _owner.CATALOG_PATH + "#/scope_heads")
        return block()
    valid_catalog = _owner._validate_record(ctx, raw, _owner.CATALOG_PATH, _owner._id(catalog.get("catalog_id")))
    ctx.records[_owner.CATALOG_PATH] = {"path": _owner.CATALOG_PATH, "kind": "catalog",
                                 "status": "valid" if valid_catalog else "blocked",
                                 "digest": _owner._sha256(raw), "schema_validated": valid_catalog,
                                 "entity_id": _owner._id(catalog.get("catalog_id")), "revision": catalog.get("revision"),
                                 "referenced_by": None}
    if not valid_catalog:
        return block()
    chain["status"] = "valid"
    chain["revision"] = catalog.get("revision")
    chain["task_index"] = [row for row in _owner._as_list(catalog.get("task_index")) if isinstance(row, dict)]
    if catalog.get("policy_ref") is not None:
        chain["policy"] = _owner._resolve_ref(ctx, catalog.get("policy_ref"), "policy", _owner.CATALOG_PATH, "/policy_ref")
        chain["policy_valid"] = chain["policy"] is not None
        if chain["policy"] is None:
            chain["status"] = "blocked"
    if catalog.get("origins_ref") is not None:
        chain["origins"] = _owner._resolve_ref(ctx, catalog.get("origins_ref"), "origins", _owner.CATALOG_PATH, "/origins_ref")
        if chain["origins"] is None:
            chain["status"] = "blocked"
    _read_published_scope_heads(_owner, ctx, heads, scope_filter, chain)
    if scope_filter is not None and not chain["scopes"]:
        chain["scope_found"] = False
    if any(scope["status"] == "blocked" for scope in chain["scopes"]):
        chain["status"] = "blocked"
    return chain
