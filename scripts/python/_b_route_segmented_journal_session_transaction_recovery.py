"""Segmented journal session transaction recovery."""

from __future__ import annotations


def _session_transaction(_owner, self, verb, node, targets, result, *, witness):
    self._writable()
    _owner.require(not self._pending(), "pending_publication_requires_resume")
    path = self._publication_path(verb, node)
    _owner.require(not _owner.os.path.lexists(path), "publication_already_consumed")
    path.parent.mkdir(parents=True, exist_ok=True)
    for target in targets:
        _owner._safe(self.root, target)
    authority = {witness["born_ref"]["path"]: witness["born_ref"]["raw_digest"]}
    value = {"schema_version": _owner.TX, "protocol": self.plan["protocol"], "plan_digest": self.plan["plan_digest"],
             "run_id": self.plan["run_id"], "run_path": _owner._relative(self.root, self.run / "run.json"),
             "verb": verb, "node_id": None if node is None else node["node_id"], "result": result}
    # The existing store mutex is short and never spans rendering/model IO.
    with _owner.coordinator_lock(self.store):
        actual = _owner.recovery.registry(self.root, _owner._read(self.root, self.run / "run.json"))
        _owner.require(actual["epoch"] == witness["registry_epoch"], "publication_registry_epoch_changed")
        if verb in {"reserve", "complete"}:
            import _b_route_segmented_runtime as runtime
            claim_path = self._workspace(node).parent / ("claim.json" if verb == "reserve" else "complete-claim.json")
            native_after = _owner.codec.raw_digest(_owner._json_bytes(targets[self.run / "run.json"]))
            _owner.require(targets[claim_path]["native_after_digest"] == native_after
                    and targets[claim_path]["journal_ref"] == _owner._relative(self.root, path), "publication_claim_after_binding")
            targets = dict(targets)
            targets[self.store / "registry.json"] = runtime.with_ledger_head(self.root, actual, self.run,
                self.plan, witness, journal_ref=_owner._relative(self.root, path),
                claim_ref=_owner._relative(self.root, claim_path), claim_raw_digest=_owner.codec.raw_digest(_owner._json_bytes(targets[claim_path])),
                run_after_digest=native_after)
        _owner.create_journal(self.root, path, targets, authority, value)
        self._resume_one(path)
    return result


def _session_journal_targets(_owner, self, verb, node):
    base = {self.aux}
    if verb == "finalize":
        return {self.run / "q/completion.json"}
    if verb == "init":
        return base | {self.plan_path}
    workspace = self._workspace(node)
    if verb == "reserve":
        return base | {self.head, workspace.parent / "claim.json", self.run / "run.json", self.store / "registry.json"}
    if verb == "complete":
        return base | {self.head, workspace.parent / "result.json", workspace.parent / "complete-claim.json",
                       self.run / "run.json", self.store / "registry.json"}
    _owner.require(verb == "fail", "unknown_publication_verb")
    return base | {self.head, workspace.parent / "failure.json"}


def _session_resume_one(_owner, self, path):
    journal = _owner._read(self.root, path)
    metadata = journal.get("result", {})
    _owner.require(metadata.get("schema_version") == _owner.TX and metadata.get("plan_digest") == self.plan["plan_digest"]
            and metadata.get("run_id") == self.plan["run_id"]
            and metadata.get("run_path") == _owner._relative(self.root, self.run / "run.json"), "foreign_pending_publication")
    verb = metadata["verb"]
    node = None if verb in {"init", "finalize"} else next((n for n in self.plan["nodes"] if n["node_id"] == metadata["node_id"]), None)
    _owner.require(verb in {"init", "finalize"} or node is not None, "pending_node_not_in_plan")
    expected = self._journal_targets(verb, node)
    actual = {_owner._safe(self.root, self.root / row["path"]) for row in journal["entries"]}
    _owner.require(actual == expected and len(actual) == len(journal["entries"]), "pending_target_domain_changed")
    _owner.require(all(row.get("mutable_json_keys_after_complete", []) == [] for row in journal["entries"]),
            "generic_mutability_mask_forbidden")
    for reference, digest in journal["authority_inputs"].items():
        _owner.require(_owner.file_sha(_owner._safe(self.root, self.root / reference)) == digest, "pending_exact_authority_changed")
    def writer(target, payload):
        _owner._safe(self.root, target)
        target.parent.mkdir(parents=True, exist_ok=True)
        _owner._original_writer(self.root, target, payload)
    return _owner.resume_journal(self.root, path, writer)


def _session_resume(_owner, self):
    """Roll forward the original metadata transaction; never dispatch again."""
    self._writable()
    self._fresh()
    with _owner.coordinator_lock(self.store):
        for path, _value in self._pending():
            self._resume_one(path)
    return self.snapshot()


def _session_initialize(_owner, self):
    state, witness, budget = self._fresh()
    pending = self._pending()
    if pending:
        metadata = pending[0][1]["result"]
        _owner.require(metadata["run_id"] == self.plan["run_id"] and metadata["plan_digest"] == self.plan["plan_digest"],
                "another_original_publication_pending")
        return  # Only snapshot/resume is useful; no second intent is created.
    head = self._head()
    _owner.require(head is None or head["status"] == "settled" or head["run_id"] == self.plan["run_id"]
            and head["plan_digest"] == self.plan["plan_digest"], "another_original_claim_active")
    remaining_nodes = len(self.plan["nodes"]) - len(state["capability_selection"]["calls"])
    _owner.require(remaining_nodes <= budget["remaining_reservable_calls"], "cannot_fund_complete_original_plan")
    if self.aux.exists():
        _owner.require(_owner._same(_owner._read(self.root, self.plan_path), self.plan), "persisted_plan_changed")
        self._auxiliary()
        return
    _owner.require(not _owner.os.path.lexists(self.plan_path), "partial_auxiliary_initialization")
    _owner.require(state["capability_selection"]["calls"] == [], "new_auxiliary_cannot_erase_paid_prefix")
    initial = {"schema_version": _owner.SCHEMA, "protocol": self.plan["protocol"], "plan_digest": self.plan["plan_digest"],
               "run_id": self.plan["run_id"], "nodes": {}, "completed_order": [], "blocked": None}
    self._transaction("init", None, {self.plan_path: self.plan, self.aux: initial}, {"initialized": True}, witness=witness)


def _session_workspace(_owner, self, node):
    self._writable()
    state, _witness, _budget = self._fresh()
    node = self._node(node)
    self._ready_metadata(state, node)
    path = self._workspace(node)
    _owner.require(not _owner.os.path.lexists(path.parent / "claim.json"), "node_claim_already_consumed")
    _owner.require(not _owner.os.path.lexists(path), "model_workspace_must_be_fresh")
    path.parent.mkdir(parents=True, exist_ok=True)  # Renderer alone creates the exact final three-file sandbox.
    return path
