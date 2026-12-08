"""Execute and recover the ledger for Capability-local append runs."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class AppendCallbacks:
    propose: Any
    machine: Any
    semantic: Any
    final_machine: Any
    before_call: Any
    checkpoint: Any
    repair_check: Any
    merge: Any
    preserve: Any
    replacement: Any
    resume_propose_attempt: Any
    repairability: Any
    machine_repair_check: Any
    prepare_repair_origin: Any


@dataclass
class _Attempt:
    current: dict
    issue: Any
    earlier_attempts: dict
    pending: Any
    stage: str = "generate"
    before_invocations: int = 0
    proposal: Any = None
    delta: Any = None
    gate: Any = None
    issues: Any = None


class CapabilityAppendRun:
    def __init__(self, owner: Any, workspace: Path, *, scopes: list, seed: dict,
                 identity: str, callbacks: AppendCallbacks, invocation_limit: int,
                 fail_execution_closed: bool) -> None:
        self.owner = owner
        self.scopes = scopes
        self.seed = seed
        self.identity = identity
        self.callbacks = callbacks
        self.invocation_limit = invocation_limit
        self.fail_execution_closed = fail_execution_closed
        workspace.mkdir(parents=True, exist_ok=True)
        self.path = workspace / "append-ledger.json"
        binding = owner.canonical_sha({"identity": identity, "scopes": scopes, "seed": seed})
        self.ledger = owner.load_json(self.path, None)
        if self.ledger is None:
            self.ledger = {"binding": binding, "status": "generating", "order": [s["capability_id"] for s in scopes],
                           "completed": [], "records": [], "restarts": [], "total_invocations": 0,
                           "accepted": owner.deepcopy(seed), "current": None}
        if self.ledger.get("binding") != binding:
            raise ValueError("Capability append input identity changed")

    def persist(self) -> None:
        self.owner.atomic_json(self.path, self.ledger)
        if self.callbacks.checkpoint:
            self.callbacks.checkpoint(self.owner.deepcopy(self.ledger))

    def call(self, phase, request_identity=None):
        ledger = self.ledger
        if ledger["total_invocations"] >= self.invocation_limit:
            raise self.owner.AppendBudgetExhausted("capability_append_invocation_budget_exhausted")
        reservation = None
        before_call = self.callbacks.before_call
        if before_call:
            reservation = (before_call(phase, request_identity=request_identity)
                           if request_identity is not None else before_call(phase))
        ledger["total_invocations"] += 1
        ledger.setdefault("calls", []).append({"number": ledger["total_invocations"], "phase": phase,
                                               "capability_id": ledger["current"]["capability_id"],
                                               "context": ledger["current"]["context"]})
        if isinstance(reservation, dict):
            ledger["calls"][-1]["reservation_id"] = reservation["reservation_id"]
        self.persist()
        return ledger["total_invocations"]

    def _verify_accepted(self) -> None:
        m, ledger, scopes = self.owner, self.ledger, self.scopes
        accepted = m.deepcopy(self.seed)
        for index, record in enumerate(ledger["records"]):
            if index >= len(scopes) or record.get("scope") != scopes[index]:
                raise ValueError("Capability append accepted order changed")
            if record.get("base_sha256") != m.canonical_sha(accepted):
                raise ValueError("Capability append accepted base changed")
            rebuilt = self.callbacks.merge(accepted, record["delta"], scopes[index])
            if record.get("proposal_sha256") != m.canonical_sha(rebuilt):
                raise ValueError("Capability append accepted proposal changed")
            if record.get("record_sha256") != m.canonical_sha({k: v for k, v in record.items() if k != "record_sha256"}):
                raise ValueError("Capability append accepted review changed")
            issues = self.callbacks.machine(scopes[index], accepted, rebuilt)
            if issues:
                raise ValueError("Capability append accepted accounting invalid:" + str(issues))
            accepted = rebuilt
        if accepted != ledger["accepted"] or ledger["completed"] != ledger["order"][:len(ledger["records"])]:
            raise ValueError("Capability append checkpoint changed")

    def run(self) -> dict:
        ledger, m = self.ledger, self.owner
        self._verify_accepted()
        if ledger["status"] in {"retired", "blocked"}:
            return ledger
        if ledger["status"] == "paused":
            ledger["status"] = "generating"
        try:
            for index in range(len(ledger["records"]), len(self.scopes)):
                if not self._run_scope(self.scopes[index]):
                    return ledger
            errors = self.callbacks.final_machine(ledger["accepted"])
            ledger.update(status="blocked" if errors else "admitted", errors=errors)
            if not errors:
                ledger["proof"] = {"schema_version": m.PROOF_SCHEMA, "analysis_identity_sha256": self.identity,
                    "proposal_sha256": m.canonical_sha(ledger["accepted"]), "verdict": "approved", "findings": [],
                    "seed": self.seed, "scopes": self.scopes, "records": ledger["records"],
                    "final_machine_status": "passed"}
            self.persist()
        except m.AppendBudgetExhausted:
            ledger.update(status="retired", errors=[{"code": "capability_append_invocation_budget_exhausted"}])
            self.persist()
        return ledger

    @staticmethod
    def _new_context(scope, number):
        return {"capability_id": scope["capability_id"], "context": number, "issue": None,
                "issue_attempts": {}, "proposal": None, "delta": None}

    @staticmethod
    def _review_only(issue, current):
        return bool(issue and issue.get("code") == "append_semantic_execution_invalid"
                    and current["proposal"] is not None)

    def _run_scope(self, scope) -> bool:
        ledger, m = self.ledger, self.owner
        current = ledger.get("current")
        if current is None:
            current = ledger["current"] = self._new_context(scope, 1)
        if current["capability_id"] != scope["capability_id"]:
            raise ValueError("Capability append current scope changed")
        while True:
            attempt = self._prepare(scope, current)
            if attempt is None:
                return False
            current = attempt.current
            try:
                if not self._evaluate(scope, attempt):
                    return False
            except m.SlicePauseRequested:
                self._pause(attempt)
                return False
            except (m.AppendBudgetExhausted, m.RunBudgetExhausted):
                raise
            except (OSError, RuntimeError, ValueError) as exc:
                if not self._record_execution_error(scope, attempt, exc):
                    return False
            if not attempt.issues:
                self._admit(scope, attempt)
                return True
            self._record_issues(scope, attempt)

    def _prepare(self, scope, current):
        m, ledger, hooks = self.owner, self.ledger, self.callbacks
        pending = current.get("pending_semantic")
        resume_semantic = isinstance(pending, dict)
        resumed_generate = bool(not resume_semantic and current.get("paused_in_generate"))
        issue = m.deepcopy(current.get("issue")) if resume_semantic else current["issue"]
        attempt = _Attempt(current, issue, m.deepcopy(current["issue_attempts"]), pending if resume_semantic else None)
        if not resume_semantic:
            if issue and not resumed_generate and not self._prepare_repair(scope, attempt):
                return None
            current = attempt.current
            if not resumed_generate or "propose_start_call" not in current:
                current["propose_start_call"] = ledger["total_invocations"]
        else:
            attempt.delta = m.deepcopy(pending["delta"])
            attempt.proposal = hooks.merge(ledger["accepted"], attempt.delta, scope)
            if m.canonical_sha(attempt.proposal) != m.canonical_sha(pending["proposal"]):
                raise ValueError("Capability append paused semantic proposal changed")
            if hooks.prepare_repair_origin is not None and not self._review_only(issue, current):
                hooks.prepare_repair_origin(scope, ledger["accepted"], m.deepcopy(pending.get("prior_proposal")),
                                            m.deepcopy(pending.get("repaired_issue")), current["context"])
            attempt.stage = "semantic"
        self.persist()
        attempt.before_invocations = ledger["total_invocations"]
        return attempt

    def _prepare_repair(self, scope, attempt) -> bool:
        m, hooks, ledger = self.owner, self.callbacks, self.ledger
        current, issue = attempt.current, attempt.issue
        key = m.issue_key(issue)
        locally_repairable = True if hooks.repairability is None else hooks.repairability(
            m.deepcopy(current["proposal"]), m.deepcopy(issue))
        if type(locally_repairable) is not bool:
            raise ValueError("append_repairability_boolean_required")
        if hooks.resume_propose_attempt is not None:
            resumed = hooks.resume_propose_attempt(m.deepcopy(current), m.deepcopy(ledger))
            if type(resumed) is not bool:
                raise ValueError("append_resume_propose_attempt_boolean_required")
            if resumed:
                # A typed owner claims only an already counted, partially executed attempt.
                return True
        if locally_repairable and current["issue_attempts"].get(key, 0) < 3:
            current["issue_attempts"][key] = current["issue_attempts"].get(key, 0) + 1
            return True
        return self._restart(scope, attempt, key, locally_repairable)

    def _restart(self, scope, attempt, key, locally_repairable) -> bool:
        ledger, current, replacement = self.ledger, attempt.current, self.callbacks.replacement
        if not locally_repairable and replacement is None:
            ledger.update(status="retired", errors=[{"code": "append_unrepairable_business_issue"}])
            self.persist()
            return False
        if replacement is not None:
            approval = replacement(context=current["context"] + 1, issue=key)
            if approval is None:
                ledger.update(status="retired", errors=[{"code": "append_replacement_rounds_exhausted"}])
                self.persist()
                return False
            ledger.setdefault("replacement_reservations", []).append(approval)
        ledger["restarts"].append({"capability_id": scope["capability_id"],
            "context": current["context"], "issue_id": key,
            "repair_attempts": current["issue_attempts"].get(key, 0),
            **({"reason": "unrepairable_business_issue"} if not locally_repairable else {})})
        attempt.current = ledger["current"] = self._new_context(scope, current["context"] + 1)
        attempt.issue, attempt.earlier_attempts = None, {}
        return True

    def _evaluate(self, scope, attempt) -> bool:
        m, hooks, ledger = self.owner, self.callbacks, self.ledger
        current, issue, accepted = attempt.current, attempt.issue, ledger["accepted"]
        if attempt.pending is None:
            review_only = self._review_only(issue, current)
            if review_only:
                attempt.proposal, attempt.delta = m.deepcopy(current["proposal"]), m.deepcopy(current["delta"])
            else:
                attempt.delta = hooks.propose(scope, m.deepcopy(accepted), m.deepcopy(current["proposal"]),
                                        m.deepcopy(issue), current["context"], self.call)
                attempt.proposal = hooks.merge(ledger["accepted"], attempt.delta, scope)
            current.pop("paused_in_generate", None)
            current.pop("propose_start_call", None)
            preservation = hooks.preserve(ledger["accepted"], attempt.proposal)
            issues = preservation + hooks.machine(scope, ledger["accepted"], attempt.proposal)
            if any(str(row.get("code", "")).startswith("requirement_source_gap:") for row in issues):
                ledger.update(status="blocked", errors=m.deepcopy(issues))
                current.update(proposal=attempt.proposal, delta=attempt.delta, issues=issues)
                self.persist()
                return False
            rejection = []
            if issue and current["proposal"] is not None and not review_only:
                rejection = self._repair_rejections(scope, attempt, issues, preservation)
        else:
            issues = hooks.preserve(accepted, attempt.proposal) + hooks.machine(scope, ledger["accepted"], attempt.proposal)
            rejection = m.deepcopy(attempt.pending.get("rejection", []))
        if not issues and not rejection:
            issues = self._review(scope, attempt, rejection)
        current.pop("pending_semantic", None)
        if rejection:
            ledger.setdefault("rejected_repairs", []).append({"capability_id": scope["capability_id"],
                "context": current["context"], "invocations": ledger["total_invocations"], "errors": rejection})
            attempt.proposal, attempt.delta = m.deepcopy(current["proposal"]), m.deepcopy(current["delta"])
            issues = m.deepcopy(current.get("issues") or [issue])
        attempt.issues = issues
        return True

    def _repair_rejections(self, scope, attempt, issues, preservation):
        m, hooks, ledger = self.owner, self.callbacks, self.ledger
        old = attempt.current["proposal"]
        old_preservation = hooks.preserve(ledger["accepted"], old)
        old_machine = hooks.machine(scope, ledger["accepted"], old)
        rejection = []
        if hooks.machine_repair_check is None:
            if {m.issue_key(row) for row in issues} - {m.issue_key(row) for row in old_preservation + old_machine}:
                rejection.append("repair_new_machine_issue")
        else:
            # A machine witness can never exempt attempt weakened predecessor.
            if {m.issue_key(row) for row in preservation} - {m.issue_key(row) for row in old_preservation}:
                rejection.append("repair_new_preservation_issue")
            errors = hooks.machine_repair_check(m.deepcopy(old), m.deepcopy(attempt.proposal))
            if type(errors) is not list or any(type(error) is not str or not error for error in errors):
                raise ValueError("append_machine_repair_errors_required")
            rejection += errors
        if hooks.repair_check:
            rejection += hooks.repair_check(old, attempt.proposal, attempt.issue, scope=scope)
        return rejection

    def _review(self, scope, attempt, rejection):
        m, ledger, current = self.owner, self.ledger, attempt.current
        attempt.stage = "semantic"
        if attempt.pending is None:
            current["pending_semantic"] = {
                "proposal": m.deepcopy(attempt.proposal), "delta": m.deepcopy(attempt.delta), "rejection": m.deepcopy(rejection),
                "prior_proposal": m.deepcopy(current["proposal"]), "repaired_issue": m.deepcopy(attempt.issue),
                "semantic_start_call": ledger["total_invocations"],
            }
            self.persist()
        attempt.gate = self.callbacks.semantic(scope, ledger["accepted"], attempt.proposal, self.call, current["context"])
        issues = attempt.gate.get("issues", [])
        if (attempt.issue and attempt.issue.get("path") == "semantic-review"
                and {m.issue_key(row) for row in issues} - {m.issue_key(row) for row in current.get("issues", [])}):
            rejection.append("repair_new_semantic_issue")
        return issues

    def _pause(self, attempt) -> None:
        ledger, current = self.ledger, attempt.current
        if attempt.pending is None and attempt.stage == "generate":
            start_call = current.get("propose_start_call", attempt.before_invocations)
            if ledger["total_invocations"] == start_call:
                if attempt.issue:
                    current["issue_attempts"] = attempt.earlier_attempts
                current.pop("paused_in_generate", None)
                current.pop("propose_start_call", None)
            else:
                current["paused_in_generate"] = True
        ledger["status"] = "paused"
        self.persist()

    def _record_execution_error(self, scope, attempt, exc) -> bool:
        ledger, m, current = self.ledger, self.owner, attempt.current
        current.pop("pending_semantic", None)
        current.pop("paused_in_generate", None)
        current.pop("propose_start_call", None)
        from plan_mvg import classify_review_error

        if "mvg_stage_cost_budget_insufficient" in str(exc):
            ledger.update(status="blocked", errors=[{
                "code": "append_stage_cost_budget_insufficient", "path": "stage-costs", "detail": str(exc)}])
        elif (any(code in str(exc) for code in ("runner_input_too_large", "runner_context_budget_exceeded"))
              or attempt.before_invocations == ledger["total_invocations"]):
            ledger.update(status="blocked", errors=[{"code": "append_input_preparation_failed", "detail": str(exc)}])
        elif self.fail_execution_closed:
            ledger.update(status="blocked", errors=[{"code": "append_execution_failure", "stage": attempt.stage,
                "error_type": classify_review_error(exc), "detail": str(exc)[:2000]}])
        else:
            execution_issue = {"code": "append_semantic_execution_invalid" if attempt.stage == "semantic" else "append_execution_or_output_invalid",
                               "path": "model", "error_type": classify_review_error(exc), "detail": str(exc)[:2000]}
            ledger.setdefault("execution_errors", []).append({"capability_id": scope["capability_id"],
                "context": current["context"], "invocations": ledger["total_invocations"],
                "stage": attempt.stage, "issue": execution_issue})
            pending_hard_issue = attempt.issue and attempt.issue.get("code") not in {
                "append_semantic_execution_invalid", "append_execution_or_output_invalid"}
            if attempt.stage != "semantic" or pending_hard_issue:
                attempt.delta, attempt.proposal = m.deepcopy(current["delta"]), m.deepcopy(current["proposal"])
            attempt.issues = m.deepcopy(current.get("issues") or [attempt.issue]) if pending_hard_issue else [execution_issue]
            return True
        self.persist()
        return False

    def _admit(self, scope, attempt) -> None:
        m, ledger = self.owner, self.ledger
        record = {"scope": m.deepcopy(scope), "context": attempt.current["context"],
                  "base_sha256": m.canonical_sha(ledger["accepted"]),
                  "proposal_sha256": m.canonical_sha(attempt.proposal), "delta": attempt.delta,
                  "proof": attempt.gate["proof"], "execution": attempt.gate["execution"]}
        record["record_sha256"] = m.canonical_sha(record)
        ledger["records"].append(record)
        ledger["accepted"] = attempt.proposal
        ledger["completed"].append(scope["capability_id"])
        ledger["current"] = None
        self.persist()

    def _record_issues(self, scope, attempt) -> None:
        m, ledger, current = self.owner, self.ledger, attempt.current
        # Preserve the current issue across reordering so the repair count stays bound.
        current["issue"] = next((row for row in attempt.issues if attempt.issue and m.issue_key(row) == m.issue_key(attempt.issue)), attempt.issues[0])
        current.update(proposal=attempt.proposal, delta=attempt.delta, issues=attempt.issues)
        ledger.setdefault("issue_events", []).append({"capability_id": scope["capability_id"],
            "context": current["context"], "invocations": ledger["total_invocations"],
            "issues": m.deepcopy(attempt.issues), "issue_attempts": m.deepcopy(current["issue_attempts"])})
        self.persist()
