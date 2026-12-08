"""Dispatch segmented semantic reviews and aggregate their checks."""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any


def semantic(m, calls, scope, accepted, proposal, call, context):
    # Stage 5: Deterministic <=70k segmented independent admission review
    calls.runtime.validate_input(calls.root, calls.workspace, calls.state)
    live_ledger = m.load_json(calls.workspace / "capability-append/append-ledger.json", {})
    live_pending = (live_ledger.get("current") or {}).get("pending_semantic")
    if isinstance(live_pending, dict) and "semantic_start_call" in live_pending:
        calls.count[0] = int(live_pending["semantic_start_call"])
    slot = calls.state["runtime_slot"]
    generation_no = calls.state.get("capability_selection", {}).get("generation", 1)
    execution_no = calls.state.get("runtime_execution", 1)
    lineage_id = calls.runtime.lineage_identity(calls.state, calls.base, slot, context, generation_no, execution_no)
    prior_proj = (
        m._compact_candidate_projection(calls.repair_origin[0][0]) if calls.repair_origin[0] is not None else None
    )
    prior_issue = calls.repair_origin[0][3] if calls.repair_origin[0] is not None else None
    planned = m._plan_review_segments(
        calls.state,
        calls.frozen,
        base_seed=accepted,
        proposal=proposal,
        slot=slot,
        generation_no=generation_no,
        execution_no=execution_no,
        lineage_id=lineage_id,
        context=context,
        prior_projection=prior_proj,
        issue=prior_issue,
    )
    calls.check_cost("review", max(len(planned) - 1, 0))
    directive = calls.runtime.reopen_directive(calls.state, calls.frozen, generation_no)
    prop_sha = m.canonical_sha(proposal)

    replayed_by_idx = _review_executions(m, calls, planned, call)
    return _combine_segment_reviews(m, calls, planned, replayed_by_idx, proposal, prop_sha, context, directive)


def _review_executions(m, calls, planned, call):
    from _mvg_capability_append import SlicePauseRequested

    seg_workers = m.resolve_3b_max_workers()
    nested_cap = m._STAGE5_WORKER_CAP.get()
    if nested_cap is not None:
        seg_workers = min(seg_workers, nested_cap)
    replayed_by_idx: dict[int, tuple[dict, dict]] = {}
    if len(planned) <= 1 or seg_workers == 1:
        for seg_idx, (s_mat, s_sch, s_prm, _s_obs, _s_srcs) in enumerate(planned):
            replayed_by_idx[seg_idx] = calls.execute_call(
                s_mat, s_sch, s_prm, "semantic", call, compact_schema_file=True
            )
    else:
        base_count = calls.count[0]
        pending_segs: list[tuple[int, int, dict, dict, str]] = []
        for seg_idx, (s_mat, s_sch, s_prm, _s_obs, _s_srcs) in enumerate(planned):
            calls.count[0] += 1
            call_no = calls.count[0]
            ws_text = m.seg_input._runner_wrapper_text(s_prm, s_sch, compact_schema_file=True)
            m._assert_under_70k(len(ws_text.encode("utf-8")), calls.frozen, f"semantic-{call_no}")
            replayed = calls._replay_completed_call(call_no, s_mat, s_sch, ws_text, "semantic")
            if replayed is not None:
                replayed_by_idx[seg_idx] = replayed
            else:
                pending_segs.append((seg_idx, call_no, s_mat, s_sch, s_prm))
        if pending_segs:
            effective_pause = calls.should_pause if calls.should_pause is not None else m._ACTIVE_SHOULD_PAUSE.get()
            if effective_pause is not None and effective_pause():
                calls.count[0] = base_count + len(replayed_by_idx)
                raise SlicePauseRequested("b_route_slice_pause_requested")
            m._execute_review_segments_parallel(
                workspace=calls.workspace, runtime=calls.runtime, pending_segs=pending_segs,
                seg_workers=seg_workers, invoke_factory=calls.invoke_factory, call=call,
                effective_pause=effective_pause, count=calls.count,
                base_count=base_count, replayed_by_idx=replayed_by_idx,
            )
    return replayed_by_idx


