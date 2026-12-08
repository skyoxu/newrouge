"""Shared fixtures and trial runners for B-route performance & concurrency tests."""
from __future__ import annotations

import contextlib
from copy import deepcopy
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import threading
import time
from typing import Any
from unittest.mock import patch

NEWROUGE_ROOT = Path(__file__).resolve().parents[3]
NEWROUGE_PYTHON = (NEWROUGE_ROOT / "scripts/python").resolve()
NEWROUGE_TESTS = (NEWROUGE_PYTHON / "tests").resolve()
NEWROUGE_SC = (NEWROUGE_ROOT / "scripts/sc").resolve()

for _entry in (str(NEWROUGE_PYTHON), str(NEWROUGE_TESTS), str(NEWROUGE_SC)):
    if _entry in sys.path:
        sys.path.remove(_entry)
sys.path[:0] = [str(NEWROUGE_PYTHON), str(NEWROUGE_TESTS), str(NEWROUGE_SC)]

import _b_route_3b_segmented_input as seg_input
import _b_route_3b_segmented_runtime as seg_runtime
import _b_route_codec as codec
import _b_route_commit as commit
import _b_route_consumer_alignment as alignment
import _b_route_fast_cache as fast_cache
import _b_route_planning_input as planning
import _b_route_planning_runtime as runtime
import _b_route_planning_wire as wire
import _b_route_records as records
import _mvg_capability_selection as selection
import _planning_skill_common as common
import codex_isolated_model_runner as official
import test_b_route_planning_runtime as rt_mod
from test_b_route_records import encoded

CONTRACT_PROBE_SOURCES = (
    "Game.Core/Contracts/Offers/OfferLockSnapshot.cs",
    "Game.Core/Contracts/Events/RewardOfferSelectedEvent.cs",
)


def _same_size_single_byte_tamper(raw: bytes, needle: bytes, replacement: bytes) -> bytes:
    if not (len(needle) == len(replacement) and needle != replacement):
        raise AssertionError("invalid tamper inputs")
    idx = raw.find(needle)
    if idx < 0:
        raise AssertionError(f"Needle {needle!r} not found in payload")
    return raw[:idx] + replacement + raw[idx + len(needle) :]


def build_clean_committed_clone(root: Path) -> records.TaskJoinContext:
    (root / "logs").mkdir(exist_ok=True)
    alignment._build_minimal_committed_b_repo(
        root, NEWROUGE_ROOT, include_task_bindings=True, multi_plan_shared_task=True, include_non_flow_req=True,
    )
    m_raw = (root / ".taskmaster/tasks/tasks.json").read_bytes()
    b_raw = (root / ".taskmaster/tasks/tasks_back.json").read_bytes()
    g_raw = (root / ".taskmaster/tasks/tasks_gameplay.json").read_bytes()
    return fast_cache.cached_triplet_join(m_raw, b_raw, g_raw, readonly=True)[3]


def build_contract_committed_clone(root: Path) -> records.TaskJoinContext:
    """Build a committed clone whose policy resolves a real `contract` OwnedRef."""
    tj = build_clean_committed_clone(root)
    import _chapter5_contract_bindings as contract_bindings

    for rel in CONTRACT_PROBE_SOURCES:
        alignment._put_file(root, rel, (NEWROUGE_ROOT / rel).read_bytes())
    contract_rel = CONTRACT_PROBE_SOURCES[0]
    sources = records._Bytes({}, root).contracts()
    bound = contract_bindings.resolve_contract(Path("."), contract_rel, sources=sources)
    assert bound is not None
    bound_paths = sorted({r["path"] for r in bound.get("bindings", []) if isinstance(r, dict) and r.get("path")})
    assert bound_paths
    contract_ref = {"owner": "contract", "ref": contract_rel, "files": [{"path": p, "raw_digest": codec.raw_digest(sources[p])} for p in bound_paths]}
    policy_rel, catalog_rel = "docs/planning/b-route/policy.v1.json", "docs/planning/b-route/catalog.v1.json"
    old_dg = codec.raw_digest((root / policy_rel).read_bytes())
    policy_doc = codec.strict_json_loads((root / policy_rel).read_bytes())
    policy_doc["switch_boundary"]["authority_refs"].append(contract_ref)
    new_dg = codec.raw_digest(alignment._put_file(root, policy_rel, alignment._encoded_json(policy_doc)))
    catalog_doc = codec.strict_json_loads((root / catalog_rel).read_bytes())
    catalog_doc["policy_ref"]["digest"] = new_dg
    for head in catalog_doc["scope_heads"]:
        rref = head["receipt_ref"]
        rdoc = codec.strict_json_loads((root / rref["path"]).read_bytes())
        for target in rdoc["targets"]:
            if target["path"] == policy_rel:
                assert target["after_digest"] == old_dg
                target["after_digest"] = target["projection_digest"] = new_dg
        rref["digest"] = codec.raw_digest(alignment._put_file(root, rref["path"], alignment._encoded_json(rdoc)))
    alignment._put_file(root, catalog_rel, alignment._encoded_json(catalog_doc))
    return tj


