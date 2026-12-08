"""Knowledge projection local recovery inventory."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _collect_local_recovery_clears(_owner, ctx, status, store, clears, blocked):
    archived: set[str] = set()
    clears_dir = store / "clears"
    try:
        clear_paths = sorted(clears_dir.glob("epoch-*.json"))[:_owner.MAX_SCAN_FILES] if clears_dir.is_dir() else []
    except OSError:
        clear_paths = []
    for path in clear_paths:
        locator = f"{_owner.RECOVERY_DIR}/clears/{path.name}"
        try:
            raw = _owner._read_outside(path)
        except (ValueError, OSError) as exc:
            blocked(_owner.codec.ReasonCode.UNSAFE_PATH, locator, "regular readable clear audit", str(exc)[:200])
            continue
        if raw is None:
            continue
        doc = _owner._strict_parse(ctx, raw, locator)
        if doc is _owner._CORRUPT:
            status.update(status="blocked", diagnostic=ctx.issues[-1]["diagnostic"])
            clears.append({"path": path.name, "sha256": _owner._sha256(raw), "status": "corrupt"})
            continue
        if not _owner._valid_registry(doc):
            blocked(_owner.codec.ReasonCode.SCHEMA_VALIDATION_FAILED, locator, "archived recovery registry",
                    sorted(doc) if isinstance(doc, dict) else type(doc).__name__)
            clears.append({"path": path.name, "sha256": _owner._sha256(raw), "status": "invalid"})
            continue
        tids: set[str] = set()
        _owner._transaction_ids(doc, tids)
        archived |= tids
        clears.append({"path": path.name, "sha256": _owner._sha256(raw), "archived_epoch": doc.get("epoch"),
                       "archived_transactions": len(tids), "status": "intact_audit"})
    return archived


def _collect_local_recovery_jobs(_owner, ctx, status, epoch, revoked, archived):
    job_ids: list[tuple[str, str]] = []
    for name in ctx.logs.children(_owner.KNOWLEDGE_PLANNING_DIR, limit=200)[0]:
        if not name.endswith(".json"):
            continue
        rel = f"{_owner.KNOWLEDGE_PLANNING_DIR}/{name}"
        pointer = _owner._strict_parse(ctx, ctx.logs.read(rel), rel, blocking=False, status="invalid_evidence")
        job_id = _owner._id(pointer.get("job_id")) if isinstance(pointer, dict) else None
        if job_id is not None and _owner._FILTER_RE.fullmatch(job_id):
            job_ids.append((job_id, rel))
    for directory in ctx.logs.children(_owner.KNOWLEDGE_PLANNING_DIR, limit=200)[1]:
        if directory.startswith("planning-") and _owner._FILTER_RE.fullmatch(directory):
            job_ids.append((directory, f"{_owner.KNOWLEDGE_PLANNING_DIR}/{directory}/job.json"))
    seen: set[str] = set()
    for job_id, locator in job_ids:
        if job_id in seen:
            continue
        seen.add(job_id)
        job_rel = f"{_owner.KNOWLEDGE_PLANNING_DIR}/{job_id}/job.json"
        job = _owner._strict_parse(ctx, ctx.logs.read(job_rel), job_rel, blocking=False, status="invalid_evidence")
        if not isinstance(job, dict):
            continue
        job_epoch = job.get("mvg_epoch", 0) if job.get("action") == "mvg" else job.get("mvg_epoch")
        run_rel = f"{_owner.MVG_PLANNING_DIR}/{job_id}/run.json"
        run_state = _owner._strict_parse(ctx, ctx.logs.read(run_rel), run_rel, blocking=False, status="invalid_evidence")
        tids: set[str] = set()
        if isinstance(run_state, dict):
            selection = run_state.get("capability_selection")
            _owner._transaction_ids(selection.get("selected") if isinstance(selection, dict) else None, tids)
            recovery = run_state.get("recovery") if isinstance(run_state.get("recovery"), dict) else {}
            if type(recovery.get("epoch")) is int:
                job_epoch = recovery["epoch"]
        reasons = []
        if epoch is None:
            reasons.append("registry_unverifiable")
        elif job_epoch is not None and job_epoch != epoch:
            reasons.append("epoch_invalidated")
        if tids & revoked:
            reasons.append("transaction_revoked")
        if tids & archived:
            reasons.append("transaction_archived_by_clear")
        item = {"job_id": job_id, "action": job.get("action"), "job_status": job.get("status"),
                "job_epoch": job_epoch, "original_locator": locator}
        if reasons:
            entry = ctx.issue("revoked", _owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.TARGET, job_id,
                              {"epoch": epoch, "transactions": "not revoked or archived"},
                              {"epoch": job_epoch, "reasons": reasons}, locator, blocking=False,
                              subject={"kind": "local_job", "id": job_id})
            item.update(local_status="revoked", reasons=reasons, recoverable=False,
                        diagnostic=entry["diagnostic"])
        else:
            active = str(job.get("status")) in _owner.PARTIAL_JOB_STATUSES
            item.update(local_status="active" if active else "local_only", recoverable=active)
        status["jobs"].append(item)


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


def _valid_registry(_owner, doc: Any) -> bool:
    return (isinstance(doc, dict) and doc.get("schema_version") == _owner.RECOVERY_SCHEMA
            and type(doc.get("epoch")) is int and doc["epoch"] >= 0
            and isinstance(doc.get("entries"), list) and isinstance(doc.get("revoked"), list))


def _read_outside(_owner, path: Path) -> bytes | None:
    try:
        _owner.inventory.no_reparse(path)
    except ValueError:
        raise
    if not path.is_file():
        return None
    return path.read_bytes()


def _local_recovery(_owner, ctx: _Context) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    status: dict[str, Any] = {"current_epoch": None, "revoked_transactions": 0, "active_entries": 0,
                              "jobs": [], "status": "valid"}
    clears: list[dict[str, Any]] = []
    try:
        from _mvg_capability_recovery import store_root
        store = store_root(ctx.root)
    except (ValueError, OSError, ImportError) as exc:  # pragma: no cover - defensive dependency boundary
        entry = ctx.issue("blocked", _owner.codec.ReasonCode.DEPENDENCY_UNAVAILABLE, _owner.codec.Stage.TARGET,
                          "mvg-recovery-registry", "readable local recovery store", str(exc)[:200],
                          _owner.RECOVERY_DIR + "/registry.json")
        status.update(status="blocked", diagnostic=entry["diagnostic"])
        return status, clears
    registry_locator = _owner.RECOVERY_DIR + "/registry.json"

    def blocked(code: codec.ReasonCode, locator: str, expected: Any, actual: Any) -> dict[str, Any]:
        entry = ctx.issue("blocked", code, _owner.codec.Stage.SCHEMA, locator, expected, actual, locator)
        status.update(status="blocked", diagnostic=entry["diagnostic"])
        return entry

    value: dict[str, Any] = {"schema_version": _owner.RECOVERY_SCHEMA, "epoch": 0, "entries": [], "revoked": []}
    try:
        raw = _owner._read_outside(store / "registry.json")
    except (ValueError, OSError) as exc:
        blocked(_owner.codec.ReasonCode.UNSAFE_PATH, registry_locator, "regular readable registry.json", str(exc)[:200])
        raw = None
    if raw is not None:
        doc = _owner._strict_parse(ctx, raw, registry_locator)
        if doc is _owner._CORRUPT:
            status.update(status="blocked", diagnostic=ctx.issues[-1]["diagnostic"])
        elif not _owner._valid_registry(doc):
            blocked(_owner.codec.ReasonCode.SCHEMA_VALIDATION_FAILED, registry_locator,
                    {"schema_version": _owner.RECOVERY_SCHEMA, "epoch": "int>=0", "entries": "list", "revoked": "list"},
                    sorted(doc) if isinstance(doc, dict) else type(doc).__name__)
        else:
            value = doc
    epoch = value["epoch"] if status["status"] == "valid" else None
    revoked = {str(item) for item in value.get("revoked", []) if type(item) is str}
    entry_tids: set[str] = set()
    _owner._transaction_ids(value.get("entries"), entry_tids)
    archived = _collect_local_recovery_clears(_owner, ctx, status, store, clears, blocked)
    status.update(current_epoch=epoch, revoked_transactions=len(revoked), archived_transactions=len(archived),
                  active_entries=len(_owner._as_list(value.get("entries"))),
                  revoked_active_entries=sorted(entry_tids & revoked)[:50])
    if entry_tids & revoked:
        ctx.issue("revoked", _owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.TARGET, "mvg-recovery-registry",
                  "no completed entry for a revoked transaction", sorted(entry_tids & revoked)[:20],
                  registry_locator, blocking=False, subject={"kind": "local_registry", "id": "registry"})

    _collect_local_recovery_jobs(_owner, ctx, status, epoch, revoked, archived)
    return status, clears
