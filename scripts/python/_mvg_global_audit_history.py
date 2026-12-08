"""Track and validate selected-chain reopen history."""


def _overlaps(m, proposal, projection):
    groups = {}
    for flow in m._flows(proposal, projection):
        for key in flow.get("requirement_ids", []):
            groups.setdefault(("requirement", key), set()).add(flow["id"])
        for handoff in flow.get("handoffs", []):
            if handoff.get("contract_ref"):
                groups.setdefault(("contract", handoff["contract_ref"]), set()).add(flow["id"])
    return [{"kind": kind, "reference": ref, "flow_ids": sorted(ids), "classification": "ordinary_overlap"}
            for (kind, ref), ids in sorted(groups.items()) if len(ids) > 1]


def reopen_context(m, state, scope, attempt):
    ledger = state.get("capability_selection", {})
    attempt = ledger.get("generation", 1) if attempt is None else attempt
    contexts = state.get("reopen_contexts", {})
    if type(attempt) is not int or attempt < 1 or not isinstance(contexts, dict):
        raise ValueError("reopen_context_shape_invalid")
    context = contexts.get(str(attempt))
    if context is not None:
        if not m.valid_context(context) or context["generation"] != attempt:
            raise ValueError("reopen_context_shape_invalid")
        if scope["capability_id"] not in context["replacement_order"]:
            return None
        result = m.deepcopy(context)
        index = ledger["order"].index(scope["capability_id"])
        result["resolution_required_conflict_ids"] = [issue["id"] for issue in result["conflicts"]
            if result["resolution_boundaries"][issue["id"]] <= index]
        return result
    if attempt > 1:
        raise ValueError("reopen_context_missing")
    return None


def valid_context(m, context, *, projected):
    if (not isinstance(context, dict) or type(context.get("generation")) is not int or context["generation"] < 2
            or not isinstance(context.get("plan"), dict) or not m._nonempty(context["plan"].get("path"))
            or not m._nonempty(context["plan"].get("sha256")) or not isinstance(context.get("conflicts"), list)
            or any(not isinstance(issue, dict) or not m._nonempty(issue.get("id")) for issue in context["conflicts"])
            or not isinstance(context.get("replacement_order"), list)
            or any(not m._nonempty(cid) for cid in context["replacement_order"])
            or not isinstance(context.get("resolution_boundaries"), dict)):
        return False
    ids = [issue["id"] for issue in context["conflicts"]]
    if (len(set(ids)) != len(ids) or set(context["resolution_boundaries"]) != set(ids)
            or any(type(index) is not int or index < 0 for index in context["resolution_boundaries"].values())):
        return False
    required = context.get("resolution_required_conflict_ids")
    return not projected or (isinstance(required, list) and all(isinstance(cid, str) for cid in required)
        and len(set(required)) == len(required) and set(required) <= set(ids))


def record_generation(m, state, index):
    ledger = state.get("capability_selection")
    if not isinstance(ledger, dict):
        return 1
    selected = ledger.get("selected", [])
    if index < len(selected):
        step = selected[index]
        if step.get("kind") == "adoption":
            return step.get("generation", 1)
        return step["admissions"][step["selected_candidate"]].get("generation", 1)
    return ledger.get("generation", 1)