class PerfRuntimeTemplateMixin:
    """Reusable RuntimeTests template clone mixin for Track 2 concurrency tests."""

    _rt_template: Any

    @classmethod
    def setUpClass(cls) -> None:
        fast_cache.install(commit.pass_cache_scope)
        cls._rt_template = rt_mod.RuntimeTests("test_profiles_preserve_cardinality_defaults_and_no_legacy_objects")
        cls._rt_template.setUp()

    @classmethod
    def tearDownClass(cls) -> None:
        cls._rt_template.doCleanups()

    def _clone_rt_workspace(self) -> tuple[tempfile.TemporaryDirectory[str], Path]:
        tmp = tempfile.TemporaryDirectory(prefix="p")
        dst = Path(tmp.name)
        shutil.copytree(self._rt_template.root, dst, dirs_exist_ok=True)
        return tmp, dst


def _build_3b_payload(state: dict, frozen: dict, base_val: dict, prompt: str, schema: dict, label: str | None, fail_cand: str | None) -> dict:
    if "selected" in schema.get("properties", {}):
        aliases = list("ABC"[: len(runtime.labels(state))])
        order = ["B", *[a for a in aliases if a != "B"]]
        return {"status": "selected", "selected": "B", "candidate_reviews": [{"candidate": a, "rank": order.index(a) + 1, "verdict": "viable", "rationale": f"Deterministic comparative review for {a}"} for a in aliases]}
    payload = codec.strict_json_loads(prompt.split("\n", 1)[1].encode("utf-8"))
    if payload["phase"] == "generation":
        orig = payload["root_request"]["input"]
        return rt_mod.carrier({"schema_version": planning.DRAFT, "input_identity": frozen["input_identity"], "stage": orig["stage"], "ordinal": orig["ordinal"], "parent_draft_identities": [row["identity"] for row in orig["prior_drafts"]], "content": deepcopy(base_val["content"])})
    if fail_cand and label == fail_cand:
        raise ValueError(f"injected_failure_on_{label}")
    rev_val = {"schema_version": runtime.REVIEW, "input_identity": frozen["input_identity"], "runtime_identity": state["runtime_identity"], "proposal_sha256": common.canonical_sha(payload["proposal"]), "verdict": "approved", "findings": [], "checks": [{"id": r["id"], "verdict": "approved", "rationale": f"Approved semantic obligation for {label}.", "source_block_ids": r["source_block_ids"][:1]} for r in payload["obligations"]]}
    return rt_mod.fixture_review_carrier(rev_val, payload)


