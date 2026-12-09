"""Segmented journal native history."""

from __future__ import annotations

from pathlib import Path
import _b_route_segmented_journal_native_history_scan as _native_history_scan


def inspect_native_history(_owner, root, run_dir, state):
    """Original journal/claim to native-row linkage, not qualification.

    Runtime funding may call this pure reader without core/session recursion.
    A pending original transaction may be before or after its native write; it is
    reported as an encumbrance and never dispatch permission or a refunded slot.
    """
    root, run = Path(root).resolve(), Path(run_dir).resolve()
    _owner.require(_owner._same(_owner._read(root, run / "run.json"), state), "native_history_not_live_state")
    store = _owner.recovery.store_root(root, state)
    _owner.require(store == root / "logs/ci/mvg-recovery", "native_history_original_registry")
    directory = store / "activity/segmented-journals"
    calls = state["capability_selection"]["calls"]
    owned, pending, pending_views = _native_history_scan._observe_native_journal_files(_owner, root, run, directory, state)
    reservations = {}
    completed, pending_completed, completions = {}, {}, []
    for path, journal in owned:
        metadata = journal["result"]
        if metadata["verb"] not in {"reserve", "complete"}:
            continue
        targets = [e for e in journal["entries"] if e["path"] == _owner._relative(root, run / "run.json")]
        _owner.require(len(targets) == 1, "native_history_missing_ledger_target")
        after = targets[0]["payload"]["capability_selection"]["calls"]
        if metadata["verb"] == "reserve":
            _owner.require(bool(after), "native_history_empty_reservation")
            row = after[-1]
            number = row["number"]
            _owner.require(type(number) is int and number == len(after)
                    and row["request_identity"]["node_id"] == metadata["node_id"]
                    and row["request_identity"]["plan_digest"] == metadata["plan_digest"], "native_history_reservation_binding")
            _owner.require(number not in reservations, "duplicate_native_reserve_journal")
            claims = [e for e in journal["entries"] if Path(e["path"]).name == "claim.json"]
            _owner.require(len(claims) == 1 and _owner._same(claims[0]["payload"]["reservation"], row), "native_history_permanent_claim_target")
            _owner.require(claims[0]["payload"].get("native_after_digest") == targets[0]["after_sha256"]
                    and claims[0]["payload"].get("journal_ref") == _owner._relative(root, path), "native_history_claim_after")
            if journal["status"] == "complete" or len(calls) >= number:
                _owner.require(_owner.file_sha(_owner._safe(root, root / claims[0]["path"])) == claims[0]["after_sha256"],
                        "native_history_claim_removed_or_changed")
            if journal["status"] == "complete":
                _owner.require(len(calls) >= number, "native_history_paid_prefix_rollback")
            reservations[number] = {"row": row, "journal_ref": _owner._relative(root, path), "status": journal["status"],
                                    "claim_ref": claims[0]["path"], "claim_raw_digest": claims[0]["after_sha256"],
                                    "run_after_digest": targets[0]["after_sha256"]}
        else:
            matches = [row for row in after if row["request_identity"]["node_id"] == metadata["node_id"]]
            _owner.require(len(matches) == 1 and matches[0].get("outcome", {}).get("status") == "completed", "native_history_completed_binding")
            destination = completed if journal["status"] == "complete" else pending_completed
            _owner.require(matches[0]["number"] not in destination, "duplicate_native_complete_journal")
            destination[matches[0]["number"]] = matches[0]
            claims = [e for e in journal["entries"] if Path(e["path"]).name == "complete-claim.json"]
            _owner.require(len(claims) == 1 and claims[0]["payload"].get("native_after_digest") == targets[0]["after_sha256"]
                    and claims[0]["payload"].get("journal_ref") == _owner._relative(root, path)
                    and claims[0]["payload"].get("reservation_id") == matches[0]["reservation_id"]
                    and claims[0]["payload"].get("result_digest") == matches[0]["outcome"]["segmented_result_digest"],
                    "native_history_complete_claim_binding")
            if journal["status"] == "complete":
                _owner.require(_owner.file_sha(_owner._safe(root, root / claims[0]["path"])) == claims[0]["after_sha256"],
                        "native_history_complete_claim_changed")
            completions.append({"journal_ref": _owner._relative(root, path), "status": journal["status"],
                "claim_ref": claims[0]["path"], "claim_raw_digest": claims[0]["after_sha256"],
                "run_after_digest": targets[0]["after_sha256"], "reservation_id": matches[0]["reservation_id"]})
    for number, actual in enumerate(calls, 1):
        _owner.require(number in reservations and actual["number"] == number, "unclaimed_native_row")
        expected = completed.get(number, reservations[number]["row"])
        _owner.require(_owner._same(actual, expected) or number in pending_completed and _owner._same(actual, pending_completed[number]),
                "native_history_row_or_outcome_rollback")
    return {"native_reserved_calls": len(calls), "charged_or_pending_calls": max([len(calls), *reservations.keys()]),
            "reservations": [_owner.deepcopy(reservations[n]) for n in sorted(reservations)],
            "completions": completions, "pending_native_views": pending_views,
            "pending_publications": pending, "released": 0, "native_qualified": False}


