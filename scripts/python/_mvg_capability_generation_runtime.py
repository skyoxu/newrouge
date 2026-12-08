"""Build and execute validated Capability append requests."""

from __future__ import annotations

from typing import Any


from dataclasses import dataclass, field


@dataclass
class AppendGeneration:
    owner: Any
    root: Any
    state: Any
    candidate_root: Any
    prepared: Any
    scopes: Any
    seed: Any
    scope_index: Any
    baseline: Any
    semantics: Any
    invoke_factory: Any
    cost_budget: Any
    pm: Any
    validate_envelope: Any
    semantic_review_errors: Any
    review_execution_errors: Any
    known_inspect_batches: dict[str, int] = field(default_factory=dict)

    def next_attempt(self):
        return int(self.owner.load_json(self.candidate_root / "capability-append/append-ledger.json", {}).get("total_invocations", 0)) + 1

    def check_cost(self, phase, count, payload):
        scope_id = payload["scope"]["capability_id"]
        if phase == "inspect":
            self.known_inspect_batches[scope_id] = max(self.known_inspect_batches.get(scope_id, 0), count)
        if self.cost_budget is not None:
            budget = self.cost_budget(phase, known_evidence_calls=self.known_inspect_batches.get(scope_id, 0))
        else:
            scope_position = next(index for index, row in enumerate(self.scopes) if row["capability_id"] == scope_id)
            future = 2 * (len(self.scopes) - scope_position - 1) + (1 if phase == "inspect" else 0)
            budget = {"remaining": {"run": self.state.get("mvg.run_invocation_limit", 192),
                "lineage": self.pm.MVG_CANDIDATE_INVOCATION_LIMIT - self.next_attempt() + 1},
                "future": {"run": future, "lineage": future}, "selector_calls": 0}
        return self.owner.stage_cost_preflight(self.candidate_root / "capability-append/stage-costs" /
            (str(self.next_attempt()) + "-" + phase + ".json"), phase=phase, evidence_calls=count, **budget)

    def preflight(self, prompt, schema, output_name):
        self.validate_envelope(self.root, self.prepared, self.state)
        number = self.next_attempt()
        return self.owner.preflight_runner_payload(self.candidate_root / "capability-append" / f"call-{number}",
                                        number, prompt, schema, output_name)

    def input_prompt(self, payload, instruction, schema, output_name, phase, context, call):
        """Prefer complete inline input; route oversize auxiliary files losslessly."""
        selection = payload.get("evidence_selection")
        if selection is not None:
            self.owner.atomic_json(self.candidate_root / "capability-append/evidence-selections" / phase /
                        (self.owner.canonical_sha(selection).split(":")[-1] + ".json"), selection)
        from _mvg_evidence_transport import encode_model_context
        prompt = instruction + encode_model_context(self.owner.model_context(payload))
        try:
            self.preflight(prompt, schema, output_name)
            self.check_cost(phase, 0, payload)
            return prompt, None
        except ValueError as exc:
            if not any(code in str(exc) for code in ("runner_input_too_large", "runner_context_budget_exceeded")):
                raise
        # Inspectors never see failed proposal/issue context. The final repair
        # request still gets both objects, complete and without clipping.
        inspect_context = self.owner.deepcopy(payload)
        if phase == "inspect":
            inspect_context.pop("repair_proposal", None)
            inspect_context.pop("hard_issue", None)
        cache = self.candidate_root / "capability-append/evidence-contexts" / str(context) / phase / self.owner.canonical_sha(inspect_context).split(":")[-1]
        transport = self._build_transport(cache, inspect_context, phase, context, call, payload)
        if transport.get("context") != inspect_context:
            raise ValueError("mvg_evidence_context_changed")
        plan = transport["plan"]
        errors = self.owner.plan_errors(inspect_context, plan)
        if len(transport["audits"]) != len(plan["batches"]):
            errors.append("evidence_transport_audits_incomplete")
        for batch, record in zip(plan["batches"], transport["audits"]):
            errors += self.owner.audit_errors(plan, batch, record["audit"])
            errors += self.owner.audit_execution_errors(batch, record["audit"], record["execution"])
        if errors:
            raise ValueError("mvg_evidence_transport_invalid:" + ";".join(errors))
        if phase == "inspect":
            self.known_inspect_batches[payload["scope"]["capability_id"]] = len(plan["batches"])
        self.check_cost(phase, 0, payload)
        reduced = self.owner.synthesis_context(payload, transport)
        prompt = (instruction +
            "Auxiliary evidence was sent in full to isolated inspectors; every file/part has an exact "
            "hash-bound report below. Core authority is complete here. Use all reports, distinguish "
            "context-only material from relevant facts, and honor every source-backed hard contradiction. "
            "Inspector facts are derived evidence, not new requirements or runtime proof. Citation line "
            "addresses remain bound to immutable source parts and are rechecked locally; do not reproduce "
            "or invent quote text. Complete source text, full task records, path inventory and exact citation "
            "lines remain in the hash-bound transport proof.\n" + encode_model_context(reduced))
        self.preflight(prompt, schema, output_name)
        return prompt, transport

    def _build_transport(self, cache, inspect_context, phase, context, call, payload):
        path = cache / "transport.json"
        transport = self.owner.load_json(path, None)
        if transport is None:
            probe_count = 0
            def probe(text, output_schema):
                nonlocal probe_count
                probe_count += 1
                # Probe workspaces are transient; durable transport proofs stay in the evidence cache.
                probe_id = self.owner.canonical_sha([context, phase, cache.name, probe_count]).split(":")[-1]
                return self.owner.preflight_runner_payload(self.candidate_root / "probes" / probe_id, 1, text,
                                                output_schema, f"segments/evidence-{phase}.json")
            plan = self.owner.plan_transport(inspect_context, phase=phase, probe=probe)
            # No model call is made until every full-text batch fits and its
            # exact reassembly has passed the local conservation gate.
            transport = {"context": inspect_context, "plan": plan, "audits": []}
            self.owner.atomic_json(cache / "plan.json", plan)
            self.check_cost(phase, len(plan["batches"]), payload)
            for batch in plan["batches"]:
                text = self.owner.audit_prompt(plan, batch["parts"])
                output_schema = self.owner.audit_schema(plan, batch["parts"])
                name = f"segments/evidence-{phase}.json"
                admitted = self.preflight(text, output_schema, name)
                if admitted["request_sha256"] != batch["input_report"]["request_sha256"]:
                    raise ValueError("mvg_evidence_request_changed_after_preflight")
                number = self.next_attempt()
                workspace = self.candidate_root / "capability-append" / f"call-{number}"
                self.validate_envelope(self.root, self.prepared, self.state)
                output, execution = self.invoke_factory(workspace)(text, number, output_name=name,
                    output_schema_path=workspace / "output-schema.json", output_schema=output_schema,
                    before_dispatch=lambda request_identity=None: call("evidence-" + phase, request_identity))
                self.owner.validate_output_schema(output, workspace / "output-schema.json")
                audit = self.owner.parse_model_json(output)
                execution = dict(execution, output_sha256=self.owner.file_sha(output), audit_sha256=self.owner.canonical_sha(audit))
                errors = self.owner.audit_errors(plan, batch, audit) + self.owner.audit_execution_errors(batch, audit, execution)
                self.owner.atomic_json(workspace / "evidence-execution.json", execution)
                if errors:
                    raise ValueError("mvg_evidence_audit_invalid:" + ";".join(errors))
                transport["audits"].append({"audit": audit, "execution": execution})
            self.owner.atomic_json(path, transport)
        return transport

    def request(self, scope, base, prior, issue, context, call):
        payload = self.owner.complete_scope_context(self.prepared, scope, base, prior)
        from _mvg_global_audit import reopen_context
        directive = reopen_context(self.state, scope)
        if directive:
            payload["reopen_context"] = directive
        schema = self.owner.compact_schema(self.owner.append_output_schema(self.state, scope, base, self.prepared,
            evidence_paths=[row["path"] for row in payload.get("evidence", []) if row.get("status") != "not_prepared"]))
        payload.update(accepted_proposal=base, repair_proposal=prior, hard_issue=issue,
                       planning_scope=self.state.get("planning_scope"))
        instruction = (
            "Generate only this Capability's MVG increment. The selected Capability is the primary input; "
            "all other objects are supporting evidence. Return the strict schema JSON. A flow may span "
            "Capabilities. Extend shared flows when useful, preserve all accepted coverage rows, tests, "
            "handoffs and outcomes. Do not enumerate tasks as APIs. Provide real runtime boundaries, "
            "testable success/failure/recovery assertions and producer/consumer roles. Planned tests and "
            "entrypoints are obligations, never runtime proof. Account exactly once for each new Requirement "
            "in this scope. Other Requirements are context, not additional coverage. Return requirement_route_memberships "
            "for every new (requirement_id, flow_id) pair in the cumulative Requirement scope, each with its own "
            "nonempty observable_role. A Requirement may participate in several flows; preserve accepted pair roles "
            "and its unique coverage owner. Do not repeat accepted coverage rows. "
            "For accounting-protocol runs also return requirement_verification for exactly the new Requirement IDs, "
            "copying coverage owner/disposition/authority fields with evidence_ids. Return requirement_evidence "
            "with unique (requirement_id,evidence_id), kind, source_ref, covered_behavior, flow_ids and test_ids. "
            "Evidence may support accepted Requirements without replacing their verification rows. "
            "implementation_reference never satisfies verification; verification_record needs an explicit frozen "
            "passed record with matching behavior and scope; runtime_acceptance needs a formal bound MVG receipt. "
            "Use empty evidence_ids when proof is absent; never self-report satisfied or runtime_verified. "
            "flow, other_verification, deferred and source_gap are distinct dispositions; retain reviewed authority. "
            "Existing-manifest flows/tests remain cumulative; an explicit change_reviews authority is required for semantic "
            "membership additions to frozen flows. Do not modify another Capability's accepted mapping. "
            "Report true missing upstream semantics in gaps, never invent evidence. Repairs change only "
            "the current issue and necessary dependencies, preserve other valid increment rows. No tools.\n")
        prompt, transport = self.input_prompt(payload, instruction, schema, "segments/capability-append.json",
                                        "inspect", context, call)
        number = self.next_attempt()
        workspace = self.candidate_root / "capability-append" / f"call-{number}"
        self.validate_envelope(self.root, self.prepared, self.state)
        output, execution = self.invoke_factory(workspace)(prompt, number,
            output_name="segments/capability-append.json", output_schema_path=workspace / "output-schema.json",
            output_schema=schema, before_dispatch=lambda request_identity=None: call("generate" if issue is None else "repair", request_identity))
        self.owner.validate_output_schema(output, workspace / "output-schema.json")
        delta = self.owner.parse_model_json(output)
        self.owner.atomic_json(workspace / "generation-execution.json", execution)
        if transport is not None:
            self.owner.atomic_json(workspace / "evidence-transport.json", transport)
        return delta

    def machine(self, scope, base, proposal):
        validation = self.pm.validate_proposal(self.root, self.state, proposal,
            append_requirement_ids=set(scope["cumulative_requirement_ids"]))
        issues = self.owner.machine_validation_issues(validation, scope, proposal)
        coverage = {row["requirement_id"] for row in proposal.get("coverage_table", [])}
        expected = set(scope["cumulative_requirement_ids"])
        if coverage != expected:
            rows = [row.get("requirement_id") for row in proposal.get("coverage_table", [])]
            duplicate = sorted({rid for rid in rows if rows.count(rid) > 1})
            issues.append({"code": "append_requirement_accounting_incomplete", "path": "coverage_table",
                "detail": {"requirement_ids": sorted(expected - coverage) + duplicate}})
        if self.baseline:
            from update_mvg_baseline import apply_delta
            try:
                apply_delta(self.baseline, self.pm.build_delta(self.baseline, proposal), root=self.root, validate_final=True)
            except (ValueError, KeyError, TypeError) as exc:
                issues.append({"code": "append_cumulative_delta_invalid", "path": "manifest", "detail": str(exc)})
        return issues

    def semantic(self, scope, base, proposal, call, context):
        projection, required = self.owner.review_projection(scope, base, proposal)
        schema = self.pm.semantic_review_output_schema(state=self.state, proposal=projection)
        from _mvg_global_audit import reopen_context
        directive = reopen_context(self.state, scope)
        if directive:
            variants = [{"type": "object", "properties": {
                "conflict_id": {"type": "string", "const": issue["id"]},
                "plan_sha256": {"type": "string", "const": directive["plan"]["sha256"]},
                "verdict": {"type": "string", "enum": ["resolved", "blocked"]},
                "rationale": {"type": "string", "minLength": 1}},
                "required": ["conflict_id", "plan_sha256", "verdict", "rationale"], "additionalProperties": False}
                for issue in directive["conflicts"] if issue["id"] in directive["resolution_required_conflict_ids"]]
            schema["properties"]["reopen_reviews"] = {"type": "array", "items": {"anyOf": variants} if variants else {
                "type": "object", "properties": {}, "required": [], "additionalProperties": False},
                "minItems": len(variants), "maxItems": len(variants)}
            schema["required"].append("reopen_reviews")
        if not projection["coverage_table"]:
            schema["properties"]["requirement_reviews"]["maxItems"] = 0
        schema = self.owner.compact_schema(schema)
        payload = self.owner.complete_scope_context(self.prepared, scope, base, proposal)
        if directive:
            payload["reopen_context"] = directive
        payload.update(proposal=projection, accepted_proposal=base)
        if scope["capability_id"] not in self.known_inspect_batches:
            inspection = self.owner.complete_scope_context(self.prepared, scope, base)
            inspection.update(accepted_proposal=base, planning_scope=self.state.get("planning_scope"))
            if directive:
                inspection["reopen_context"] = directive
            self.known_inspect_batches[scope["capability_id"]] = self.owner.restore_inspection_cost(self.candidate_root, context, inspection)
        instruction = (
            "Independently check this Capability increment and every affected cross-Capability handoff. "
            "The selected Capability is the primary input. Check Requirement meaning, producer/consumer "
            "roles, observable outcomes, failures/recovery, ownership, test/entrypoint feasibility, "
            "preservation of accepted mappings and source-backed cumulative changes. Unchanged predecessors "
            "are context; do not demand missing future Capability coverage. The output schema binds exact "
            "accounting and proposal identity. Review exactly each supplied coverage row and projected flow. "
            "Accept concrete planned implementation obligations without claiming runtime success. Block only "
            "real hard issues and describe each precise repair in its row. If reopen_context is present, "
            "independently check each source-bound declared contradiction against this replacement and its "
            "accepted predecessor, and return one explicit reopen_reviews resolution for each ID in "
            "resolution_required_conflict_ids. Earlier scopes must not certify future Capability replacements. "
            "Source authority is immutable; an unresolved authority contradiction must remain blocked. "
            "Return complete review JSON, "
            "repair_action=none for accepted rows. Do not edit the proposal. No tools.\n")
        prompt, transport = self.input_prompt(payload, instruction, schema, "segments/capability-review.json",
                                        "review", context, call)
        number = self.next_attempt()
        workspace = self.candidate_root / "capability-append" / f"call-{number}"
        self.validate_envelope(self.root, self.prepared, self.state)
        output, execution = self.invoke_factory(workspace)(prompt, number,
            output_name="segments/capability-review.json", output_schema_path=workspace / "output-schema.json",
            output_schema=schema, before_dispatch=lambda request_identity=None: call("semantic", request_identity))
        self.owner.validate_output_schema(output, workspace / "output-schema.json")
        proof = self.owner.parse_model_json(output)
        shape = self.pm.validate_review_shape(self.state, projection, proof, requirement_ids=required,
                                        flow_ids={row["id"] for row in projection["manifest_candidate"]["flows"]},
                                        check_identity=True, check_accounting=True)
        if shape:
            raise ValueError("capability_review_output_invalid:" + ";".join(shape))
        receipt = execution.get("receipt", {})
        bound_execution = {"runner_info": execution.get("backend_info", {}), "receipt": receipt,
            "analysis_identity_sha256": self.state["analysis_identity_sha256"], "proposal_sha256": self.owner.canonical_sha(projection),
            "semantic_review_sha256": self.owner.canonical_sha(proof), "output_sha256": self.owner.file_sha(output)}
        exec_errors = self.review_execution_errors(self.state, projection, bound_execution, proof)
        if exec_errors:
            raise ValueError("capability_review_execution_invalid:" + ";".join(exec_errors))
        issues = self._semantic_issues(self.state, projection, proof, required, directive, transport)
        bound_proof = {"projection": projection, "required_requirement_ids": sorted(required), "review": proof}
        if directive:
            bound_proof["reopen_context"] = directive
        if transport is not None:
            bound_proof["evidence_transport"] = transport
        return {"issues": issues, "proof": bound_proof, "execution": bound_execution}

    def _semantic_issues(self, review_state, projection, proof, required, directive, transport):
        from _mvg_global_audit import reopen_review_errors
        errors = self.semantic_review_errors(review_state, projection, proof, self.semantics, required)
        if directive:
            errors.extend(reopen_review_errors(directive, proof))
        specific = [code for code in errors if code.startswith("semantic_review_blocked:")]
        if specific:
            errors = [code for code in errors if code != "semantic_review_not_approved"]
        issues = []
        for code in errors:
            detail = "; ".join(proof.get("findings", []))
            intent = {}
            if code.startswith("semantic_review_blocked:"):
                _, family, identifier = code.split(":", 2)
                row = next((row for row in proof.get(family, []) if row.get("requirement_id", row.get("flow_id")) == identifier), {})
                detail = str(row.get("rationale", detail))
                intent["repair_action"] = str(row.get("repair_action") or "repair_sections")
            issues.append({"code": code, "path": "semantic-review", "detail": detail,
                           "findings": self.owner.deepcopy(proof.get("findings", [])), **intent})
        if transport is not None:
            for record in transport["audits"]:
                for row in record["audit"]["reports"].values():
                    for conflict in row["hard_issues"]:
                        family = "requirement_reviews" if conflict["requirement_ids"] else "flow_reviews"
                        for identifier in conflict["requirement_ids"] or conflict["flow_ids"]:
                            issues.append({"code": "semantic_review_blocked:" + family + ":" + identifier,
                                           "path": "semantic-review", "detail": conflict["detail"],
                                           "repair_action": "repair_sections"})
        return issues

    def final_machine(self, proposal):
        # Recheck after the final model dispatch as well as before each call.
        # Sources may drift while the last semantic response is being written.
        try:
            self.validate_envelope(self.root, self.prepared, self.state)
        except ValueError as exc:
            # The append engine treats returned issues as a terminal admission
            # result.  Do not leak a freshness exception past the ledger: the
            # candidate must be recorded as blocked, with its receipt intact.
            return ["input_freshness_blocked:" + str(exc)]
        if self.scope_index is not None:
            return self.machine(self.scopes[-1], self.seed, proposal)
        return self.pm.candidate_admission_errors(self.root, self.state, proposal)