def _make_3b_invoke(workspace: Path, *, state: dict, frozen: dict, base_val: dict, tracker: dict[str, Any], label: str | None, outcome_cb: Any, cfg: dict[str, Any]):
    def invoke(prompt, number, *, output_name, output_schema_path, output_schema, before_dispatch):
        workspace.mkdir(parents=True, exist_ok=True)
        common.atomic_json(output_schema_path, output_schema)
        prompt_path = workspace / f"prompt-{number}.txt"
        prompt_path.write_text(prompt, encoding="utf-8", newline="\n")
        output = workspace / output_name
        request = {"runtime_identity": state["runtime_identity"], "planning_profile": "3b-mvg-v1", "requested_timeout_sec": 30}
        if cfg["pause_candidate"] is not None and label == cfg["pause_candidate"]:
            from _mvg_capability_append import SlicePauseRequested
            raise SlicePauseRequested("b_route_slice_pause_requested")
        if cfg["budget_fail_candidate"] is not None and label == cfg["budget_fail_candidate"]:
            from _mvg_capability_append import RunBudgetExhausted
            if cfg["barrier"] is not None:
                with contextlib.suppress(threading.BrokenBarrierError):
                    cfg["barrier"].wait(timeout=3.0)
            raise RunBudgetExhausted("run_blocked_budget_exhausted")
        ret = before_dispatch(request_identity=request)
        with tracker["lock"]:
            reserved = ret if isinstance(ret, dict) else [r for r in state["capability_selection"]["calls"] if r.get("candidate") == label][-1]
            tracker["active"] += 1
            tracker["max_concurrent"] = max(tracker["max_concurrent"], tracker["active"])
        try:
            if label is not None:
                if cfg["barrier"] is not None:
                    with contextlib.suppress(threading.BrokenBarrierError):
                        cfg["barrier"].wait(timeout=5.0)
                elif cfg["turn_sleep_sec"] > 0:
                    time.sleep(cfg["turn_sleep_sec"])
            common.atomic_json(output, _build_3b_payload(state, frozen, base_val, prompt, output_schema, label, cfg["fail_candidate"]))
            outcome = {"status": "completed", "completed_at_utc": "2026-12-03T00:00:00Z", "error_type": None, "output_sha256": common.file_sha(output)}
            if outcome_cb is not None:
                outcome_cb(reserved["reservation_id"], outcome)
            else:
                with tracker["lock"]:
                    reserved["outcome"] = outcome
            return output, {"backend_info": official.description(), "receipt": {"model": "fixture-runtime-model", "model_tools": []}, "execution_binding": {"output_path": str(output), "prompt_path": str(prompt_path), "schema_path": str(output_schema_path)}}
        finally:
            with tracker["lock"]:
                tracker["active"] -= 1
    return invoke


def run_3b_candidate_selection_trial(
    rt_template: Any, clone_fn: Any, max_workers: int, *, turn_sleep_sec: float = 0.05,
    fail_candidate: str | None = None, pause_candidate: str | None = None,
    budget_fail_candidate: str | None = None, max_new_dispatches: int | None = None, barrier_size: int | None = None,
) -> dict[str, Any]:
    tmp_handle, case_root = clone_fn()
    frozen, ref, base_val = rt_template.frozen, rt_template.ref, rt_template.value
    try:
        with contextlib.ExitStack() as stack:
            for mod, attr in ((planning, "load_prepared"), (seg_input, "load_prepared"), (runtime, "_frozen_input_owned")):
                stack.enter_context(patch.object(mod, attr, side_effect=lambda *_a, **_k: deepcopy(frozen)))
            run_dir = runtime.run_location(case_root, "mvg", "r1")
            state = runtime.create_run(case_root, run_dir, "r1", ref, "3b-mvg-v1")
            for k in ("b_route_output_schema_policy", "b_route_machine_business_policy"):
                state.pop(k, None)
            state["planning_runtime"].pop("wire_delivery", None)
            state["runtime_identity"] = common.canonical_sha(state["planning_runtime"])
            common.atomic_json(run_dir / "run.json", state)
            tracker = {"lock": threading.Lock(), "active": 0, "max_concurrent": 0}
            cfg = {"turn_sleep_sec": turn_sleep_sec, "fail_candidate": fail_candidate, "pause_candidate": pause_candidate,
                   "budget_fail_candidate": budget_fail_candidate, "barrier": threading.Barrier(barrier_size) if barrier_size else None}
            stack.enter_context(patch.object(runtime, "verify_call", side_effect=lambda b: common.load_json(Path(b["output_path"]))))
            for attr in ("verify_reserved_call", "verify_proof_reservations", "verify_selector_reservation"):
                stack.enter_context(patch.object(runtime, attr, return_value=None))
            err, res = None, None
            try:
                res = selection.generate_selected_capabilities(
                    case_root, run_dir, state, backend="offline-assembly-seam",
                    invoke_factory=lambda _b, ws, lbl: _make_3b_invoke(ws, state=state, frozen=frozen, base_val=base_val, tracker=tracker, label=lbl, outcome_cb=None, cfg=cfg),
                    selector_factory=lambda ws, **kw: _make_3b_invoke(ws, state=state, frozen=frozen, base_val=base_val, tracker=tracker, label=None, outcome_cb=kw.get("outcome"), cfg=cfg),
                    max_workers=max_workers, max_new_dispatches=max_new_dispatches,
                )
                if res is not None and state.get("selection_status") == "selected":
                    selection.verified_prefix(case_root, run_dir, state)
                    selection.verify_published_chain(case_root, run_dir, state)
            except Exception as exc:
                err = exc
        cand_proposals = {lbl: (run_dir / f"candidates/{lbl}/scope-1/proposal.json").read_bytes()
                          for lbl in ("candidate-1", "candidate-2", "candidate-3") if (run_dir / f"candidates/{lbl}/scope-1/proposal.json").is_file()}
        return {"result": res, "error": err, "max_concurrent": tracker["max_concurrent"], "state": deepcopy(state), "disk_state": common.load_json(run_dir / "run.json") if (run_dir / "run.json").is_file() else None, "selected_bytes": (run_dir / "proposal.json").read_bytes() if (run_dir / "proposal.json").is_file() else None, "cand_proposals": cand_proposals}
    finally:
        tmp_handle.cleanup()


