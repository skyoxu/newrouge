"""Selector recovery retained current pins."""

from __future__ import annotations

from pathlib import Path


def _new_paths(_owner, state, anchor):
    """Finite native write domain, not a wildcard exclusion of the new run."""
    workspace = _owner.RUN_REF + "/s1/attempt-1"
    top = {"A.json", "B.json", "C.json", "accepted-seed.json", "comparison-seed.json", "comparison-context.json",
           "comparison-A.json", "comparison-B.json", "comparison-C.json", "output-schema.json", "stage-cost.json",
           "selection-receipt.json", "execution-binding-1-selection.json", "host-execution-1-selection.json"}
    files = {workspace + "/" + name for name in top}
    sandbox = workspace + "/llm-sandbox/attempt-1/selection"
    files.update(sandbox + "/" + name for name in ("prompt-1-selection.txt", "output-schema.json", "selection.json", "runner-input-integrity.json"))
    source_prefix = _owner.RUN_REF + "/analysis-input/"
    files.update(workspace + "/analysis-input/" + name[len(source_prefix):]
                 for name in anchor["manifest"]["files"] if name.startswith(source_prefix))
    files.update(_owner.RUN_REF + "/recovery/s1/" + name for name in ("claim.json", "record.json", "committed.json", "intent.json", "receipt.json", "failure.json"))
    if len(state["capability_selection"]["calls"]) == 13:
        files.add(_owner.RUN_REF + "/dispatch-receipts/dispatch-13.json")
    ledger = state["capability_selection"]
    pointers = [ledger.get("checkpoint_head")]
    view = ledger.get("current") or {}
    pointers.append((view.get("checkpoint_preparation") or {}).get("pointer"))
    pointers.extend(step.get("checkpoint") for step in ledger.get("selected", []))
    for pointer in pointers:
        if pointer is not None:
            identity = pointer.get("transaction_id", "")
            _owner.require(_owner.re.fullmatch(r"sha256:[0-9a-f]{64}", identity) is not None
                    and pointer.get("path") == "capability-checkpoints/" + identity[7:] + "/payload.json", "native_checkpoint_path")
            files.add(_owner.RUN_REF + "/" + pointer["path"])
    if len(ledger["calls"]) == 13:
        files.add(_owner.RUN_REF + "/checkpoint-commit-outcome.json")
    if ledger.get("selected"):
        files.update(_owner.RUN_REF + "/accepted-chain/" + name for name in ("proposal.json", "admission-review.json", "admission-execution.json"))
        files.update((_owner.RUN_REF + "/proposal.json", _owner.RUN_REF + "/handoff.json"))
    directories = {_owner.RUN_REF + "/s1", workspace, workspace + "/analysis-input", sandbox,
                   workspace + "/llm-sandbox", workspace + "/llm-sandbox/attempt-1", _owner.RUN_REF + "/recovery/s1"}
    for name in files:
        parent = Path(name).parent
        while parent.as_posix().startswith(_owner.RUN_REF + "/"):
            directories.add(parent.as_posix())
            parent = parent.parent
    directories.update(workspace + "/analysis-input/" + name[len(source_prefix):]
                       for name in anchor["manifest"]["directories"] if name.startswith(source_prefix))
    return files, directories, sandbox


