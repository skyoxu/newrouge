"""Segmented journal session ledger observations."""

from __future__ import annotations


def _session_pending(_owner, self):
    if not self.journals.exists():
        return []
    pending = []
    for path in sorted(self.journals.iterdir()):
        _owner.require(path.is_file() and _owner.re.fullmatch(_owner._JOURNAL_NAME, path.name),
                "unknown_shared_publication_file")
        value = _owner._read(self.root, path)
        _owner.require(value.get("schema_version") == "newrouge.planning-apply-journal.v1"
                and value.get("status") in {"pending", "complete"}, "original_publication_journal_shape")
        result = value.get("result", {})
        _owner.require(result.get("schema_version") == _owner.TX, "foreign_parallel_journal")
        if value["status"] == "pending":
            pending.append((path, value))
    _owner.require(len(pending) <= 1, "concurrent_shared_pending_claims")
    return pending


def _session_head(_owner, self):
    if not self.head.exists():
        return None
    value = _owner._read(self.root, self.head)
    _owner.require(type(value) is dict and value.get("schema_version") == _owner.HEAD
            and value.get("status") in {"active", "settled"}, "active_head_shape")
    return value


def _session_auxiliary(_owner, self):
    value = _owner._read(self.root, self.aux)
    _owner.require(type(value) is dict and set(value) == {"schema_version", "protocol", "plan_digest", "run_id",
            "nodes", "completed_order", "blocked"} and value["schema_version"] == _owner.SCHEMA
            and value["protocol"] == self.plan["protocol"] and value["plan_digest"] == self.plan["plan_digest"]
            and value["run_id"] == self.plan["run_id"] and type(value["nodes"]) is dict, "auxiliary_identity")
    return value


def _session_publication_path(_owner, self, verb, node):
    ordinal = 0 if node is None else node["ordinal"]
    stem = _owner.hashlib.sha256((str(self.run) + "\0" + self.plan["plan_digest"]).encode()).hexdigest()[:24]
    return self.journals / f"{stem}-{ordinal:03d}-{verb}.json"


def _session_ready_metadata(_owner, self, state, node):
    _owner.require(not self._pending(), "pending_publication_requires_resume")
    auxiliary, head = self._auxiliary(), self._head()
    _owner.require(auxiliary["blocked"] is None and (head is None or head["status"] == "settled"), "unknown_original_claim_blocks_next_node")
    _owner.require(auxiliary["completed_order"] == [n["node_id"] for n in self.plan["nodes"][:node["ordinal"]]]
            and len(state["capability_selection"]["calls"]) == node["ordinal"], "not_next_original_node")
    return auxiliary


def _session_snapshot(_owner, self):
    state, _witness, budget = self._fresh()
    paths = [self.run / "run.json", self.aux, self.plan_path, self.head, self.store / "registry.json"]
    before = {path: path.read_bytes() if path.is_file() else None for path in paths}
    journal_members = sorted(path.name for path in self.journals.iterdir()) if self.journals.exists() else []
    pending = self._pending()
    if pending:
        return {"completed": [], "blocked": {"reason": "pending_original_publication", "journal":
                _owner._relative(self.root, pending[0][0]), "may_redispatch": False}, "budget": budget}
    auxiliary = self._auxiliary()
    _owner.require(type(auxiliary["completed_order"]) is list
            and auxiliary["completed_order"] == [n["node_id"] for n in self.plan["nodes"][:len(auxiliary["completed_order"])]],
            "completed_prefix_order")
    completed = []
    for node in self.plan["nodes"][:len(auxiliary["completed_order"])]:
        entry = auxiliary["nodes"][node["node_id"]]
        _owner.require(entry["status"] == "completed", "completed_status_changed")
        stored = _owner._read(self.root, self.root / entry["result_ref"])
        _owner.require(_owner.file_sha(_owner._safe(self.root, self.root / entry["result_ref"])) == entry["stored_raw_digest"]
                and stored["result_digest"] == entry["result_digest"], "completed_result_changed")
        token = _owner._core().replay_verified_result(self.root, self.plan, node, entry["reservation"], stored)
        value = _owner._core().validate_verified_result(self.plan, node, entry["reservation"], token)
        completed.append({"node_id": node["node_id"], "reservation": _owner.deepcopy(entry["reservation"]),
                          "result": value, "verified_result": token})
    head = self._head()
    blocked = _owner.deepcopy(auxiliary["blocked"])
    if head is not None and head["status"] == "active":
        blocked = {"reason": "original_request_unknown_or_active", "run_id": head["run_id"],
                   "reservation_id": head["reservation_id"], "may_redispatch": False}
    _owner.require(len(completed) <= len(state["capability_selection"]["calls"]), "unpaid_completed_packet")
    self._fresh()
    _owner.require(all((path.read_bytes() if path.is_file() else None) == raw for path, raw in before.items())
            and (sorted(path.name for path in self.journals.iterdir()) if self.journals.exists() else []) == journal_members,
            "snapshot_concurrent_metadata_changed")
    return {"completed": completed, "blocked": blocked, "budget": budget}
