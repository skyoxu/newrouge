"""Mvg synthesis recovery synthesis recovery entry."""

from __future__ import annotations

from pathlib import Path
import _b_route_mvg_synthesis_recovery_synthesis_recovery_capture as _synthesis_recovery_capture
import _b_route_mvg_synthesis_recovery_synthesis_recovery_publication as _synthesis_recovery_publication


def prepare(
    _owner, root, run_dir, *, original_source_root, current_commit, prior_source_root,
    prior_commit, expected_run_digest, expected_append_digest, root_terminal_observation,
):
    """Explicit CAS preparation, never a run restart or direct model invocation."""
    import _b_route_execution_transition as transition
    from _mvg_capability_checkpoint import coordinator_lock
    root, run = Path(root).resolve(), Path(run_dir).resolve()
    _owner.require(run == _owner.sources.checked_path(root, _owner.RUN_REF) and prior_commit == _owner.PRIOR_COMMIT, "explicit_original_m4")
    _owner.require(expected_run_digest == _owner.ORIGINAL_RUN_DIGEST and expected_append_digest == _owner.ORIGINAL_APPEND_DIGEST,
            "root_literal_snapshot_required")
    _owner.path_preflight(root)
    home = run / "recovery" / _owner.NAMESPACE
    with coordinator_lock(run), transition._verification_transaction():
        old, append, before, observation, raw_run, raw_append, record = _synthesis_recovery_capture._capture_synthesis_recovery_record(_owner,
            root, run, home, expected_run_digest, expected_append_digest, root_terminal_observation,
            transition, original_source_root, current_commit, prior_source_root, prior_commit,
        )
    # Fresh witness ran at transaction exit. Re-lock and recheck raw CAS before any publication.
    with coordinator_lock(run):
        reference = _synthesis_recovery_publication._publish_recovery_preimages(_owner,
            root, run, home, before, observation, record, old, append, raw_run, raw_append,
        )
    return {"status": "mvg-synthesis-recovery-prepared", "record": reference, "model_calls": 0,
            "retained_logical_calls": 7, "next_dispatch": "m4:dispatch:8", "released": 0}
