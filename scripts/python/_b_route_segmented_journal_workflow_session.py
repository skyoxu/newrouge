"""Segmented journal workflow session."""

from __future__ import annotations

from pathlib import Path


def open_workflow(_owner, root, *, run_dir, plan, read_only):
    """Opt-in born/source validation precedes even lock-file/directory writes."""
    core = _owner._core()
    _owner.require(type(read_only) is bool, "read_only_boolean_required")
    plan = core.validate_plan(plan)
    root, run_dir = Path(root).resolve(), Path(run_dir).resolve()
    _owner._safe(root, run_dir)
    state = _owner._read(root, run_dir / "run.json")
    witness = core.require_segmented_run(root, run_dir, state, plan)
    _owner._ledger_budget(state, plan, witness)
    store = Path(witness["registry_store"])
    _owner.require(store == root / "logs/ci/mvg-recovery" and _owner.recovery.store_root(root, state) == store
            and (store / "registry.json").is_file(), "original_registry_required")
    if read_only:
        # Status/verification does not create a lock file or repair publication.
        session = _owner._Session(_owner._SEAL, root, run_dir, plan, witness)
        session._read_only = True
        _owner.require(not session._pending(), "read_only_pending_publication")
        _owner.require(session.aux.is_file() and session.plan_path.is_file()
                and _owner._same(_owner._read(root, session.plan_path), plan), "read_only_existing_workflow_required")
        session._auxiliary()
        try:
            yield session
        finally:
            session._closed = True
        return
    # Exactly the existing operation mutex and native run mutex, in this order.
    with _owner.recovery.operation_lock(root, state), _owner.coordinator_lock(run_dir):
        session = _owner._Session(_owner._SEAL, root, run_dir, plan, witness)
        try:
            session._initialize()
            yield session
        finally:
            session._closed = True
