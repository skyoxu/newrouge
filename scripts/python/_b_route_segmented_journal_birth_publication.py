"""Segmented journal birth publication."""

from __future__ import annotations

from pathlib import Path


def publish_born(_owner, root, run_dir, *, files, registry_after):
    """JSON-only metadata primitive for the qualified runtime under original locks.

    This creates a new namespace; it cannot retrofit an existing run, produce
    native qualification or authorize a model. The runtime owns qualification and
    original operation/run/store locking before entering this primitive.
    """
    root, run = Path(root).resolve(), Path(run_dir).resolve()
    _owner._safe(root, run)
    _owner.require(type(files) is dict and files and run / "run.json" in files, "born_exact_json_files_required")
    if run.exists():
        children = list(run.iterdir())
        _owner.require(all(path.name == "capability-coordinator.lock" and path.is_file()
                    and path.stat().st_size == 1 and path.stat().st_nlink == 1 for path in children),
                "born_namespace_must_be_new")
    _owner.require(all(type(value) is dict for value in files.values()), "born_json_values_only")
    _owner.require(all(_owner._safe(root, path).is_relative_to(run) for path in files), "born_file_outside_new_run")
    state = files[run / "run.json"]
    _owner.require(state.get("capability_selection", {}).get("calls") == []
            and _owner._integer(state["capability_selection"].get("total_invocations"))
            and state["capability_selection"]["total_invocations"] == 0, "born_before_first_native_call")
    born = [value for value in files.values() if value.get("schema_version") == "newrouge.b-route-segmented-born.v1"]
    _owner.require(len(born) == 1 and born[0]["run_id"] == state["run_id"] and born[0]["initial_calls"] == 0,
            "born_original_zero_archive")
    _owner.require(any(Path(path).name in {"claim.json", "birth-claim.json"} for path in files), "born_permanent_claim_required")
    store = _owner.recovery.store_root(root, state)
    _owner.require(store == root / "logs/ci/mvg-recovery", "born_original_registry")
    registry_path = store / "registry.json"
    before = _owner._read(root, registry_path)
    _owner.require(all(_owner._same(value, registry_after.get(key)) for key, value in before.items() if key != "segmented_runs")
            and set(registry_after) == set(before) | {"segmented_runs"}, "born_cannot_change_legacy_registry")
    index = registry_after["segmented_runs"]
    previous = before.get("segmented_runs", {"runs": []})
    _owner.require(type(index) is dict and index.get("schema_version") == "newrouge.b-route-segmented-run-index.v1"
            and index.get("campaign") == "story25" and type(index.get("runs")) is list
            and len(index["runs"]) == len(previous["runs"]) + 1
            and _owner._same(index["runs"][:-1], previous["runs"])
            and index["runs"][-1]["run_path"] == _owner._relative(root, run / "run.json"), "born_index_append_only")
    journals = store / "activity/segmented-journals"
    if journals.exists():
        for path in journals.iterdir():
            _owner.require(path.is_file() and _owner.re.fullmatch(_owner._JOURNAL_NAME, path.name), "born_unknown_shared_publication")
            _owner.require(_owner._read(root, path).get("status") == "complete", "born_pending_publication_blocks_new_run")
    stem = _owner.hashlib.sha256((str(run) + "\0" + born[0]["plan_digest"]).encode()).hexdigest()[:24]
    path = journals / (stem + "-000-born.json")
    _owner.require(not _owner.os.path.lexists(path), "born_publication_already_claimed")
    path.parent.mkdir(parents=True, exist_ok=True)
    targets = dict(files)
    targets[registry_path] = registry_after
    metadata = {"schema_version": _owner.TX, "protocol": born[0]["protocol"], "plan_digest": born[0]["plan_digest"],
                "run_id": state["run_id"], "run_path": _owner._relative(root, run / "run.json"), "verb": "born",
                "node_id": None, "result": {"born": True, "model_calls": 0}}
    _owner.create_journal(root, path, targets, {}, metadata)
    _owner.resume_journal(root, path, lambda target, payload: _owner._original_writer(root, target, payload))
    return {"journal_ref": _owner._relative(root, path), "model_calls": 0, "native_qualified": False}


def resume_born(_owner, root, run_dir, *, journal_ref):
    """Same original known birth transaction under runtime-owned original locks."""
    root, run = Path(root).resolve(), Path(run_dir).resolve()
    path = _owner._safe(root, root / journal_ref)
    _owner.require(path.parent == root / "logs/ci/mvg-recovery/activity/segmented-journals", "born_original_journal_namespace")
    value = _owner._read(root, path)
    metadata = value.get("result", {})
    _owner.require(metadata.get("schema_version") == _owner.TX and metadata.get("verb") == "born"
            and metadata.get("run_path") == _owner._relative(root, run / "run.json"), "not_original_born_transaction")
    registry = root / "logs/ci/mvg-recovery/registry.json"
    _owner.require(len({row["path"] for row in value["entries"]}) == len(value["entries"])
            and all(_owner._safe(root, root / row["path"]) == registry or _owner._safe(root, root / row["path"]).is_relative_to(run)
                    for row in value["entries"]), "born_transaction_target_scope")
    for row in value["entries"]:
        _owner.require(row.get("mutable_json_keys_after_complete", []) == [], "born_mutability_mask")
        if row["path"] == _owner._relative(root, run / "run.json"):
            _owner.require(row["payload"]["capability_selection"]["calls"] == []
                    and row["payload"]["capability_selection"]["total_invocations"] == 0, "born_cannot_restore_paid_run")
    result = _owner.resume_journal(root, path, lambda target, payload: _owner._original_writer(root, target, payload))
    return {"publication": result, "model_calls": 0, "native_qualified": False}
