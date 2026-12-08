"""Mvg synthesis recovery synthesis snapshot."""

from __future__ import annotations


def _snapshot(_owner, run, *, excluding):
    """Membership plus exact hashes; no broad unknown-directory/file mask."""
    files, directories = {}, []
    for path in (run, *sorted(run.rglob("*"))):
        if excluding is not None and path.is_relative_to(excluding):
            continue
        info = path.lstat()
        _owner.require(not _owner.stat.S_ISLNK(info.st_mode) and not getattr(info, "st_file_attributes", 0) & 0x400,
                "reparse_topology")
        _owner.require(_owner.stat.S_ISREG(info.st_mode) or _owner.stat.S_ISDIR(info.st_mode), "special_file")
        relative = path.relative_to(run).as_posix()
        if _owner.stat.S_ISDIR(info.st_mode):
            directories.append(relative)
        elif relative == "capability-coordinator.lock":
            _owner.require(info.st_size == 1 and info.st_nlink == 1, "native_lock_shape")
        else:
            _owner.require(info.st_nlink == 1, "hardlinked_evidence")
            files[relative] = _owner.codec.raw_digest(_owner.codec.read_reference_bytes(run, relative))
    return {"files": files, "directories": directories}


def _immutable_snapshot(_owner, snapshot):
    return {"files": {name: digest for name, digest in snapshot["files"].items() if name not in _owner._MUTABLE},
            "directories": snapshot["directories"], "sealed_subtrees": list(_owner._SEALED)}


def _close_immutable(_owner, run, record):
    for name, digest in record["immutable"]["files"].items():
        _owner.require(_owner.codec.raw_digest(_owner.codec.read_reference_bytes(run, name)) == digest, "old_file_changed:" + name)
    # Old directories remain real and cannot be substituted; additions are not historical evidence.
    for name in record["immutable"]["directories"]:
        path = _owner.sources.checked_path(run, name) if name != "." else run
        info = path.lstat()
        _owner.require(_owner.stat.S_ISDIR(info.st_mode) and not getattr(info, "st_file_attributes", 0) & 0x400,
                "old_directory_changed:" + name)
    for prefix in record["immutable"]["sealed_subtrees"]:
        tree = _owner.sources.checked_path(run, prefix)
        expected_files = {name[len(prefix) + 1:]: digest for name, digest in record["immutable"]["files"].items()
                          if name.startswith(prefix + "/")}
        expected_dirs = ["." if name == prefix else name[len(prefix) + 1:]
                         for name in record["immutable"]["directories"]
                         if name == prefix or name.startswith(prefix + "/")]
        actual = _owner._snapshot(tree)
        _owner.require(actual["files"] == expected_files and set(actual["directories"]) == set(expected_dirs),
                "sealed_historical_membership_changed:" + prefix)


def _candidate(_owner, runtime, frozen, drafts):
    return {"schema_version": runtime.candidate.SCHEMA, "input_stage": "3b", "input_identity": frozen["input_identity"],
            "provenance": {"kind": "model_draft", "declaration": "Complete original model draft chain; execution separately replayed",
                           "upstream_model_history": "declared_model", "draft_chain": drafts,
                           "final_draft_identity": _owner.codec.canonical_digest(drafts[-1])},
            "content": _owner.deepcopy(drafts[-1]["content"])}