def verify_reopen_history(m, root, run_dir, state, *, check_originals):
    """Bind generations, immutable authority and the nonrefundable call prefix."""
    ledger = state["capability_selection"]
    histories = state.get("reopen_history", [])
    contexts = state.get("reopen_contexts", {})
    if (not isinstance(contexts, dict) or not isinstance(histories, list)
            or type(ledger.get("generation", 1)) is not int
            or any(not isinstance(entry, dict) for entry in histories)
            or len(histories) != ledger.get("generation", 1) - 1
            or set(contexts) != {str(number) for number in range(2, ledger.get("generation", 1) + 1)}):
        raise ValueError("reopen_generation_history_changed")
    inherited, boundaries = {}, {}
    for number, entry in enumerate(histories, 2):
        archive = m.load_json(m._artifact(run_dir, entry["path"], entry["sha256"]), {})
        plan = m.load_json(m._artifact(run_dir, entry["plan"]["path"], entry["plan"]["sha256"]), {})
        prior = archive["prior_state"]
        calls = prior["capability_selection"].get("calls", [])
        if (entry.get("generation") != number or plan.get("next_generation") != number
                or prior["capability_selection"].get("generation", 1) != number - 1
                or archive.get("plan") != entry["plan"] or plan.get("run_id") != state["run_id"]
                or plan.get("binding") != m.chain_identity(run_dir, prior)
                or m.canonical_sha(archive.get("proposal")) != plan["binding"]["proposal_sha256"]
                or ledger.get("calls", [])[:len(calls)] != calls):
            raise ValueError("reopen_historical_binding_changed")
        from _mvg_capability_selection import verified_prefix, verify_published_chain
        verified = verified_prefix(root, run_dir, prior, verify_history=False, recover_counters=False,
                                    check_originals=False)
        if len(verified[2]) == len(verified[0]):
            verify_published_chain(root, run_dir, prior, verified=verified, proposal=archive["proposal"],
                                   check_originals=False)
        historical_audit = m.verified_audit(root, run_dir, prior, prefix=verified)
        if archive.get("audit") != prior.get("global_audit") or historical_audit.get("hard_conflicts") != plan["conflicts"]:
            raise ValueError("reopen_historical_audit_changed")
        for issue in plan["conflicts"]:
            if issue["id"] in inherited and inherited[issue["id"]] != issue:
                raise ValueError("reopen_historical_conflict_changed")
            for ref in issue["source_refs"]:
                m._source(run_dir, ref, prior)
            inherited[issue["id"]] = issue
        boundaries.update(plan["conflict_resolution_boundaries"])
        if contexts[str(number)] != {"generation": number, "plan": entry["plan"],
                "conflicts": list(inherited.values()), "replacement_order": plan["replacement_order"],
                "resolution_boundaries": boundaries}:
            raise ValueError("reopen_historical_context_changed")


def historical_states(m, run_dir, state):
    return [m.load_json(m._artifact(run_dir, entry["path"], entry["sha256"]), {})["prior_state"]
            for entry in state.get("reopen_history", [])]


def reopen_review_errors(m, context, review):
    if not m.valid_context(context, projected=True) or not isinstance(review, dict):
        return ["reopen_context_shape_invalid"]
    rows = review.get("reopen_reviews")
    expected = set(context["resolution_required_conflict_ids"])
    if (not isinstance(rows, list) or len(rows) != len(expected)
            or any(not isinstance(row, dict) for row in rows)
            or any(not m._nonempty(row.get("conflict_id")) for row in rows)
            or {row.get("conflict_id") for row in rows} != expected):
        return ["reopen_conflict_resolution_accounting_invalid"]
    return ["reopen_conflict_unresolved:" + str(row.get("conflict_id")) for row in rows
            if row.get("plan_sha256") != context["plan"]["sha256"] or row.get("verdict") != "resolved"
            or not m._nonempty(row.get("rationale"))]


def _reopen_resolutions(m, run_dir, state):
    resolved, unresolved = [], []
    selected = state["capability_selection"]["selected"]
    order = state["capability_selection"]["order"]
    for entry in state.get("reopen_history", []):
        plan = m.load_json(m._artifact(run_dir, entry["plan"]["path"], entry["plan"]["sha256"]), {})
        checks = []
        for cid in plan["replacement_order"]:
            index = order.index(cid)
            if index >= len(selected):
                checks.append({"capability_id": cid, "reason": "replacement_not_selected"})
                continue
            step = selected[index]
            if (step.get("kind") == "adoption"
                    or not isinstance(step.get("record", {}).get("proof"), dict)
                    or "review" not in step["record"]["proof"]):
                checks.append({"capability_id": cid, "reason": "replacement_resolution_missing"})
                continue
            bound = step["record"]["proof"]
            context = bound.get("reopen_context")
            required = {issue["id"] for issue in plan["conflicts"]
                        if plan["conflict_resolution_boundaries"][issue["id"]] <= index}
            if (not m.valid_context(context, projected=True) or context.get("generation", 0) < entry["generation"]
                    or not required <= set(context.get("resolution_required_conflict_ids", []))
                    or m.reopen_review_errors(context, bound["review"])):
                checks.append({"capability_id": cid, "reason": "replacement_resolution_missing"})
        row = {"plan": entry["plan"], "conflict_ids": [issue["id"] for issue in plan["conflicts"]],
               "replacement_checkpoints": [step["checkpoint"] for step in selected[plan["earliest_order_index"]:]]}
        if checks:
            unresolved.append({**row, "gaps": checks})
        else:
            resolved.append(row)
    return resolved, unresolved