def _seed_stage5_workspace(case_root: Path, frozen: dict, ref: str, base_val: dict) -> tuple[dict, Path, dict]:
    run_dir = runtime.run_location(case_root, "mvg", "s5")
    state = runtime.create_run(case_root, run_dir, "s5", ref, "3b-mvg-v1")
    state.update(b_route_segmented_runtime_policy=seg_runtime.SEGMENTED_RUNTIME_POLICY, runtime_slot="candidate-1", runtime_execution=1)
    common.atomic_json(run_dir / "run.json", state)
    ws = run_dir / "candidates/candidate-1/scope-1"
    (ws / "analysis-input").mkdir(parents=True, exist_ok=True)
    shutil.copytree(run_dir / "analysis-input", ws / "analysis-input", dirs_exist_ok=True)
    scopes_list, seed_val = runtime.scopes(state, ws / "analysis-input"), runtime.seed(state, ws / "analysis-input")
    d0 = {"schema_version": planning.DRAFT, "input_identity": frozen["input_identity"], "stage": "synthesis", "ordinal": 1, "parent_draft_identities": [], "content": deepcopy(base_val["content"])}
    cand_prop = deepcopy(base_val)
    cand_prop["provenance"] = {"kind": "model_draft", "declaration": "Complete original model draft chain; execution separately replayed", "upstream_model_history": "declared_model", "draft_chain": [d0], "final_draft_identity": codec.canonical_digest(d0)}
    delta_val = {"candidate": cand_prop, "generation_calls": [], "lineage": {"context": 1, "identity": runtime.lineage_identity(state, seed_val, "candidate-1", 1), "slot": "candidate-1", "generation": 1, "execution": 1}}
    prop_val = runtime.merge(seed_val, delta_val, scopes_list[0])
    binding = common.canonical_sha({"identity": state["runtime_identity"], "scopes": scopes_list, "seed": seed_val})
    common.atomic_json(ws / "capability-append/append-ledger.json", {
        "binding": binding, "status": "generating", "order": [s["capability_id"] for s in scopes_list],
        "completed": [], "records": [], "restarts": [], "total_invocations": 0, "accepted": deepcopy(seed_val),
        "current": {"capability_id": scopes_list[0]["capability_id"], "context": 1, "issue": None, "issue_attempts": {}, "proposal": None, "delta": None,
                    "pending_semantic": {"proposal": deepcopy(prop_val), "delta": deepcopy(delta_val), "rejection": [], "prior_proposal": None, "repaired_issue": None, "semantic_start_call": 0}},
    })
    return state, ws, deepcopy(base_val["content"])


