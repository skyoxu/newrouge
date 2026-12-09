"""Run segmented capability append and publish completed evidence."""

from __future__ import annotations

from functools import partial
import _b_route_3b_segmented_runtime_generation_proposal as _generation_proposal
import _b_route_3b_segmented_runtime_generation_review as _generation_review
from pathlib import Path


def _publish_segmented_append(m, runtime, workspace, state, base, all_scopes, result):
    proof = runtime.admission_proof(state, base, all_scopes, result["records"], result["accepted"])
    execution = runtime.aggregate_execution(
        state, result["accepted"], proof, result["total_invocations"]
    )
    m.atomic_json(workspace / "proposal.json", result["accepted"])
    m.atomic_json(workspace / "admission-review.json", proof)
    m.atomic_json(workspace / "admission-execution.json", execution)
    result["proof"] = proof


def generate_segmented_append(m,
    root: Path,
    state: dict,
    workspace: Path,
    *,
    invoke_factory,
    before_call,
    checkpoint,
    scope_index=None,
    accepted_seed=None,
    selected_records=None,
    cost_budget=None,
    replacement=None,
    should_pause=None,
) -> dict:
    """Execute <=70k segmented Stages 1-5 inside run_capability_append."""
    import _b_route_planning_runtime as runtime
    from _mvg_capability_append import run_capability_append

    frozen = runtime.frozen_input(root, state, prepared=workspace / "analysis-input")
    all_scopes = runtime.scopes(state, workspace / "analysis-input")
    base = (
        runtime.seed(state, workspace / "analysis-input")
        if accepted_seed is None
        else m.deepcopy(accepted_seed)
    )
    ledger = m.load_json(workspace / "capability-append/append-ledger.json", {})
    calls = SegmentedCalls(
        m, runtime, root, state, workspace, invoke_factory, cost_budget, should_pause, frozen, base, ledger
    )
    result = run_capability_append(
        workspace / "capability-append",
        scopes=all_scopes,
        seed=base,
        identity=state["runtime_identity"],
        propose=partial(_generation_proposal.propose, m, calls),
        machine=lambda scope, accepted, proposal: m._segmented_append_machine(root, state, proposal),
        semantic=partial(_generation_review.semantic, m, calls),
        final_machine=lambda proposal: runtime.admission_machine(root, state, proposal),
        before_call=before_call,
        checkpoint=checkpoint,
        merge=runtime.merge,
        preserve=runtime.preservation,
        repair_check=lambda before, after, issue, **kwargs: m._segmented_repair_scope_errors(
            root, state, before, after, issue, **kwargs
        ),
        machine_repair_check=lambda before, after: m._segmented_machine_repair_errors(root, state, before, after),
        replacement=replacement,
        fail_execution_closed=True,
        repairability=(
            lambda before, issue: m._segmented_append_repairability(
                before, frozen, issue, root=root, state=state
            )
        )
        if runtime.issue_account_policy(state) is not None
        else None,
        prepare_repair_origin=calls.prepare_repair_origin,
    )
    if result["status"] == "admitted":
        _publish_segmented_append(m, runtime, workspace, state, base, all_scopes, result)
    return result


