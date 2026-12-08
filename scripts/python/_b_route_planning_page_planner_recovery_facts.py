"""Planning page planner recovery facts."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _registry(_owner, root: Path) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    try:
        from _mvg_capability_recovery import registry
        return registry(root), None
    except (ValueError, OSError, ImportError) as exc:
        return None, _owner._diag(_owner.codec.ReasonCode.SCHEMA_VALIDATION_FAILED, _owner.codec.Stage.SCHEMA, "mvg-recovery-registry",
                           "valid local recovery registry", str(exc)[:200], "logs/ci/mvg-recovery/registry.json")


def _transaction_ids(_owner, value: Any, sink: set[str]) -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            if key == "transaction_id" and type(child) is str and child:
                sink.add(child)
            else:
                _owner._transaction_ids(child, sink)
    elif isinstance(value, list):
        for child in value:
            _owner._transaction_ids(child, sink)


def _archived_clear_transactions(_owner, root: Path) -> set[str]:
    archived: set[str] = set()
    try:
        from _mvg_capability_recovery import store_root
        store = store_root(root)
    except (ValueError, OSError, ImportError):
        return archived
    clears_dir = store / "clears"
    try:
        _owner.inventory.no_reparse(clears_dir)
        if not clears_dir.is_dir():
            return archived
        paths = sorted(clears_dir.glob("epoch-*.json"))[:_owner.MAX_RUN_DIRS]
    except (OSError, ValueError):
        return archived
    for path in paths:
        try:
            _owner.inventory.no_reparse(path)
            if not path.is_file():
                continue
            doc = _owner.codec.strict_json_loads(path.read_bytes())
        except (OSError, ValueError, _owner.codec.CodecError):
            continue
        if isinstance(doc, dict):
            _owner._transaction_ids(doc, archived)
            for item in doc.get("revoked", []) if isinstance(doc.get("revoked"), list) else []:
                if type(item) is str and item:
                    archived.add(item)
    return archived


def _load_reopen_markers(_owner, root: Path, proj: dict[str, Any] | None) -> dict[str, Any]:
    if proj is not None and isinstance(proj.get("chapter6_reopen"), dict):
        return proj["chapter6_reopen"]
    result: dict[str, Any] = {"tasks": {}, "plans": {}, "scopes": {}, "global": [], "damaged": []}
    files, dirs = _owner._children(root, _owner.REOPEN_ROOT, limit=_owner.MAX_RUN_DIRS)
    rels = [f"{_owner.REOPEN_ROOT}/{name}" for name in files if name.endswith(".json")]
    for sub in dirs:
        sub_files, _ = _owner._children(root, f"{_owner.REOPEN_ROOT}/{sub}", limit=_owner.MAX_ATTEMPTS)
        rels.extend(f"{_owner.REOPEN_ROOT}/{sub}/{name}" for name in sub_files if name.endswith(".json"))
    for rel in sorted(set(rels))[:_owner.MAX_REPORTS]:
        doc, problem = _owner._read_json(root, rel)
        if problem is not None or not isinstance(doc, dict):
            diag = problem or _owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.DECODE, rel,
                                    "valid reopen/revocation record JSON object", type(doc).__name__, rel)
            result["damaged"].append({"path": rel, "diagnostic": diag})
            continue
        state = str(doc.get("status") or "").strip().lower()
        revoking = (doc.get("revoked") is True or doc.get("reopened") is True or doc.get("superseded") is True
                    or doc.get("epoch_revoked") is True
                    or state in {"revoked", "reopened", "invalidated", "active"})
        if not revoking:
            continue
        tasks: set[str] = set()
        plans: set[str] = set()
        scopes: set[str] = set()
        for plural, sink in (("task_ids", tasks), ("plan_ids", plans), ("scope_ids", scopes)):
            if isinstance(doc.get(plural), list):
                for item in doc[plural]:
                    if type(item) is str and item.strip():
                        sink.add(item.strip())
                    elif type(item) is int and item > 0:
                        sink.add(str(item))
        for singular, sink in (("task_id", tasks), ("plan_id", plans), ("scope_id", scopes)):
            val = doc.get(singular)
            if type(val) is str and val.strip():
                sink.add(val.strip())
            elif type(val) is int and val > 0:
                sink.add(str(val))
        code = _owner.codec.ReasonCode.INPUT_STALE if doc.get("epoch_revoked") is True else _owner.codec.ReasonCode.CONFLICT
        resume_ref = doc.get("resume_ref") if type(doc.get("resume_ref")) is str and doc.get("resume_ref").strip() else rel
        marker = {"path": rel, "status": state or "revoked", "resume_ref": resume_ref,
                  "reason_code": code.value, "epoch": doc.get("epoch")}
        if doc.get("global") is True or not (tasks or plans or scopes):
            result["global"].append(marker)
        for key, ids in (("tasks", tasks), ("plans", plans), ("scopes", scopes)):
            for ident in ids:
                result[key].setdefault(ident, []).append(marker)
    return result


def _run_reopen_transactions(_owner, root: Path, family: str, run_id: str, state: dict[str, Any]) -> list[str]:
    found: list[str] = []
    raw = state.get("reopen_transactions")
    if isinstance(raw, list) and raw:
        found.extend(str(item) for item in raw[:20])
    elif isinstance(raw, dict) and raw:
        found.extend(str(key) for key in list(raw)[:20])
    reopen_file_rel = f"logs/ci/{family}/{run_id}/reopen-transactions.json"
    doc, _ = _owner._read_json(root, reopen_file_rel)
    if isinstance(doc, list) and doc:
        found.append(reopen_file_rel)
    elif isinstance(doc, dict) and doc:
        found.append(reopen_file_rel)
    reopen_dir_rel = f"logs/ci/{family}/{run_id}/reopen-transactions"
    rfiles, _rdirs = _owner._children(root, reopen_dir_rel, limit=20)
    for name in rfiles:
        if name.endswith(".json"):
            found.append(f"{reopen_dir_rel}/{name}")
    return found
