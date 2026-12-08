"""Segmented workflow turn identity."""

from __future__ import annotations


def _turn(_owner, binding):
    evidence = binding["receipt"].get("model_identity_evidence")
    _owner._require(type(evidence) is list and len(evidence) == 1, "execution.turn_evidence")
    value = evidence[0]
    _owner._require(type(value.get("thread_id")) is str and value["thread_id"]
             and type(value.get("turn_id")) is str and value["turn_id"], "execution.unknown_thread_or_turn")
    return value["thread_id"], value["turn_id"]


def _fresh_turn(_owner, root, run_dir, plan, results, binding):
    import _b_route_segmented_runtime as runtime
    # The upstream set comes from actual qualified 3A receipts, never an argument
    # that a caller can replace by an empty list to waive independence.
    upstream = runtime.excluded_turns(root, run_dir, plan)
    _owner._require(type(upstream) is list and upstream, "execution.upstream_turn_identity_unavailable")
    threads, turns = set(), set()
    for row in upstream:
        _owner._keys(row, "thread_id turn_id", "execution.upstream_turn")
        _owner._require(type(row["thread_id"]) is str and row["thread_id"] and type(row["turn_id"]) is str and row["turn_id"], "execution.upstream_unknown")
        threads.add(row["thread_id"])
        turns.add(row["turn_id"])
    for result in results.values():
        thread, turn = _owner._turn(result["binding"])
        threads.add(thread)
        turns.add(turn)
    thread, turn = _owner._turn(binding)
    _owner._require(thread not in threads and turn not in turns, "execution.reused_thread_or_turn")


def validate_result_independence(_owner, root, run_dir, plan, completed_prefix, result):
    _owner._require(type(result) is _owner.VerifiedResult and result in _owner._ISSUED, "execution.genuine_result_required")
    previous = _owner.verify_completed_prefix(root, plan, completed_prefix)
    node = next((n for n in plan["nodes"] if n["node_id"] == result["node_id"]), None)
    _owner._require(node is not None and len(previous) == node["ordinal"], "execution.independent_prefix_identity")
    _owner.validate_verified_result(plan, node, result["reservation"], result)
    _owner._fresh_turn(root, run_dir, plan, previous, result["binding"])
