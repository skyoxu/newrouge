"""Selector recovery metadata transactions."""

from __future__ import annotations


def _durable(_owner, path, value, *, exclusive):
    raw = (_owner.json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")
    if exclusive:
        _owner._publish_transaction(path, value, raw)
        return raw
    target = path if exclusive else path.with_name(path.name + "." + _owner.uuid.uuid4().hex + ".tmp")
    with target.open("xb") as stream:
        stream.write(raw)
        stream.flush()
        _owner.os.fsync(stream.fileno())
    if not exclusive:
        _owner.os.replace(target, path)
    return raw


def _json_bytes(_owner, value):
    return (_owner.json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")


def _transaction_operations(_owner, kind, record, before, after, row):
    home = _owner.RUN_REF + "/recovery/s1/"
    if kind == "prepare":
        raw = _owner._json_bytes(record)
        digest = _owner.codec.raw_digest(raw)
        return [(home + "claim.json", None, _owner._json_bytes({"schema_version": _owner.SCHEMA, "record_digest": digest,
                    "retained_calls": 12, "maximum_selector_dispatches": 1})),
                (home + "record.json", None, raw),
                (_owner.RUN_REF + "/run.json", before, after),
                (home + "committed.json", None, _owner._json_bytes({"record_digest": digest,
                    "transition_digest": record["transition"]["transition_digest"],
                    "prepared_run_digest": _owner.codec.raw_digest(after)}))]
    if kind == "reservation":
        reference = _owner.codec.strict_json_loads(before)[_owner.REFERENCE]
        intent = {"schema_version": _owner.SCHEMA + ".selector-intent", "record_digest": reference["record_digest"],
                  "anchor_identity": record["anchor_identity"], "retained_calls": 12,
                  "request_identity": row["request_identity"], "next_global_call": 13}
        return [(home + "intent.json", None, _owner._json_bytes(intent)), (_owner.RUN_REF + "/run.json", before, after),
                (home + "reservation-committed.json", None, _owner._json_bytes({"parent_run_digest": _owner.codec.raw_digest(after),
                    "reservation_id": row["reservation_id"], "record_digest": reference["record_digest"]}))]
    return [(_owner.RUN_REF + "/run.json", before, after),
            (home + "unknown-committed.json", None, _owner._json_bytes({"parent_run_digest": _owner.codec.raw_digest(after), "released": 0}))]


def _transaction_value(_owner, kind, record, before, after, row):
    body = {"schema_version": _owner.TRANSACTION_SCHEMA, "kind": kind, "nonce": _owner.uuid.uuid4().hex,
            "anchor_identity": record["anchor_identity"], "record": _owner.deepcopy(record),
            "before": _owner.image(before), "after": _owner.image(after), "row": _owner.deepcopy(row)}
    body["transaction_digest"] = _owner.codec.canonical_digest(body)
    return body


def _validate_transaction(_owner, root, kind, anchor, value):
    """Reconstruct exact operations; a self-reported digest is never authority."""
    home = _owner.RUN_REF + "/recovery/s1/"
    _owner.require(type(value) is dict, "transaction_object_required")
    fields = {"schema_version", "kind", "nonce", "anchor_identity", "record", "before", "after", "row", "transaction_digest"}
    _owner.require(set(value) == fields and value["schema_version"] == _owner.TRANSACTION_SCHEMA and value["kind"] == kind
            and _owner.re.fullmatch("[0-9a-f]{32}", value["nonce"]) is not None
            and _owner.same(value["anchor_identity"], _owner._anchor_identity())
            and value["transaction_digest"] == _owner.codec.canonical_digest({k: v for k, v in value.items() if k != "transaction_digest"}),
            "transaction_identity_changed")
    record = value["record"]
    record_fields = {"schema_version", "run_id", "run_ref", "anchor_identity", "previous_run", "model_execution_preimage",
                     "transition", "history", "selector_transport_policy", "retained_calls", "maximum_selector_dispatches", "released"}
    # The original images/anchor and transition must still be the exact retained
    # source. validate_transition performs committed-source closure before apply.
    _owner.require(type(record) is dict and set(record) == record_fields
            and record["schema_version"] == _owner.SCHEMA and record["run_ref"] == _owner.RUN_REF and record["run_id"] == "m4"
            and _owner._integer(record["retained_calls"], 12) and _owner._integer(record["maximum_selector_dispatches"], 1)
            and _owner._integer(record["released"], 0) and record["selector_transport_policy"] == _owner._POLICY
            and _owner.same(record["anchor_identity"], value["anchor_identity"])
            and record["previous_run"]["raw_digest"] == _owner.ORIGINAL_RUN_DIGEST
            and _owner.same(_owner.codec.strict_json_loads(_owner.image_bytes(record["previous_run"])), anchor["original_state"])
            and record["model_execution_preimage"]["raw_digest"] == anchor["manifest"]["files"][_owner.RUN_REF + "/model-execution.json"],
            "transaction_original_source_changed")
    _owner.image_bytes(record["model_execution_preimage"])
    before_raw, after_raw = _owner.image_bytes(value["before"]), _owner.image_bytes(value["after"])
    before, after = _owner.codec.strict_json_loads(before_raw), _owner.codec.strict_json_loads(after_raw)
    digest = _owner.codec.raw_digest(_owner._json_bytes(record))
    reference_value = {"schema_version": _owner.SCHEMA, "record_ref": home + "record.json",
                       "record_digest": digest, "artifact_root": str(root)}
    if kind == "prepare":
        _owner.require(value["row"] is None and before_raw == _owner.image_bytes(record["previous_run"])
                and after_raw == _owner._json_bytes(_owner._prepared_state(before, record, reference_value)), "transaction_prepare_postimage_changed")
    else:
        _owner.require(_owner.same(before.get(_owner.REFERENCE), reference_value) and _owner.same(before.get("b_route_execution_transition"), record["transition"]),
                "transaction_parent_identity_changed")
        expected = _owner.deepcopy(before)
        ledger = expected["capability_selection"]
        if kind == "reservation":
            row = value["row"]
            _owner.require(_owner._integer(ledger["total_invocations"], 12) and len(ledger["calls"]) == 12
                    and _owner._integer(row["number"], 13) and row["reservation_id"] == "m4:dispatch:13"
                    and row["phase"] == "selection" and row["candidate"] is None
                    and row["run_id"] == "m4" and row["status"] == "reserved" and "outcome" not in row
                    and row["capability_id"] == ledger["current"]["capability_id"] and row["lineage"] is None
                    and _owner._integer(row["generation"], 1) and _owner._integer(row["execution"], 1), "transaction_parent_row_changed")
            ledger["calls"].append(_owner.deepcopy(row))
            ledger["total_invocations"] = 13
        else:
            _owner.require(value["row"] is None and _owner._integer(ledger["total_invocations"], 13) and len(ledger["calls"]) == 13
                    and ledger["calls"][12].get("outcome") is None, "transaction_unknown_requires_unsettled_row")
            ledger["calls"][12]["outcome"] = {"status": "unknown", "error_type": "metadata_reconcile_dispatch_uncertain"}
            ledger["terminal"] = True
            expected.update(phase="selection-blocked", selection_status="blocked",
                            selection_block_reason="selector_metadata_reconcile_dispatch_uncertain")
        _owner.require(after_raw == _owner._json_bytes(expected), "transaction_parent_postimage_changed")
    _owner._current_projection(anchor, after)
    operations = _owner._transaction_operations(kind, record, before_raw, after_raw, value["row"])
    return value, operations
