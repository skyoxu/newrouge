"""Segmented journal session request authority."""

from __future__ import annotations


def _session_timeout(_owner, self, node):
    state, witness, _budget = self._fresh()
    node = self._node(node)
    import _b_route_segmented_runtime as runtime
    owner = getattr(runtime, "request_timeout", None)
    if not callable(owner):
        raise _owner._core().DependencyUnavailable("segmented_native_timeout_owner_unavailable")
    value = owner(self.root, self.run, state, self.plan, node, witness)
    _owner.require(type(value) is int and value >= 1, "native_time_budget_unavailable")
    return value


def _session_reserve(_owner, self, node, request_identity, *, rendered_request, completed_prefix):
    self._writable()
    state, witness, budget = self._fresh()
    node = self._node(node)
    auxiliary = self._ready_metadata(state, node)
    prefix = _owner._core().verify_completed_prefix(self.root, self.plan, completed_prefix)
    _owner.require(list(prefix) == auxiliary["completed_order"], "genuine_prefix_order_changed")
    for parent, value in prefix.items():
        stored = auxiliary["nodes"][parent]
        _owner.require(stored["result_digest"] == value["result_digest"]
                and _owner._same(stored["reservation"], value["reservation"]), "genuine_prefix_not_original_journal")
    _owner.require(type(request_identity) is dict and set(request_identity) == _owner._REQUEST_FIELDS, "actual_request_identity_shape")
    archive = request_identity["input_archive_ref"]
    archive_path = self._workspace(node).parent / "input-archive.json"
    _owner.require(type(archive) is dict and set(archive) == {"path", "schema_version", "raw_digest"}
            and archive["schema_version"] == "newrouge.b-route-segmented-input-archive.v1"
            and archive["path"] == _owner._relative(self.root, archive_path)
            and type(archive["raw_digest"]) is str and _owner.re.fullmatch(r"sha256:[0-9a-f]{64}", archive["raw_digest"])
            and archive_path.is_file() and _owner.file_sha(_owner._safe(self.root, archive_path)) == archive["raw_digest"],
            "original_input_archive_reference")
    request = _owner._core().validate_request_identity(self.root, self.plan, node, request_identity,
        self._workspace(node), witness, rendered_request=rendered_request, completed_prefix=completed_prefix)
    _owner.require(type(request) is dict and _owner._same(request, request_identity), "actual_request_identity_changed")
    _owner.require(type(request["timeout_sec"]) is int and 1 <= request["timeout_sec"] <= self.timeout(node), "native_timeout_expanded")
    _owner.require(len(self.plan["nodes"]) - len(state["capability_selection"]["calls"]) <= budget["remaining_reservable_calls"],
            "cannot_fund_remaining_plan")
    _owner.require(node["node_id"] not in auxiliary["nodes"], "node_reservation_never_repeated")
    _owner.require(set(node["dependencies"]) <= set(auxiliary["completed_order"]), "missing_parent_receipts")
    lineages = witness["candidate_lineages"]
    _owner.require(all(label in lineages for label in node["candidate_labels"]), "original_lineage_mapping_missing")
    charged_lineages = [] if node["phase"] == "selection" else sorted({lineages[label] for label in node["candidate_labels"]})
    candidate = charged_lineages[0] if len(charged_lineages) == 1 else None
    ledger = state["capability_selection"]
    for lineage in charged_lineages:
        _owner.require(ledger["lineage_invocations"][lineage] < 64, "original_lineage_limit")
    number = len(ledger["calls"]) + 1
    reservation = {"schema_version": _owner.CLAIM, "protocol": self.plan["protocol"], "number": number,
        "reservation_id": self.plan["run_id"] + ":dispatch:" + str(number), "run_id": self.plan["run_id"],
        "phase": node["phase"], "candidate": candidate, "generation": 1, "execution": 1,
        "candidate_labels": _owner.deepcopy(node["candidate_labels"]), "lineage_ids": charged_lineages,
        "reserved_at_utc": _owner._now(), "status": "reserved", "request_identity": _owner.deepcopy(request),
        "workspace": str(self._workspace(node)), "timeout_sec": request["timeout_sec"],
        "model_identity": _owner.deepcopy(witness["runtime_identity"])}
    next_state, next_aux = _owner.deepcopy(state), _owner.deepcopy(auxiliary)
    next_state["capability_selection"]["calls"].append(reservation)
    next_state["capability_selection"]["total_invocations"] += 1
    for lineage in charged_lineages:
        next_state["capability_selection"]["lineage_invocations"][lineage] += 1
    claim = {"schema_version": _owner.CLAIM, "protocol": self.plan["protocol"], "plan_digest": self.plan["plan_digest"],
             "node": _owner.deepcopy(node), "reservation": _owner.deepcopy(reservation), "registry_epoch": witness["registry_epoch"],
             "funding_at_reserve": _owner.deepcopy(witness["funding"]),
             "parents": {parent: prefix[parent]["result_digest"] for parent in node["dependencies"]},
             "native_after_digest": _owner.codec.raw_digest(_owner._json_bytes(next_state)),
             "journal_ref": _owner._relative(self.root, self._publication_path("reserve", node))}
    claim_path = self._workspace(node).parent / "claim.json"
    head = {"schema_version": _owner.HEAD, "status": "active", "run_id": self.plan["run_id"], "plan_digest": self.plan["plan_digest"],
            "node_id": node["node_id"], "reservation_id": reservation["reservation_id"],
            "claim_ref": _owner._relative(self.root, claim_path), "claim_raw_digest": _owner.codec.raw_digest(_owner._json_bytes(claim))}
    next_aux["nodes"][node["node_id"]] = {"status": "unknown", "reservation": _owner.deepcopy(reservation),
                                             "claim_ref": head["claim_ref"]}
    self._transaction("reserve", node, {self.head: head, claim_path: claim, self.run / "run.json": next_state,
                      self.aux: next_aux}, {"reservation": reservation}, witness=witness)
    self._fresh()  # A lost return never gives permission to reserve/dispatch twice.
    self._prefixes[reservation["reservation_id"]] = completed_prefix
    return _owner.deepcopy(reservation)


def _session_reservation(_owner, self, reservation):
    auxiliary = self._auxiliary()
    matches = [(node, auxiliary["nodes"].get(node["node_id"])) for node in self.plan["nodes"]
               if auxiliary["nodes"].get(node["node_id"], {}).get("reservation", {}).get("reservation_id") == reservation.get("reservation_id")]
    _owner.require(len(matches) == 1 and _owner._same(matches[0][1]["reservation"], reservation), "original_reservation_changed")
    node, entry = matches[0]
    _owner.require(entry["status"] == "unknown", "known_packet_not_republished")
    head = self._head()
    _owner.require(head is not None and head["status"] == "active" and head["reservation_id"] == reservation["reservation_id"],
            "one_original_active_claim_required")
    raw_claim = _owner._safe(self.root, self.root / head["claim_ref"]).read_bytes()
    _owner.require(_owner.codec.raw_digest(raw_claim) == head["claim_raw_digest"], "permanent_claim_changed")
    claim = _owner.codec.strict_json_loads(raw_claim)
    _owner.require(_owner._same(claim["reservation"], reservation) and _owner._same(claim["node"], node), "claim_packet_changed")
    return auxiliary, node, entry, head
