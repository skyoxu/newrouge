"""Scope adoption origins."""

from __future__ import annotations

def _read_governed_scope_adoption_origins(_owner, ctx, root, diagnostics):
    origins_target = root / _owner.ORIGINS_PATH
    if not _owner.os.path.lexists(origins_target):
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            _owner.codec.Stage.CONTENT,
            _owner.ORIGINS_PATH,
            "task-origins.v1.json present when catalog.revision >= 2",
            "missing",
            _owner.ORIGINS_PATH,
        ))
        return ctx
    try:
        origins_raw = _owner._safe_read_bytes(root, _owner.ORIGINS_PATH, allow_logs=False)
        origins_doc = _owner.codec.strict_json_loads(origins_raw)
    except _owner.codec.CodecError as exc:
        diagnostics.append(exc.diagnostic.to_dict())
        return ctx
    except (UnicodeDecodeError, ValueError, OSError) as exc:
        diagnostics.append(_owner._diag(
            _owner._classify_read_exc(exc),
            _owner.codec.Stage.CONTENT if isinstance(exc, UnicodeDecodeError) else _owner.codec.Stage.PATH,
            _owner.ORIGINS_PATH,
            "readable task-origins.v1.json",
            str(exc)[:200],
            _owner.ORIGINS_PATH,
        ))
        return ctx
    if type(origins_doc) is not dict or type(origins_doc.get("tasks")) is not list:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.INVALID_TYPE,
            _owner.codec.Stage.CONTENT,
            _owner.ORIGINS_PATH,
            "task-origins.v1.json object with tasks list",
            type(origins_doc).__name__,
            _owner.ORIGINS_PATH,
        ))
        return ctx

    governed_ids: set[int] = set()
    for row in origins_doc["tasks"]:
        if type(row) is not dict:
            continue
        tid = row.get("task_id")
        plan_refs = row.get("plan_refs")
        if (
            type(tid) is int
            and tid > _owner.EXPECTED_EXISTING_MASTER_COUNT
            and row.get("origin") in (None, "B")
            and type(plan_refs) is list
            and any(isinstance(p, dict) and p.get("entity_id") == _owner.EXPECTED_PLAN_ID for p in plan_refs)
        ):
            governed_ids.add(tid)

    ctx["active"] = True
    ctx["governed_b_task_ids"] = sorted(governed_ids)
    return ctx
