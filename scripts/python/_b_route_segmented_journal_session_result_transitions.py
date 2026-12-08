"""Segmented journal session result transitions."""

from __future__ import annotations


def _session_complete(_owner, self, reservation, verified_result):
    self._writable()
    state, witness, _budget = self._fresh()
    auxiliary, node, entry, head = self._reservation(reservation)
    prefix = self._prefixes.get(reservation["reservation_id"])
    if prefix is None:
        snapshot = self.snapshot()
        prefix = _owner._core().capture_completed_prefix(self.root, self.plan,
            {item["node_id"]: item["verified_result"] for item in snapshot["completed"]})
    previous = _owner._core().verify_completed_prefix(self.root, self.plan, prefix)
    _owner.require(list(previous) == auxiliary["completed_order"], "completion_prefix_order_changed")
    original_claim = _owner._read(self.root, self.root / head["claim_ref"])
    _owner.require(_owner._same(original_claim["parents"], {parent: previous[parent]["result_digest"] for parent in node["dependencies"]}),
            "completion_claim_parents_changed")
    for parent, result in previous.items():
        _owner.require(auxiliary["nodes"][parent]["result_digest"] == result["result_digest"], "completion_prefix_journal_changed")
    _owner._core().validate_result_independence(self.root, self.run, self.plan, prefix, verified_result)
    value = _owner._core().validate_verified_result(self.plan, node, reservation, verified_result)
    _owner.require(type(value) is dict, "verified_result_not_persistable")
    # Factory verification is repeated against the exact original artifacts;
    # no caller boolean or copied result dictionary grants completion.
    _owner._core().verify_manifest(self.root, self.plan["manifest"])
    result_path = self._workspace(node).parent / "result.json"
    next_state, next_aux = _owner.deepcopy(state), _owner.deepcopy(auxiliary)
    rows = [row for row in next_state["capability_selection"]["calls"] if row["reservation_id"] == reservation["reservation_id"]]
    _owner.require(len(rows) == 1 and "outcome" not in rows[0] and _owner._same(rows[0], reservation), "native_outcome_already_recorded")
    binding = value["binding"]
    elapsed = binding["host_execution"]["active_elapsed_seconds"]
    _owner.require(_owner._number(elapsed), "actual_elapsed_time_required")
    rows[0]["outcome"] = {"status": "completed", "completed_at_utc": _owner._now(), "output_sha256": binding["output_sha256"],
                          "active_elapsed_seconds": elapsed, "segmented_result_digest": value["result_digest"]}
    next_state["active_elapsed_seconds"] = state.get("active_elapsed_seconds", 0) + elapsed
    next_aux["nodes"][node["node_id"]].update(status="completed", result_ref=_owner._relative(self.root, result_path),
        result_digest=value["result_digest"], stored_raw_digest=_owner.codec.raw_digest(_owner._json_bytes(value)))
    next_aux["completed_order"].append(node["node_id"])
    next_aux["blocked"] = None
    settled = {**head, "status": "settled"}
    complete_claim = {"schema_version": _owner.CLAIM, "protocol": self.plan["protocol"], "plan_digest": self.plan["plan_digest"],
        "node_id": node["node_id"], "reservation_id": reservation["reservation_id"],
        "original_claim_ref": head["claim_ref"], "original_claim_raw_digest": head["claim_raw_digest"],
        "result_digest": value["result_digest"], "native_after_digest": _owner.codec.raw_digest(_owner._json_bytes(next_state)),
        "journal_ref": _owner._relative(self.root, self._publication_path("complete", node))}
    self._transaction("complete", node, {result_path: value, self._workspace(node).parent / "complete-claim.json": complete_claim,
                      self.run / "run.json": next_state,
                      self.aux: next_aux, self.head: settled}, {"node_id": node["node_id"], "recorded": True}, witness=witness)
    return {"node_id": node["node_id"], "recorded": True, "native_qualified": False}


def _session_fail(_owner, self, reservation, diagnostic):
    self._writable()
    _state, witness, _budget = self._fresh()
    auxiliary, node, _entry, head = self._reservation(reservation)
    _owner.require(type(diagnostic) is dict, "failure_diagnostic_shape")
    value = {"schema_version": _owner.SCHEMA + ".failure", "protocol": self.plan["protocol"], "plan_digest": self.plan["plan_digest"],
             "node_id": node["node_id"], "reservation": _owner.deepcopy(reservation), "diagnostic": _owner.deepcopy(diagnostic),
             "outcome": "unknown", "may_redispatch": False, "released": 0}
    next_aux = _owner.deepcopy(auxiliary)
    next_aux["blocked"] = {"reason": "original_request_unknown", "reservation_id": reservation["reservation_id"],
                           "may_redispatch": False}
    # No unverified diagnostic can publish failed/completed native outcome.
    self._transaction("fail", node, {self._workspace(node).parent / "failure.json": value,
                      self.aux: next_aux, self.head: head}, {"blocked": True, "released": 0}, witness=witness)
    return value


def _session_finalize(_owner, self, completion_token):
    """Publish new-protocol auxiliary completion, never legacy admission."""
    self._writable()
    _state, witness, _budget = self._fresh()
    _owner.require(not self._pending(), "pending_publication_requires_resume")
    auxiliary, head = self._auxiliary(), self._head()
    _owner.require(auxiliary["blocked"] is None and head is not None and head["status"] == "settled"
            and auxiliary["completed_order"] == [node["node_id"] for node in self.plan["nodes"]],
            "completion_requires_all_settled_nodes")
    value = _owner._core().validate_completion(self.root, self.plan, completion_token)
    _owner.require(_owner._same(value["results"], [{"node_id": node["node_id"],
            "result_digest": auxiliary["nodes"][node["node_id"]]["result_digest"]} for node in self.plan["nodes"]]),
            "completion_not_original_paid_results")
    path = self.run / "q/completion.json"
    if _owner.os.path.lexists(path):
        _owner.require(_owner._safe(self.root, path).read_bytes() == _owner._json_bytes(value), "completion_never_replaced")
        return {"completion_ref": _owner._relative(self.root, path), "raw_digest": _owner.file_sha(path), "model_calls": 0}
    self._transaction("finalize", None, {path: value}, {"completion_ref": _owner._relative(self.root, path)}, witness=witness)
    return {"completion_ref": _owner._relative(self.root, path), "raw_digest": _owner.file_sha(path), "model_calls": 0}