def _old_files_close(_owner, root, anchor, state, *, publication_images):
    publication_images = _owner._images_for_action(root, publication_images)
    for reference, digest in anchor["manifest"]["files"].items():
        if reference in _owner._PROJECTIONS:
            continue
        _owner.require(_owner.codec.raw_digest(_owner.codec.read_reference_bytes(root, reference)) == digest, "retained_file_changed:" + reference)
    for reference in anchor["manifest"]["directories"]:
        path = _owner.sources.checked_path(root, reference)
        info = path.lstat()
        _owner.require(_owner.stat.S_ISDIR(info.st_mode) and not getattr(info, "st_file_attributes", 0) & 0x400,
                "retained_directory_changed")
    # Every old candidate/failed-selector subtree is sealed, including membership.
    sealed = [_owner.RUN_REF + "/candidates", _owner.RUN_REF + "/analysis-input", _owner.RUN_REF + "/capability-selection",
              _owner.RUN_REF + "/recovery/m1"]
    for prefix in sealed:
        path = _owner.sources.checked_path(root, prefix)
        actual_files, actual_dirs = set(), set()
        for item in path.rglob("*"):
            info = item.lstat()
            reference = item.relative_to(root).as_posix()
            _owner.require(not _owner.stat.S_ISLNK(info.st_mode) and not getattr(info, "st_file_attributes", 0) & 0x400,
                    "retained_reparse")
            if _owner.stat.S_ISDIR(info.st_mode):
                actual_dirs.add(reference)
            else:
                _owner.require(_owner.stat.S_ISREG(info.st_mode) and info.st_nlink == 1, "retained_special_or_link")
                actual_files.add(reference)
        expected_files = {name for name in anchor["manifest"]["files"] if name.startswith(prefix + "/")}
        expected_dirs = {name for name in anchor["manifest"]["directories"] if name.startswith(prefix + "/")}
        _owner.require(actual_files == expected_files and actual_dirs == expected_dirs, "sealed_retained_membership_changed")
    allowed_files, allowed_dirs, sandbox = _owner._new_paths(state, anchor)
    allowed_files.update(_owner._journal_artifacts(root, anchor, publication_images=publication_images))
    before_files, before_dirs = anchor["manifest"]["files"], set(anchor["manifest"]["directories"])
    for path in (root / _owner.RUN_REF).rglob("*"):
        relative = path.relative_to(root).as_posix()
        info = path.lstat()
        _owner.require(not _owner.stat.S_ISLNK(info.st_mode) and not getattr(info, "st_file_attributes", 0) & 0x400, "new_namespace_reparse")
        if _owner.stat.S_ISDIR(info.st_mode):
            _owner.require(relative in before_dirs or relative in allowed_dirs, "unknown_new_directory:" + relative)
        else:
            _owner.require(_owner.stat.S_ISREG(info.st_mode) and info.st_nlink == 1, "new_namespace_special_file")
            if relative == _owner.RUN_REF + "/capability-coordinator.lock":
                _owner.require(info.st_size == 1, "native_mutex_shape")
                continue
            protocol = (relative.startswith(sandbox + "/") and _owner.re.fullmatch(
                r"selection\.json\.[0-9a-f]{32}\.app-server\.(jsonl|stderr\.txt)", path.name) is not None)
            _owner.require(relative in before_files or relative in allowed_files or protocol, "unknown_new_file:" + relative)


def verify_retained_selector_capture(_owner, root, capture, *, current_state):
    """No runtime/transition/native recursion: actual raw/current/source close."""
    root = Path(root).resolve()
    _owner.require(type(capture) is _owner._RetainedSelectorCapture and capture._seal is _owner._SEAL and capture._root == root,
            "factory_capture_required")
    _owner.require(_owner.same(capture._identity, _owner._anchor_identity()), "sealed_capture_identity_changed")
    anchor = _owner._trusted_anchor(root)
    _owner.require(_owner.same(anchor, capture._anchor), "capture_instance_changed")
    if current_state["b_route_execution_transition"]["schema_version"] == _owner.SELECTOR_EPOCH_SCHEMA:
        _owner.require(_owner.is_selector_recovery(current_state), "selector_reference_required")
    else:
        _owner.require(_owner.codec.raw_digest(_owner.codec.read_reference_bytes(root, _owner.RUN_REF + "/run.json")) == _owner.ORIGINAL_RUN_DIGEST
                and _owner.same(current_state, anchor["original_state"]), "original_live_r19_state_required")
    _owner._current_projection(anchor, current_state)
    _owner._old_files_close(root, anchor, current_state)
    _owner._close_sources(root, anchor)
    return _owner.deepcopy(anchor["original_state"])