def _combine_segment_reviews(m, calls, planned, replayed_by_idx, proposal, prop_sha, context, directive):
    all_checks: list[dict] = []
    reopen_reviews = None
    review_executions: list[dict] = []
    for seg_idx, (_s_mat, _s_sch, _s_prm, s_obs, s_srcs) in enumerate(planned):
        raw_rev, rev_binding = replayed_by_idx[seg_idx]
        decoded_slice = m.decode_segmented_review_slice(
            calls.state,
            calls.frozen,
            raw_rev,
            s_obs,
            s_srcs,
            proposal_sha256=prop_sha,
            directive=directive if seg_idx == 0 else None,
        )
        all_checks.extend(decoded_slice["checks"])
        if "reopen_reviews" in decoded_slice:
            reopen_reviews = decoded_slice["reopen_reviews"]
        review_executions.append(rev_binding)

    full_obligations = calls.runtime.obligations(proposal, calls.frozen)
    if len(all_checks) != len(full_obligations) or [c["id"] for c in all_checks] != [
        ob["id"] for ob in full_obligations
    ]:
        raise ValueError("b_route_segmented_review_denominator_mismatch")

    reopen_blocked = [
        r["rationale"] for r in (reopen_reviews or []) if r["verdict"] == "blocked"
    ]
    blocked_findings = list(
        dict.fromkeys(
            [c["rationale"] for c in all_checks if c["verdict"] == "blocked"]
            + reopen_blocked
        )
    )
    aggregated_review = {
        "schema_version": calls.runtime.REVIEW,
        "input_identity": calls.runtime.descriptor(calls.state)["input_identity"],
        "runtime_identity": calls.state["runtime_identity"],
        "proposal_sha256": prop_sha,
        "verdict": "blocked" if blocked_findings else "approved",
        "findings": blocked_findings,
        "checks": all_checks,
    }
    if reopen_reviews is not None:
        aggregated_review["reopen_reviews"] = reopen_reviews

    issues = calls.runtime.account_review_issues(
        calls.state, proposal, calls.frozen, aggregated_review, origin=calls.repair_origin[0]
    )
    bound = {
        "review": aggregated_review,
        "obligations": full_obligations,
        "runtime_identity": calls.state["runtime_identity"],
        "lineage_context": context,
        "segmented_review_policy": m.SEGMENTED_RUNTIME_POLICY,
        "review_executions": review_executions,
    }
    if directive is not None:
        bound["reopen_context"] = directive
    return {
        "issues": issues,
        "proof": bound,
        "execution": review_executions[0],
    }


def _select_parallel_segment_error(m,
    pending_segs, seg_outcomes, pre_reserve_abort, hard_budget, pause_cls
) -> BaseException | None:
    errors_in_order = [
        seg_outcomes[item[0]][1]
        for item in pending_segs
        if seg_outcomes.get(item[0], ("cancelled", None))[0] == "err"
    ]
    if not errors_in_order and not any(tag == "cancelled" for tag, _v in seg_outcomes.values()):
        return None
    all_errs = errors_in_order + list(pre_reserve_abort)
    for pred in (
        lambda e: isinstance(e, hard_budget),
        lambda e: not isinstance(e, pause_cls) and str(e) != "b_route_parallel_segment_aborted",
        lambda e: isinstance(e, pause_cls),
    ):
        found = next((e for e in all_errs if pred(e)), None)
        if found is not None:
            return found
    return pre_reserve_abort[0] if pre_reserve_abort else errors_in_order[0]


