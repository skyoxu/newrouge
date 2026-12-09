"""Governed impact closure proof revalidation."""

from __future__ import annotations

from typing import Any


def revalidate_impact_proof(
    _owner, root: Any, proof_or_path: Any, *, manifest_paths: list[str] | None, operation: str,
    report_path: str | None, events_log_path: str | None,
) -> dict[str, Any]:
    """Revalidate a sealed impact proof per partition; reuse it or recompute invalidated/joined partitions."""
    started = _owner.time.monotonic()
    root_path = None
    report = events = None
    try:
        root_path = _owner._validate_root(root)
        operation = _owner._validate_operation(operation)
        report, events = _owner._validate_outputs(root_path, report_path, events_log_path)
        proof = _owner._load_proof(root_path, proof_or_path)
        _owner._validate_proof(proof)
        requested = proof["manifest_paths_filter"] if manifest_paths is None else manifest_paths
        manifests, plans = _owner._validate_lists(root_path, requested, proof["plan_ids_filter"])
        graph = _owner._build(root_path, manifests, plans or None)
        covered = list(proof["covered_partitions"])
        prior = sorted({i["locator"] for i in proof["input_identities"] if i["normalization_mode"] in _owner.FILE_MODES})
        live_digests = _owner._partition_digests(_owner._identities(graph, root_path, set(covered), prior), covered)
        changed = {key for key in covered if live_digests.get(key) != proof["partition_digests"].get(key)}
        if manifests != proof["manifest_paths_filter"]:
            changed.add(_owner.FILTER_PARTITION)
        parsed = [_owner._parse_root(root_path, {"kind": r["kind"], "id": r["id"]}) for r in proof["change_roots"]]
        proof_keys = _owner._proof_keys(proof)
        unknown_entities = {u.get("entity") for u in proof["unknown_items"] if type(u) is dict}
        for item in parsed:
            display = f"{item['kind']}:{item['id']}"
            keys, unresolved = _owner._resolve_root(graph, root_path, item)
            if (unresolved is None) == (display in unknown_entities):
                changed.add("governance")
            proof_keys.discard(display)
            proof_keys |= set(keys)
        joined: set[str] = set()
        for key in sorted(proof_keys):
            rec = graph.nodes.get(key)
            if rec is None:
                changed.add("governance")
                continue
            joined |= {p for p in rec["partitions"] if p not in covered}
        invalidated = sorted(changed | joined)
        if not invalidated:
            payload = _owner.copy.deepcopy(proof)
            payload.update(status="valid_reused", operation=operation, reused=True, invalidated_partitions=[],
                           recomputed_partitions=[], reused_partitions=sorted(covered), diagnostics=[],
                           report_path=None, reason_code=_owner.codec.ReasonCode.OK.value)
            payload.pop("previous_impact_proof_id", None)
        else:
            unknown = [key for key in invalidated
                       if not key.startswith(_owner.KNOWN_PARTITION_PREFIXES) and key != _owner.FILTER_PARTITION]
            payload = _owner._compute(graph, root_path, parsed, plan_ids=plans, manifest_paths=manifests, operation=operation,
                               extra_expansions=[("unknown_partition_relevance", key) for key in unknown])
            payload.update(
                status="recomputed",
                reused=False,
                invalidated_partitions=invalidated,
                recomputed_partitions=sorted(set(invalidated) & set(payload["covered_partitions"])) or invalidated,
                reused_partitions=sorted(set(covered) - set(invalidated)),
                previous_impact_proof_id=proof["impact_proof_id"],
            )
        return _owner._finish(root_path, payload, report, events, started)
    except _owner.codec.CodecError as err:
        payload = _owner._blocked(err.diagnostic.to_dict(), operation, started)
    except (ValueError, OSError) as exc:
        payload = _owner._blocked(_owner._io_diag(exc), operation, started)
    return _owner._finish_blocked(root_path, payload, events, started)
