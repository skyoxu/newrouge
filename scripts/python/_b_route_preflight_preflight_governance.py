"""Preflight governance."""

from __future__ import annotations

def _governance(_owner, observations, candidate, documents):
    current = {source: observations.read(source, optional=True) for source in _owner.GOVERNANCE}
    discovered = observations.scan("docs/planning/b-route")
    traces = [source for source in discovered if _owner.records._managed_candidate(source)]
    for source in traces:
        observations.read(source)
    task_trace = any(type(row) is dict and any("b_route" in key or key in ("plan_refs", "binding_refs")
                     for key in row) for docs in documents.values()
                     for row in (docs["master"]["tasks"] if type(docs) is dict else docs))
    adr = observations.read(_owner.ADR, optional=True)
    authority_body = "\n".join(line for _, line in _owner.inventory.markdown_status_lines(
        adr.decode("utf-8", errors="strict"))) if adr is not None else ""
    statuses = []
    for line in authority_body.splitlines():
        declaration = _owner.re.match(r"^\s*(?:[-*]\s+)?(?:\*\*)?(?:status|状态)(?:\*\*)?\s*[:：]\s*(.+?)\s*$", line, _owner.re.I)
        if declaration:
            statuses.append(declaration[1].strip("* ").casefold())
    explicit = set(statuses) == {"accepted"} and all(fragment in authority_body for fragment in
        ("本文不冻结 A、不切换默认 B、不退出 A", "迁移启用前沿显式原入口执行当前 A"))
    diagnostics = []
    if not traces and not task_trace and all(raw is None for raw in current.values()) and explicit:
        state = "explicitly_not_enabled"
    elif any(raw is None for raw in current.values()):
        state = "unknown_or_damaged"
        for source, raw in current.items():
            if raw is None:
                diagnostics.append(_owner.codec.Diagnostic(_owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
                    _owner.codec.Stage.BUNDLE, expected={"path": source, "value": "governance required after traces"},
                    actual=None, resume_ref=source).to_dict())
    else:
        state = "structure_valid_publication_unverified"
        for source in traces:
            result = _owner.records.validate_record(observations.read(source), path=source)
            if not result.ok:
                diagnostics.append(result.diagnostic.to_dict())
                state = "unknown_or_damaged"
    if not explicit and not traces and not task_trace:
        state = "unknown_or_damaged"
        diagnostics.append(_owner.codec.Diagnostic(_owner.codec.ReasonCode.IDENTITY_UNPROVABLE, _owner.codec.Stage.BUNDLE,
            expected="explicit not-enabled authority", actual="authority unavailable", resume_ref=_owner.ADR).to_dict())
    if state == "unknown_or_damaged":
        for source in traces:
            check = _owner.records.validate_record(observations.read(source), path=source)
            if not check.ok:
                diagnostics.append(check.diagnostic.to_dict())
    if state == "structure_valid_publication_unverified":
        originals = {source: observations.read(source) for source in traces}
        _owner._references(observations, originals)
        closure = {source: raw for source, raw in observations.values.items() if raw is not None}
        checked = _owner.records.validate_bundle(closure, root=None, task_join=_owner.records.TaskJoinContext(**documents))
        if not checked.ok:
            state = "unknown_or_damaged"
            diagnostics.append(checked.diagnostic.to_dict())
    origin_path = _owner.GOVERNANCE[2]
    if current[origin_path] is not None and origin_path in candidate:
        old, new = _owner.codec.strict_json_loads(current[origin_path]), _owner.codec.strict_json_loads(candidate[origin_path])
        for original in old.get("tasks", []):
            after = next((row for row in new.get("tasks", []) if row.get("task_id") == original["task_id"]), None)
            for field in ("source_refs", "plan_refs", "binding_refs"):
                if after is None or not set(_owner.codec.canonical_digest(item) for item in original[field]) <= set(
                        _owner.codec.canonical_digest(item) for item in after[field]):
                    diagnostics.append(_owner.codec.Diagnostic(_owner.codec.ReasonCode.MAPPING_MISMATCH, _owner.codec.Stage.BUNDLE,
                        str(original["task_id"]), {"value": "retained B membership", "field": field},
                        after, origin_path).to_dict())
    return {"state": state, "authority_ref": _owner.ADR if explicit else None,
            "governance_traces": traces, "committed_verified": False, "activation_authorized": False}, diagnostics
