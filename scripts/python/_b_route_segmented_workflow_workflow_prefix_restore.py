"""Segmented workflow workflow prefix restore."""

from __future__ import annotations


def _restore_segmented_workflow_prefix(_owner, root, run_dir, plan, results, session):
    snapshot = session.snapshot()
    _owner._require(snapshot.get("blocked") is None, "journal.blocked")
    completed = snapshot.get("completed")
    _owner._require(type(completed) is list and len(completed) <= len(plan["nodes"]), "journal.completed_prefix")
    for node, previous in zip(plan["nodes"], completed):
        _owner._require(previous["node_id"] == node["node_id"], "journal.prefix_order")
        result = previous.get("verified_result")
        if type(result) is _owner.VerifiedResult and result in _owner._ISSUED:
            _owner.validate_verified_result(plan, node, previous["reservation"], result)
        else:
            result = _owner.replay_verified_result(root, plan, node, previous["reservation"], previous["result"])
        _owner._fresh_turn(root, run_dir, plan, results, result["binding"])
        results[node["node_id"]] = result
    return completed