def _run_parallel_review_segment(m,
    order_pos: int, item, *, workspace: Path, runtime: Any, invoke_factory: Any, call: Any,
    effective_pause: Any, turn_events: list[threading.Event], call_lock: threading.Lock,
    pre_reserve_abort: list[BaseException], pause_cls: type[BaseException],
) -> tuple[dict, dict]:
    _seg_idx, call_no, _s_mat, s_sch, s_prm = item
    call_dir = m.segmented_call_root(workspace, call_no)
    signaled = [False]

    def _ordered_before_dispatch(request_identity=None):
        turn_events[order_pos].wait()
        try:
            with call_lock:
                if pre_reserve_abort:
                    raise RuntimeError("b_route_parallel_segment_aborted")
                if effective_pause is not None and effective_pause():
                    raise pause_cls("b_route_slice_pause_requested")
                return call("semantic", request_identity)
        except BaseException as err:
            with call_lock:
                pre_reserve_abort.append(err)
            raise
        finally:
            signaled[0] = True
            turn_events[order_pos + 1].set()

    try:
        output, execution = invoke_factory(call_dir)(
            s_prm, call_no, output_name="r.json",
            output_schema_path=call_dir / "output-schema.json",
            output_schema=s_sch, before_dispatch=_ordered_before_dispatch,
        )
    except BaseException as err:
        if not signaled[0]:
            with call_lock:
                pre_reserve_abort.append(err)
        raise
    finally:
        if not signaled[0]:
            signaled[0] = True
            turn_events[order_pos + 1].set()

    raw_value = m.codec.strict_json_loads(output.read_bytes())
    binding = execution.get("execution_binding")
    if not isinstance(binding, dict):
        raise ValueError("b_route_real_execution_binding_missing")
    runtime.verify_call(binding)
    if len(binding["request_payload"].encode("utf-8")) > m.MAX_WORKSPACE_PAYLOAD_BYTES:
        raise ValueError("b_route_segmented_actual_binding_exceeded_70k")
    return raw_value, binding


def _execute_review_segments_parallel(m,
    *, workspace: Path, runtime: Any, pending_segs, seg_workers: int, invoke_factory: Any,
    call: Any, effective_pause: Any, count: list[int], base_count: int, replayed_by_idx: dict,
) -> None:
    from _mvg_capability_append import AppendBudgetExhausted, RunBudgetExhausted, SlicePauseRequested

    turn_events = [m.threading.Event() for _ in range(len(pending_segs) + 1)]
    turn_events[0].set()
    call_lock, pre_reserve_abort, seg_outcomes = m.threading.Lock(), [], {}

    def _abort_remaining(fut_to_idx: dict[Any, int], reason: BaseException) -> None:
        with call_lock:
            if not pre_reserve_abort:
                pre_reserve_abort.append(reason)
        for other in fut_to_idx:
            other.cancel()
        for event in turn_events:
            event.set()

    pool = m.concurrent.futures.ThreadPoolExecutor(max_workers=min(seg_workers, len(pending_segs)))
    fut_to_idx: dict[Any, int] = {}
    try:
        fut_to_idx = {
            pool.submit(
                m._run_parallel_review_segment, pos, item, workspace=workspace, runtime=runtime,
                invoke_factory=invoke_factory, call=call, effective_pause=effective_pause,
                turn_events=turn_events, call_lock=call_lock,
                pre_reserve_abort=pre_reserve_abort, pause_cls=SlicePauseRequested,
            ): item[0]
            for pos, item in enumerate(pending_segs)
        }
        for fut in m.concurrent.futures.as_completed(fut_to_idx):
            s_idx = fut_to_idx[fut]
            try:
                seg_outcomes[s_idx] = ("ok", fut.result())
            except m.concurrent.futures.CancelledError as exc:
                seg_outcomes[s_idx] = ("cancelled", exc)
            except Exception as exc:
                seg_outcomes[s_idx] = ("err", exc)
                _abort_remaining(fut_to_idx, exc)
    except BaseException:
        _abort_remaining(fut_to_idx, RuntimeError("b_route_parallel_segment_interrupted"))
        pool.shutdown(wait=True, cancel_futures=True)
        raise
    pool.shutdown(wait=True, cancel_futures=True)
    for item in pending_segs:
        status_tag, val = seg_outcomes.get(item[0], ("cancelled", None))
        if status_tag == "ok":
            replayed_by_idx[item[0]] = val
    canonical = m._select_parallel_segment_error(
        pending_segs, seg_outcomes, pre_reserve_abort, (RunBudgetExhausted, AppendBudgetExhausted), SlicePauseRequested
    )
    if canonical is not None:
        if isinstance(canonical, SlicePauseRequested):
            count[0] = base_count + len(replayed_by_idx)
        raise canonical
