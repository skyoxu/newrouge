"""Observability planning run reuse."""

from __future__ import annotations


def _observe_planning_run_reuse(_owner, agg, rdir, run_id):
    aj_path = rdir / "apply-journal.json"
    if _owner.os.path.lexists(aj_path):
        _owner._ingest_apply_journal(agg, aj_path, default_op_id=run_id)

    # Bounded 1-level completed-recovery/*.json -> Class 1 reuse evidence
    cr_dir = rdir / "completed-recovery"
    for cfile in _owner._safe_children(cr_dir, agg, files_only=True, limit=50):
        if not cfile.name.endswith(".json"):
            continue
        cdata, csha, crel = _owner._read_strict_json(agg, cfile)
        if cdata is None:
            continue
        csel = cdata.get("capability_selection") if isinstance(cdata.get("capability_selection"), dict) else {}
        chead = csel.get("checkpoint_head") if isinstance(csel.get("checkpoint_head"), dict) else {}
        agg.add_planning_adoption_record({
            "reuse_class": "planning_adoption_reuse",
            "source_run_id": cdata.get("run_id") or run_id,
            "source_transaction_id": chead.get("transaction_id") or cdata.get("transaction_id"),
            "target_run_id": cdata.get("target_run_id"),
            "capability_id": cdata.get("capability_id"),
            "decision": "revoked" if cdata.get("revoked") is True or cdata.get("epoch_invalidated") is True else "adopted",
            "reason": "completed_recovery_revoked" if cdata.get("revoked") is True else "completed_recovery_snapshot_available",
            "original_locator": _owner._locator(crel, csha),
        })


def _observe_planning_recovery_registries(_owner, agg):
    cleared_epochs: set[int] = set()
    for clear_dir_rel in ("logs/ci/mvg-planning/clears", "logs/ci/capability-planning/clears"):
        cdir = agg.root / clear_dir_rel
        for cf in _owner._safe_children(cdir, agg, files_only=True, limit=50):
            if not cf.name.endswith(".json"):
                continue
            cdata, _csha, _crel = _owner._read_strict_json(agg, cf)
            if isinstance(cdata, dict):
                ep = _owner._positive_or_zero_int(cdata.get("cleared_epoch"))
                if ep is not None:
                    cleared_epochs.add(ep)

    for reg_rel in (
        "logs/ci/mvg-recovery/registry.json",
        "logs/ci/capability-recovery/registry.json",
        "logs/ci/mvg-planning/recovery/registry.json",
        "logs/ci/capability-planning/recovery/registry.json",
    ):
        reg_path = agg.root / reg_rel
        if not _owner.os.path.lexists(reg_path):
            continue
        reg_data, reg_sha, rel = _owner._read_strict_json(agg, reg_path)
        if not isinstance(reg_data, dict):
            continue
        reg_epoch = _owner._positive_or_zero_int(reg_data.get("epoch"))
        revoked_set = set(reg_data.get("revoked") or []) if isinstance(reg_data.get("revoked"), list) else set()
        for entry in reg_data.get("entries", []) if isinstance(reg_data.get("entries"), list) else []:
            if not isinstance(entry, dict):
                continue
            tx = entry.get("transaction_id")
            ancestry = set(entry.get("ancestry") or []) if isinstance(entry.get("ancestry"), list) else set()
            ent_epoch = _owner._positive_or_zero_int(entry.get("epoch"))
            epoch_invalid = (
                entry.get("epoch_invalidated") is True
                or (reg_epoch is not None and ent_epoch is not None and ent_epoch < reg_epoch)
                or (ent_epoch is not None and ent_epoch in cleared_epochs)
            )
            is_revoked = (tx in revoked_set) or bool(ancestry & revoked_set) or entry.get("revoked") is True or epoch_invalid
            src_run = entry.get("run_id")
            if agg.filter_run_id and src_run != agg.filter_run_id and entry.get("target_run_id") != agg.filter_run_id:
                continue
            if agg.filter_stage and agg.filter_stage.lower() != "3b":
                continue
            agg.add_planning_adoption_record({
                "reuse_class": "planning_adoption_reuse",
                "source_run_id": src_run,
                "source_transaction_id": tx,
                "target_run_id": entry.get("target_run_id"),
                "capability_id": entry.get("capability_id"),
                "decision": "revoked" if is_revoked else "adopted",
                "reason": (
                    "epoch_invalidated" if epoch_invalid
                    else "transaction_or_ancestry_revoked" if is_revoked
                    else "registered_committed_capability_checkpoint"
                ),
                "original_locator": _owner._locator(rel, reg_sha),
            })