def inspect_reservation_metadata(_owner, root, run_dir, *, plan, node, reservation):
    """Pure paid-row linkage for the runtime gate; never result replay/dispatch.

    The runtime still owns actual birth/current source/epoch/index qualification.
    A reserved/unknown row is an encumbrance, not a completed model result.
    """
    root, run = Path(root).resolve(), Path(run_dir).resolve()
    _owner.require(type(node) is dict and type(node.get("ordinal")) is int
            and 0 <= node["ordinal"] < len(plan["nodes"])
            and _owner._same(plan["nodes"][node["ordinal"]], node), "paid_node_not_exact_plan")
    _owner.require(type(reservation) is dict, "paid_reservation_object_required")
    state_path = _owner._safe(root, run / "run.json")
    initial_state_raw = state_path.read_bytes()
    original_state = _owner.codec.strict_json_loads(initial_state_raw)
    aux_path = _owner._safe(root, run / "q/state.json")
    claim_path = _owner._safe(root, run / "q" / ("n" + str(node["ordinal"])) / "claim.json")
    head_path = _owner._safe(root, _owner.recovery.store_root(root, original_state) / "activity/segmented-active.json")
    paths = (state_path, aux_path, claim_path, head_path)
    pins = {path: path.read_bytes() for path in paths}
    _owner.require(pins[state_path] == initial_state_raw, "paid_original_store_changed_during_read")
    state, auxiliary, claim, head = (_owner.codec.strict_json_loads(pins[path]) for path in paths)
    _owner.require(state["run_id"] == plan["run_id"], "paid_original_run_identity")
    history = _owner.inspect_native_history(root, run, state)
    _owner.require(not history["pending_publications"], "paid_publication_not_closed")
    records = [row for row in history["reservations"] if row["row"].get("reservation_id") == reservation.get("reservation_id")]
    _owner.require(len(records) == 1 and records[0]["status"] == "complete"
            and _owner._same(records[0]["row"], reservation), "paid_original_reservation_required")
    record = records[0]
    claim_ref = {"path": _owner._relative(root, claim_path), "schema_version": _owner.CLAIM, "raw_digest": _owner.codec.raw_digest(pins[claim_path])}
    _owner.require(record["claim_ref"] == claim_ref["path"] and record["claim_raw_digest"] == claim_ref["raw_digest"]
            and claim.get("schema_version") == _owner.CLAIM and claim.get("protocol") == plan["protocol"]
            and claim.get("plan_digest") == plan["plan_digest"] and _owner._same(claim["node"], node)
            and _owner._same(claim["reservation"], reservation), "paid_permanent_claim_binding")
    _owner.require(auxiliary.get("schema_version") == _owner.SCHEMA and auxiliary.get("protocol") == plan["protocol"]
            and auxiliary.get("plan_digest") == plan["plan_digest"] and auxiliary.get("run_id") == plan["run_id"],
            "paid_original_auxiliary_identity")
    entry = auxiliary["nodes"].get(node["node_id"])
    _owner.require(type(entry) is dict and entry.get("status") in {"unknown", "completed"}
            and entry.get("claim_ref") == claim_ref["path"] and _owner._same(entry.get("reservation"), reservation),
            "paid_original_auxiliary_reservation")
    rows = [row for row in state["capability_selection"]["calls"] if row.get("reservation_id") == reservation.get("reservation_id")]
    _owner.require(len(rows) == 1, "paid_actual_native_row_required")
    if entry["status"] == "completed":
        _owner.require(rows[0].get("outcome", {}).get("status") == "completed"
                and rows[0]["outcome"].get("segmented_result_digest") == entry.get("result_digest"),
                "paid_completed_auxiliary_not_native_outcome")
    else:
        _owner.require("outcome" not in rows[0], "paid_unknown_auxiliary_not_closed_outcome")
    _owner.require(head.get("schema_version") == _owner.HEAD and head.get("status") in {"active", "settled"}, "paid_actual_head_shape")
    workspace = str(_owner._safe(root, claim_path.parent / "m"))
    _owner.require(reservation.get("workspace") == workspace and reservation.get("phase") == node["phase"]
            and reservation.get("request_identity", {}).get("node_id") == node["node_id"], "paid_original_workspace_node")
    _owner.require(all(_owner._safe(root, path).read_bytes() == raw for path, raw in pins.items()), "paid_metadata_changed_during_read")
    return {"run_ref": _owner._relative(root, state_path), "run_raw_digest": _owner.codec.raw_digest(pins[state_path]),
        "original_reservation": _owner.deepcopy(record["row"]), "actual_row": _owner.deepcopy(rows[0]), "claim_ref": claim_ref,
        "claim": _owner.deepcopy(claim), "aux_ref": {"path": _owner._relative(root, aux_path), "schema_version": _owner.SCHEMA,
            "raw_digest": _owner.codec.raw_digest(pins[aux_path])}, "aux_node": _owner.deepcopy(entry), "workspace": workspace,
        "head_ref": {"path": _owner._relative(root, head_path), "schema_version": _owner.HEAD, "raw_digest": _owner.codec.raw_digest(pins[head_path])},
        "head": _owner.deepcopy(head), "history": history}