class SegmentedCalls:
    def __init__(self, m, runtime, root, state, workspace, invoke_factory, cost_budget,
                 should_pause, frozen, base, ledger):
        self.m = m
        self.runtime = runtime
        self.root = root
        self.state = state
        self.workspace = workspace
        self.invoke_factory = invoke_factory
        self.cost_budget = cost_budget
        self.should_pause = should_pause
        self.frozen = frozen
        self.base = base
        self.prior_local_calls = list(ledger.get("calls") or [])
        self.count = [ledger.get("total_invocations", 0)]
        self.repair_origin = [None]
        self.last_generation_calls_by_proposal: dict[str, list[dict]] = {}

    def check_cost(self, phase: str, evidence_calls: int) -> None:
        if self.cost_budget is None:
            return
        costs = self.workspace / "capability-append/stage-costs"
        if len(self.prior_local_calls) > self.count[0] and (costs / f"{self.count[0] + 1}-{phase}.json").is_file():
            return
        from _mvg_capability_generation import stage_cost_preflight

        budget = self.cost_budget(phase, known_evidence_calls=evidence_calls)
        stage_cost_preflight(
            costs / f"{self.count[0] + 1}-{phase}.json",
            phase=phase,
            evidence_calls=evidence_calls,
            **budget,
        )

    def _replay_completed_call(
        self,
        call_no: int,
        sealed_materials: dict,
        provider_schema: dict,
        ws_text: str,
        phase: str,
    ) -> tuple[dict, dict] | None:
        if call_no > len(self.prior_local_calls):
            return None
        local_row = self.prior_local_calls[call_no - 1]
        if local_row.get("number") != call_no or local_row.get("phase") != phase:
            raise ValueError("b_route_segmented_replay_call_mismatch")
        call_dir = self.m.segmented_call_root(self.workspace, call_no)
        res_id = local_row.get("reservation_id")
        if res_id:
            coord_calls = (self.state.get("capability_selection") or {}).get("calls", [])
            matches = [row for row in coord_calls if row.get("reservation_id") == res_id]
            if len(matches) != 1:
                raise ValueError("b_route_segmented_replay_reservation_missing")
            coord_row = matches[0]
            resolved_run_dir = next((p for p in self.workspace.parents if (p / "run.json").is_file()), None)
            if resolved_run_dir is None:
                resolved_run_dir = self.runtime.run_location(
                    self.root, self.runtime.descriptor(self.state)["planner"], self.state["run_id"]
                )
            binding = self.m.verify_segmented_reserved_call(
                resolved_run_dir, coord_row, state=self.state, check_originals=False
            )
            if binding is None or (coord_row.get("outcome") or {}).get("status") != "completed":
                raise ValueError("b_route_segmented_replay_outcome_not_completed")
            req_id = coord_row.get("request_identity") or {}
            actual_sha = self.m.codec.raw_digest(ws_text.encode("utf-8"))
            if (
                req_id.get("actual_request_sha256") != actual_sha
                or req_id.get("fresh_lineage_identity") != sealed_materials.get("lineage_identity")
                or not self.runtime.same_json(
                    self.m.codec.strict_json_loads(Path(binding["schema_path"]).read_bytes()),
                    provider_schema,
                )
            ):
                raise ValueError("b_route_segmented_replay_request_changed")
            raw_val = self.m._verified_call_output(binding, readonly=True)
            if sealed_materials["phase"] == "generation":
                decoded = self.m.load_json(call_dir / "canonical-draft.json")
                if not self.runtime.same_json(self.m._cached_decode_generation_carrier(raw_val), decoded):
                    raise ValueError("b_route_generation_canonical_draft_changed")
                return decoded, binding
            return raw_val, binding
        out_path = call_dir / "r.json"
        if not out_path.is_file():
            raise ValueError("b_route_segmented_replay_output_missing")
        schema_path = call_dir / "output-schema.json"
        if schema_path.is_file() and not self.runtime.same_json(
            self.m.codec.strict_json_loads(schema_path.read_bytes()), provider_schema
        ):
            raise ValueError("b_route_segmented_replay_schema_changed")
        raw_val = self.m.codec.strict_json_loads(out_path.read_bytes())
        binding_path = call_dir / f"execution-binding-{call_no}-r.json"
        if binding_path.is_file():
            binding = self.m.codec.strict_json_loads(binding_path.read_bytes())
        else:
            binding = {
                "workspace": str(call_dir),
                "output_path": str(out_path),
                "request_payload": ws_text,
            }
        if sealed_materials["phase"] == "generation":
            draft_path = call_dir / "canonical-draft.json"
            decoded = (
                self.m.load_json(draft_path)
                if draft_path.is_file()
                else self.runtime.decode_generation_carrier(raw_val)
            )
            return decoded, binding
        return raw_val, binding

    def execute_call(
        self,
        sealed_materials: dict,
        provider_schema: dict,
        prompt_text: str,
        phase: str,
        call,
        *,
        compact_schema_file: bool = False,
    ) -> tuple[dict, dict]:
        from _mvg_capability_append import SlicePauseRequested

        self.count[0] += 1
        call_no = self.count[0]
        ws_text = self.m.seg_input._runner_wrapper_text(
            prompt_text, provider_schema, compact_schema_file=compact_schema_file
        )
        self.m._assert_under_70k(len(ws_text.encode("utf-8")), self.frozen, f"{phase}-{call_no}")
        replayed = self._replay_completed_call(call_no, sealed_materials, provider_schema, ws_text, phase)
        if replayed is not None:
            return replayed
        effective_pause = self.should_pause if self.should_pause is not None else self.m._ACTIVE_SHOULD_PAUSE.get()
        if effective_pause is not None and effective_pause():
            self.count[0] -= 1
            raise SlicePauseRequested("b_route_slice_pause_requested")
        call_dir = self.m.segmented_call_root(self.workspace, call_no)
        output, execution = self.invoke_factory(call_dir)(
            prompt_text,
            call_no,
            output_name="r.json",
            output_schema_path=call_dir / "output-schema.json",
            output_schema=provider_schema,
            before_dispatch=lambda request_identity=None: call(phase, request_identity),
        )
        raw_value = self.m.codec.strict_json_loads(output.read_bytes())
        binding = execution.get("execution_binding")
        if not isinstance(binding, dict):
            raise ValueError("b_route_real_execution_binding_missing")
        self.runtime.verify_call(binding)
        if len(binding["request_payload"].encode("utf-8")) > self.m.MAX_WORKSPACE_PAYLOAD_BYTES:
            raise ValueError("b_route_segmented_actual_binding_exceeded_70k")
        if sealed_materials["phase"] == "generation":
            decoded = self.runtime.decode_generation_carrier(raw_value)
            self.m.atomic_json(call_dir / "canonical-draft.json", decoded)
            return decoded, binding
        return raw_value, binding

    def prepare_repair_origin(self, scope, accepted, prior, issue, context):
        del scope, accepted, context
        if prior is not None and issue is not None and issue.get("account_policy") is not None:
            self.repair_origin[0] = (
                prior,
                self.runtime.obligations(prior, self.frozen),
                self.runtime.semantic_domain(prior, self.frozen)[0],
                issue,
            )
        else:
            self.repair_origin[0] = None
