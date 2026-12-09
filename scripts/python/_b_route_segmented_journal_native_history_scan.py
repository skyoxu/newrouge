"""Segmented journal native history scan."""

from __future__ import annotations


def _observe_native_journal_files(_owner, root, run, directory, state):
    owned, pending, pending_views = [], [], []
    if directory.exists():
        for path in sorted(directory.iterdir()):
            _owner.require(path.is_file() and _owner.re.fullmatch(_owner._JOURNAL_NAME, path.name),
                    "unknown_shared_journal_member")
            journal = _owner._read(root, path)
            _owner.require(journal.get("schema_version") == "newrouge.planning-apply-journal.v1"
                    and journal.get("status") in {"pending", "complete"}, "native_history_original_journal")
            metadata = journal.get("result", {})
            _owner.require(metadata.get("schema_version") == _owner.TX, "native_history_foreign_journal")
            if journal["status"] == "pending":
                pending.append({"journal_ref": _owner._relative(root, path), "run_id": metadata["run_id"],
                                "node_id": metadata["node_id"], "verb": metadata["verb"], "may_redispatch": False})
            if metadata.get("run_path") == _owner._relative(root, run / "run.json"):
                _owner.require(metadata["run_id"] == state["run_id"], "native_history_run_mix")
                for row in journal["entries"]:
                    _owner.require(_owner.codec.raw_digest(_owner._json_bytes(row["payload"])) == row["after_sha256"], "native_history_target_digest")
                    if journal["status"] == "pending" and row["path"] == _owner._relative(root, run / "run.json"):
                        actual_raw = _owner.file_sha(_owner._safe(root, run / "run.json"))
                        _owner.require(actual_raw in {row["before_sha256"], row["after_sha256"]}, "pending_native_not_original_before_or_after")
                        pending_views.append({"journal_ref": _owner._relative(root, path), "before_digest": row["before_sha256"],
                            "after_digest": row["after_sha256"], "actual_relation": "after" if actual_raw == row["after_sha256"] else "before",
                            "target_path": row["path"]})
                owned.append((path, journal))
    _owner.require(len(pending) <= 1, "multiple_active_native_publications")
    return owned, pending, pending_views
