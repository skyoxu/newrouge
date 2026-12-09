"""Scope runner run preflight."""

from __future__ import annotations


def _validate_run_options(_owner, state) -> bool:
    if state.timeout_sec < 1:
        state.receipt["reason_code"] = "invalid_argument"
        state.receipt["reason"] = "timeout-sec must be positive"
        return False

    if state.events_log is not None:
        try:
            ev_text = str(state.events_log).strip()
            if not ev_text:
                raise ValueError("--events-log cannot be empty")
            ev_path, ev_rel = _owner._normalize_repo_rel(state.root, ev_text, allow_logs=True)
            if not ev_rel.startswith("logs/"):
                raise ValueError(f"--events-log must reside under logs/: {ev_rel}")
            if not ev_rel.lower().endswith(".jsonl"):
                raise ValueError(f"--events-log must use .jsonl suffix: {ev_rel}")
            if _owner.os.path.lexists(ev_path):
                _owner.inventory.no_reparse(ev_path)
                if ev_path.is_dir():
                    raise ValueError(f"--events-log cannot be a directory: {ev_rel}")
            state.events_path = ev_path
            state.receipt["events_log_path"] = ev_rel
        except ValueError as exc:
            state.receipt["reason_code"] = "unsafe_path"
            state.receipt["reason"] = str(exc)
            state.receipt["diagnostics"].append({"reason_code": "unsafe_path", "message": str(exc)})
            return False

    if state.reuse_build_from is not None and not str(state.reuse_build_from).strip():
        state.receipt["reason_code"] = "unsafe_path"
        state.receipt["reason"] = "--reuse-build-from cannot be empty"
        state.receipt["diagnostics"].append({"reason_code": "unsafe_path", "message": "--reuse-build-from cannot be empty"})
        return False
    return True


def _read_scope_contract(_owner, state) -> bool:
    try:
        state.scope_path, state.scope_rel = _owner._normalize_repo_rel(state.root, state.verification_scope_arg, allow_logs=True)
    except ValueError as exc:
        state.receipt["reason_code"] = "unsafe_path"
        state.receipt["reason"] = str(exc)
        state.receipt["diagnostics"].append({"reason_code": "unsafe_path", "message": str(exc)})
        return False

    val = _owner._validate_runner_scope_contract(state.root, state.scope_rel)
    if not val.get("ok"):
        state.receipt["reason_code"] = str(val.get("reason_code") or "schema_validation_failed")
        state.receipt["diagnostics"] = list(val.get("diagnostics") or [])
        state.receipt["reason"] = f"Invalid VerificationScope ({state.receipt['reason_code']})"
        return False

    state.scope_doc = _owner.codec.strict_json_loads(state.scope_path.read_bytes())
    state.receipt["scope_id"] = state.scope_doc["scope_id"]
    state.receipt["input_set_digest"] = state.scope_doc["input_set_digest"]
    return True


def _record_manual_and_future_obligations(_owner, state):
    manual_list = []
    seen_manual_ids: set[str] = set()
    for m in (state.scope_doc.get("execution_plan") or {}).get("manual_obligations") or []:
        mid = m.get("manual_id") or m.get("obligation_id")
        if isinstance(mid, str) and mid:
            seen_manual_ids.add(mid)
        manual_list.append({
            **m,
            "evidence_level": "manual",
            "status": "manual_pending",
            "verified_by_runner": False,
        })
    for o in state.scope_doc.get("obligations") or []:
        if not isinstance(o, dict) or o.get("tier") not in {"existing_required", "current_new"}:
            continue
        oid = o.get("obligation_id")
        if not isinstance(oid, str) or oid in seen_manual_ids:
            continue
        if (
            o.get("status") == "manual_required"
            or o.get("evidence_level") == "manual"
            or o.get("execution_kind") == "manual_check"
        ):
            seen_manual_ids.add(oid)
            manual_list.append({
                "manual_id": oid,
                "obligation_id": oid,
                "tier": o["tier"],
                "source": "binding_obligation" if oid.startswith("binding_obligation:") else "scope_obligation",
                "flow_ids": list(o.get("flow_ids") or []),
                "requirement_ids": list(o.get("requirement_ids") or []),
                "owner_plan_id": (o.get("semantic_owner") or {}).get("owner_plan_id"),
                "responsibilities": list(o.get("follow_up_responsibilities") or [oid]),
                "blocking_current_delivery": bool(o.get("blocking_current_delivery", True)),
                "evidence_level": "manual",
                "status": "manual_pending",
                "verified_by_runner": False,
            })
    state.receipt["manual_obligations"] = manual_list
    future_list = [
        {
            "obligation_id": o["obligation_id"],
            "tier": "out_of_scope_future",
            "status": o["status"],
            "flow_ids": list(o.get("flow_ids") or []),
            "requirement_ids": list(o.get("requirement_ids") or []),
            "test_ids": list(o.get("test_ids") or []),
            "blocking_current_delivery": False,
            "claimed_passed": False,
        }
        for o in state.scope_doc.get("obligations") or []
        if o.get("tier") == "out_of_scope_future"
    ]
    state.receipt["out_of_scope_future_obligations"] = future_list


def _enter_scope_lease(_owner, state):
    state.revision = _owner._git_output(state.root, "rev-parse", "--verify", state.revision_arg + "^{commit}")
    workspace_dirty = bool(_owner._git_output(state.root, "status", "--porcelain"))
    state.receipt["workspace_dirty"] = workspace_dirty
    state.summary["base_commit"] = state.revision
    state.deadline = _owner.time.monotonic() + state.timeout_sec

    # 4. Compute full business scope lease keys (including obligation task_ids & superset resources) BEFORE leasing.
    forced_superset = bool((state.scope_doc.get("impact_binding") or {}).get("conservative_expanded"))
    state.strategy_used = (
        "conservative_superset"
        if (state.execution_strategy == "conservative_superset" or forced_superset)
        else "scoped"
    )
    state.is_superset = state.strategy_used == "conservative_superset"
    state.receipt["execution_strategy_used"] = state.strategy_used

    scope_keys = _owner._compute_business_scope_keys(
        state.scope_doc, state.manifest_rel, manifest_doc=state.live_manifest_doc, is_superset=state.is_superset
    )
    state.receipt["lease"]["scope_keys"] = list(scope_keys)
    try:
        lease_ctx = _owner.op_scope.business_guard(state.root, scope_keys, review_only=True)
        lease_ctx.__enter__()
        state.receipt["lease"]["acquired"] = True
    except _owner.codec.CodecError as err:
        is_conflict = err.diagnostic.reason_code == _owner.codec.ReasonCode.CONFLICT
        state.receipt["lease"]["lock_conflict"] = is_conflict
        state.receipt["reason_code"] = err.diagnostic.reason_code.value
        state.receipt["reason"] = (
            "Overlapping business scope lease is currently held by another process"
            if is_conflict else str(err)
        )
        state.receipt["diagnostics"].append(err.diagnostic.to_dict())
        return None
    return lease_ctx