def _make_three_slice_plan(orig_plan_fn: Any):
    def _three_slice_plan(st, frz, **kw):
        single = orig_plan_fn(st, frz, **kw)
        assert len(single) == 1
        full_mat, _s, _p, full_obs, full_srcs = single[0]
        k = len(full_obs)
        assert k >= 3
        bounds = [(0, max(1, k // 3)), (max(1, k // 3), max(2, (2 * k) // 3)), (max(2, (2 * k) // 3), k)]
        prop_sha, out_slices = common.canonical_sha(kw["proposal"]), []
        for seg_no, (s_i, e_i) in enumerate(bounds, start=1):
            seg_obs = deepcopy(full_obs[s_i:e_i])
            needed = {sid for ob in seg_obs for sid in ob.get("source_block_ids", [])}
            seg_srcs = [deepcopy(s) for s in full_srcs if s["id"] in needed] or deepcopy(full_srcs[:1])
            mat = deepcopy(full_mat)
            mat.pop("materials_identity", None)
            mat.pop("actual_output_schema", None)
            mat.update(obligations=seg_obs, qualified_sources=seg_srcs, segmented_review={
                "policy": seg_runtime.SEGMENTED_RUNTIME_POLICY, "segment_ordinal": seg_no, "total_obligations": k, "obligation_range": [s_i, e_i], "projection_level": 0,
            })
            if seg_no > 1:
                mat.pop("reopen_context", None)
            sch = seg_runtime.segmented_indexed_review_schema(st, frz, proposal_sha256=prop_sha, seg_obligations=seg_obs, seg_sources=seg_srcs, directive=mat.get("reopen_context") if seg_no == 1 else None)
            sealed, prm, _ws_b = seg_runtime._finalize_materials_and_measure(st, frz, mat, sch, compact_schema_file=True)
            out_slices.append((sealed, sch, prm, seg_obs, seg_srcs))
        return out_slices
    return _three_slice_plan


def _make_stage5_invoke_factory(case_root: Path, state: dict, base_cand: dict, tracker: dict[str, Any], cfg: dict[str, Any]):
    def _invoke_factory(call_dir: Path):
        call_dir.mkdir(parents=True, exist_ok=True)
        def invoke(prompt_text, call_no, *, output_name, output_schema_path, output_schema, before_dispatch):
            if cfg["fail_call_no"] == call_no and cfg["fail_before_dispatch"]:
                raise RuntimeError(f"preflight_abort_on_call_{call_no}")
            materials = wire.read_prompt(prompt_text, wire.CURRENT_SCHEMA)
            is_sem = materials["phase"] != "generation"
            ws_text = seg_input._runner_wrapper_text(prompt_text, output_schema, compact_schema_file=is_sem)
            local_num = before_dispatch({"runtime_identity": state["runtime_identity"], "call_no": call_no})
            if is_sem:
                with tracker["lock"]:
                    tracker["reserved_order"].append((call_no, local_num))
                    tracker["active"] += 1
                    tracker["max_active"] = max(tracker["max_active"], tracker["active"])
            try:
                if is_sem:
                    if cfg["barrier"] is not None:
                        with contextlib.suppress(threading.BrokenBarrierError):
                            cfg["barrier"].wait(timeout=5.0)
                    elif cfg["turn_sleep_sec"] > 0:
                        time.sleep(cfg["turn_sleep_sec"])
                if cfg["fail_call_no"] == call_no and not cfg["fail_before_dispatch"]:
                    raise ValueError(f"semantic_segment_failed_{call_no}")
                props = output_schema["properties"]
                if not is_sem:
                    req = materials["root_request"]
                    stage_c = props["stage"].get("const") or props["stage"]["enum"][0]
                    ord_c = props["ordinal"].get("const") or props["ordinal"]["enum"][0]
                    content_obj = {"batch": ord_c} if stage_c == "batch" else deepcopy(base_cand)
                    out_obj = {"schema_version": props["schema_version"]["const"], "producer_schema_version": props["producer_schema_version"]["const"], "input_identity": props["input_identity"]["const"], "stage": stage_c, "ordinal": ord_c, "parent_draft_identities": list(req["parent_draft_identities"]), "content_json": json.dumps(content_obj, ensure_ascii=False, separators=(",", ":"))}
                else:
                    src_idx = {r["id"]: i for i, r in enumerate(materials["qualified_sources"])}
                    checks = [{"id": i, "verdict": "approved", "rationale": f"Verified {ob['id']} in parallel Stage-5.", "source_block_ids": [next((src_idx[sid] for sid in ob["source_block_ids"] if sid in src_idx), 0)]} for i, ob in enumerate(materials["obligations"])]
                    out_obj = {"schema_version": props["schema_version"]["const"], "input_identity": props["input_identity"]["const"], "runtime_identity": props["runtime_identity"]["const"], "proposal_sha256": props["proposal_sha256"]["const"], "verdict": "approved", "findings": [], "checks": checks}
                out_path = call_dir / output_name
                out_path.write_bytes(encoded(out_obj))
                output_schema_path.write_bytes(encoded(output_schema))
                return out_path, {"execution_binding": {"workspace": call_dir.relative_to(case_root).as_posix(), "output_path": out_path.relative_to(case_root).as_posix(), "request_payload": ws_text}}
            finally:
                if is_sem:
                    with tracker["lock"]:
                        tracker["active"] -= 1
        return invoke
    return _invoke_factory


def run_stage5_segmented_review_trial(
    rt_template: Any, clone_fn: Any, workers_env: str, *, turn_sleep_sec: float = 0.05,
    fail_segment_call_no: int | None = None, fail_before_dispatch: bool = False,
    budget_fail_call_no: int | None = None, pause_after_reservations: int | None = None,
    nested_cap: int | None = None, barrier_size: int | None = None,
) -> dict[str, Any]:
    tmp_handle, case_root = clone_fn()
    frozen = deepcopy(rt_template.frozen)
    frozen["transport"] = seg_input.plan_segmented_batches(frozen["inputs"])
    try:
        tracker = {"lock": threading.Lock(), "active": 0, "max_active": 0, "reserved_order": [], "res_seq": 0}
        cfg = {"turn_sleep_sec": turn_sleep_sec, "fail_call_no": fail_segment_call_no, "fail_before_dispatch": fail_before_dispatch,
               "barrier": threading.Barrier(barrier_size) if barrier_size else None}

        def _before_call(_phase: str, request_identity=None):
            with tracker["lock"]:
                if budget_fail_call_no is not None and isinstance(request_identity, dict) and request_identity.get("call_no") == budget_fail_call_no:
                    from _mvg_capability_append import RunBudgetExhausted
                    raise RunBudgetExhausted("run_blocked_budget_exhausted")
                tracker["res_seq"] += 1
                return {"number": tracker["res_seq"], "reservation_id": f"seg5:dispatch:{tracker['res_seq']}"}

        with contextlib.ExitStack() as stack:
            for mod, attr in ((planning, "load_prepared"), (seg_input, "load_prepared"), (runtime, "_frozen_input_owned")):
                stack.enter_context(patch.object(mod, attr, side_effect=lambda *_a, **_k: deepcopy(frozen)))
            state, ws, base_cand = _seed_stage5_workspace(case_root, frozen, rt_template.ref, rt_template.value)
            stack.enter_context(patch.dict(os.environ, {"NEWROGUE_3B_MAX_WORKERS": workers_env}))
            stack.enter_context(patch.object(seg_runtime, "_plan_review_segments", side_effect=_make_three_slice_plan(seg_runtime._plan_review_segments)))
            stack.enter_context(patch.object(seg_runtime, "_segmented_append_machine", return_value=[]))
            stack.enter_context(patch.object(runtime, "admission_machine", return_value=[]))
            stack.enter_context(patch.object(runtime, "verify_call", side_effect=lambda b: common.load_json(case_root / b["output_path"])))
            stack.enter_context(patch.object(runtime, "aggregate_execution", side_effect=lambda _s, _p, _pr, total_inv: {"total_invocations": total_inv}))
            if nested_cap is not None:
                stack.enter_context(seg_runtime.stage5_worker_cap(nested_cap))
            pause_kw = {"should_pause": lambda: tracker["res_seq"] >= pause_after_reservations} if pause_after_reservations is not None else {}
            res = seg_runtime.generate_segmented_append(
                case_root, state, ws, invoke_factory=_make_stage5_invoke_factory(case_root, state, base_cand, tracker, cfg),
                before_call=_before_call, checkpoint=lambda _l: None, **pause_kw,
            )
        review_path = ws / "admission-review.json"
        review_doc = common.load_json(review_path) if review_path.is_file() else None
        return {
            "result": res, "max_active_segs": tracker["max_active"], "reserved_order": tracker["reserved_order"],
            "review_bytes": review_path.read_bytes() if review_path.is_file() else None,
            "aggregated_review_bytes": encoded(review_doc["records"][-1]["proof"]["review"]) if isinstance(review_doc, dict) and review_doc.get("records") else None,
        }
    finally:
        tmp_handle.cleanup()
