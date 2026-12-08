"""Task resolver pending admission."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _pending_operation_visible_in_active_read(
    _owner, graph, active_read_op, op_id, op, intent, has_pending_marker, pending_path,
    has_pub_sync_pending, pub_sync_raw,
):
    if active_read_op is not None and op_id == active_read_op:
        if intent is None:
            pending_allowed = False
            if not has_pending_marker:
                pending_allowed = True
            else:
                pending_raw = graph["local_bytes"].get(pending_path)
                pending_doc = _owner.codec.strict_json_loads(pending_raw)
                if type(pending_doc) is dict and pending_doc.get("operation_id") == op_id:
                    pending_allowed = True
            if pending_allowed:
                if not has_pub_sync_pending and pub_sync_raw is None:
                    return True
                if op.get("schema_version") in (_owner.journal.CHAPTER4_BINDING_SCHEMA, _owner.journal.STAGE5_OBLIGATIONS_SCHEMA) and pub_sync_raw is not None:
                    pub_doc = _owner.codec.strict_json_loads(pub_sync_raw)
                    if type(pub_doc) is dict and pub_doc.get("phase") == "applied":
                        return True
    return False


def _require_no_unpublished_public_sync(
    _owner, op, op_id, has_pub_sync_pending, pub_sync_raw, pub_sync_journal_path,
    pub_sync_pending_path, blocking_ops, pending_summary,
):
    if has_pub_sync_pending or pub_sync_raw is not None:
        pub_phase = None
        if pub_sync_raw is not None:
            pub_doc = _owner.codec.strict_json_loads(pub_sync_raw)
            if type(pub_doc) is not dict:
                _owner._fail(
                    _owner.codec.ReasonCode.INVALID_TYPE,
                    stage=_owner.codec.Stage.BUNDLE,
                    entity_id=op_id,
                    expected="JSON object in public-sync-journal.json",
                    actual=type(pub_doc).__name__,
                    resume_ref=pub_sync_journal_path,
                )
            pub_phase = pub_doc.get("phase")
        code = _owner.codec.ReasonCode.PENDING if has_pub_sync_pending else _owner.codec.ReasonCode.UNPUBLISHED
        resume = pub_sync_journal_path if pub_sync_raw is not None else pub_sync_pending_path
        blocking_ops.append(
            {
                "operation_id": op_id,
                "state": op["state"],
                "phase": pub_phase,
                "has_public_sync_journal": pub_sync_raw is not None,
                "has_public_sync_pending": has_pub_sync_pending,
                "resume_ref": resume,
            }
        )
        pending_summary["blocking_operations"] = list(blocking_ops)
        _owner._fail(
            code,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=op_id,
            expected="no active public-sync-journal.json or public-sync.pending.json operation",
            actual={
                "operation_id": op_id,
                "phase": pub_phase,
                "has_public_sync_journal": pub_sync_raw is not None,
                "has_public_sync_pending": has_pub_sync_pending,
            },
            resume_ref=resume,
        )


def _require_no_unpublished_commit(
    _owner, op, op_id, intent, has_pending_marker, intent_path, pending_path, pending_summary,
    blocking_ops,
):
    if intent is not None or has_pending_marker:
        phase = intent["phase"] if type(intent) is dict else None
        code = _owner.codec.ReasonCode.PENDING if has_pending_marker else _owner.codec.ReasonCode.UNPUBLISHED
        resume = intent_path if intent is not None else pending_path
        blocking_ops.append(
            {
                "operation_id": op_id,
                "state": op["state"],
                "phase": phase,
                "has_commit_intent": intent is not None,
                "has_pending_marker": has_pending_marker,
                "resume_ref": resume,
            }
        )
        pending_summary["blocking_operations"] = list(blocking_ops)
        _owner._fail(
            code,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=op_id,
            expected="no active in-flight commit.json or commit.pending.json operation",
            actual={
                "operation_id": op_id,
                "phase": phase,
                "has_commit_intent": intent is not None,
                "has_pending_marker": has_pending_marker,
            },
            resume_ref=resume,
        )


def _check_unapplied_operation_scopes(_owner, op, op_id, task_id, unapplied_ops):
    if op.get("state") not in ("prepared", "reserved"):
        _owner._fail(
            _owner.codec.ReasonCode.IDENTITY_UNPROVABLE,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=op_id,
            expected="known unapplied operation state (prepared|reserved)",
            actual=op.get("state"),
            resume_ref=_owner.journal._operation_ref(op_id),
        )
    frozen = op.get("frozen")
    if type(frozen) is not dict or type(frozen.get("scope_ids")) is not list or not frozen["scope_ids"]:
        _owner._fail(
            _owner.codec.ReasonCode.PENDING,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=op_id,
            expected="complete frozen scope_ids for unapplied operation",
            actual="unknown scope",
            resume_ref=_owner.journal._operation_ref(op_id),
        )
    raw_scopes = _owner.op_scope._scopes(frozen["scope_ids"])
    business_scopes = {s for s in raw_scopes if s.startswith(_owner.BUSINESS_SCOPE_PREFIXES)}
    named_scopes = {
        s for s in raw_scopes if not s.startswith("file:") and not s.startswith(_owner.BUSINESS_SCOPE_PREFIXES)
    }
    if not business_scopes:
        _owner._fail(
            _owner.codec.ReasonCode.PENDING,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=op_id,
            expected="known business scopes (task/plan/flow/requirement/command/state)",
            actual={"operation_id": op_id, "scope_ids": list(raw_scopes)},
            resume_ref=_owner.journal._operation_ref(op_id),
        )
    if f"task:{task_id}" in business_scopes:
        _owner._fail(
            _owner.codec.ReasonCode.PENDING,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=op_id,
            expected="nonoverlapping unapplied operation for queried Task",
            actual={"operation_id": op_id, "overlap": [f"task:{task_id}"]},
            resume_ref=_owner.journal._operation_ref(op_id),
        )
    unapplied_ops.append((op, business_scopes, named_scopes))


def _snapshot_legacy_journal_tree(
    _owner, root: Path, observations: preflight.Observations | None,
) -> tuple[dict[str, list[str]], dict[str, bool]]:
    """Snapshot ONLY top-level entries and apply-journal presence under legacy planning dirs."""
    top_entries: dict[str, list[str]] = {}
    journal_presence: dict[str, bool] = {}
    for legacy_dir in ("logs/ci/capability-planning", "logs/ci/mvg-planning"):
        try:
            cand = _owner.inventory.safe_input(root, legacy_dir, allow_logs=True)
        except (ValueError, OSError):
            _owner._fail(
                _owner.codec.ReasonCode.UNSAFE_PATH,
                stage=_owner.codec.Stage.PATH,
                expected=f"safe contained legacy directory {legacy_dir}",
                actual=legacy_dir,
                resume_ref=legacy_dir,
            )
        if not cand.exists():
            top_entries[legacy_dir] = []
            continue
        try:
            _owner.inventory.no_reparse(cand)
        except (ValueError, OSError):
            _owner._fail(
                _owner.codec.ReasonCode.UNSAFE_PATH,
                stage=_owner.codec.Stage.PATH,
                expected=f"non-reparse directory {legacy_dir}",
                actual=legacy_dir,
                resume_ref=legacy_dir,
            )
        if not cand.is_dir():
            _owner._fail(
                _owner.codec.ReasonCode.INVALID_TYPE,
                stage=_owner.codec.Stage.PATH,
                expected=f"directory at {legacy_dir}",
                actual="non-directory",
                resume_ref=legacy_dir,
            )
        names = sorted(p.name for p in cand.iterdir())
        top_entries[legacy_dir] = names
        for name in names:
            child = cand / name
            try:
                _owner.inventory.no_reparse(child)
            except (ValueError, OSError):
                _owner._fail(
                    _owner.codec.ReasonCode.UNSAFE_PATH,
                    stage=_owner.codec.Stage.PATH,
                    expected=f"non-reparse entry under {legacy_dir}",
                    actual=f"{legacy_dir}/{name}",
                    resume_ref=f"{legacy_dir}/{name}",
                )
            if child.is_dir():
                j_rel = f"{legacy_dir}/{name}/apply-journal.json"
                j_exists = (child / "apply-journal.json").exists()
                journal_presence[j_rel] = j_exists
                if observations is not None:
                    j_raw = observations.read(j_rel, optional=True)
                    if j_raw is not None:
                        observations.read(f"{legacy_dir}/{name}/run.json", optional=True)
                        observations.read(f"{legacy_dir}/{name}/apply-summary.json", optional=True)
            elif observations is not None:
                observations.read(f"{legacy_dir}/{name}", optional=True)
    return top_entries, journal_presence


def _inspect_pending(
    _owner, root: Path, observations: preflight.Observations, task_id: int, *,
    pending_summary: dict[str, Any], graph_bytes_holder: dict[str, Any],
) -> tuple[dict[str, Any], list[tuple[dict[str, Any], set[str], set[str]]]]:
    """Read-only zero-write pending inspection across legacy and B-route operations."""
    # 1. Legacy pending marker and unfinished legacy apply journals (no scope_id).
    observations.read(_owner.CAP_PENDING, optional=True)
    legacy_top, legacy_journals = _owner._snapshot_legacy_journal_tree(root, observations)
    graph_bytes_holder["legacy_top"] = legacy_top
    graph_bytes_holder["legacy_journals"] = legacy_journals
    _owner.op_scope._legacy_pending(root, None)
    pending_summary["legacy_pending_clear"] = True

    # 2. B-route operation store (pure read-only; returns empty if logs/ absent).
    observations.scan(_owner.OP_STORE)
    graph = _owner.journal.operation_state_graph(root)
    for rel, raw_bytes in graph["local_bytes"].items():
        observations.read(rel, optional=raw_bytes is None)
    graph_bytes_holder["bytes"] = dict(graph["local_bytes"])

    blocking_ops: list[dict[str, Any]] = []
    unapplied_ops: list[tuple[dict[str, Any], set[str], set[str]]] = []

    active_read_op = _owner.commit._READ_OPERATION_ID.get()
    for op in graph["operations"]:
        op_id = op["operation_id"]
        if op_id in graph["terminals"] or op_id in graph["resolved_by"]:
            continue
        intent = graph["intents"].get(op_id)
        intent_path, pending_path = _owner.commit._paths(op_id)
        has_pending_marker = graph["local_bytes"].get(pending_path) is not None
        op_dir = _owner.journal._operation_ref(op_id).rsplit("/", 1)[0]
        pub_sync_journal_path = op_dir + "/public-sync-journal.json"
        pub_sync_pending_path = op_dir + "/public-sync.pending.json"
        pub_sync_raw = graph["local_bytes"].get(pub_sync_journal_path)
        has_pub_sync_pending = graph["local_bytes"].get(pub_sync_pending_path) is not None
        if _pending_operation_visible_in_active_read(_owner,
            graph, active_read_op, op_id, op, intent, has_pending_marker, pending_path,
            has_pub_sync_pending, pub_sync_raw,
        ):
            continue
        _require_no_unpublished_public_sync(_owner,
            op, op_id, has_pub_sync_pending, pub_sync_raw, pub_sync_journal_path, pub_sync_pending_path,
            blocking_ops, pending_summary,
        )
        _require_no_unpublished_commit(_owner,
            op, op_id, intent, has_pending_marker, intent_path, pending_path, pending_summary, blocking_ops,
        )
        _check_unapplied_operation_scopes(_owner, op, op_id, task_id, unapplied_ops)

    pending_summary["blocking_operations"] = list(blocking_ops)
    return graph, unapplied_ops


def _check_unapplied_overlap(
    _owner, unapplied_ops: list[tuple[dict[str, Any], set[str], set[str]]], *,
    task_business_scopes: set[str], owning_scope_ids: set[str],
) -> list[dict[str, Any]]:
    non_overlapping: list[dict[str, Any]] = []
    for op, op_business_scopes, op_named_scopes in unapplied_ops:
        op_id = op["operation_id"]
        overlap = sorted((op_business_scopes & task_business_scopes) | (op_named_scopes & owning_scope_ids))
        if overlap:
            _owner._fail(
                _owner.codec.ReasonCode.PENDING,
                stage=_owner.codec.Stage.BUNDLE,
                entity_id=op_id,
                expected="nonoverlapping business scope for unapplied prepared/reserved operation",
                actual={"operation_id": op_id, "state": op["state"], "overlap": overlap},
                resume_ref=_owner.journal._operation_ref(op_id),
            )
        non_overlapping.append(
            {
                "operation_id": op_id,
                "state": op["state"],
                "scope_ids": list(op["frozen"]["scope_ids"]),
            }
        )
    return non_overlapping
