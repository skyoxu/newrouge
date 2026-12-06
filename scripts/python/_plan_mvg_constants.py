"""Constants, exception types, locks, and basic run helpers for plan_mvg."""

from __future__ import annotations

import datetime as dt
import shutil
import threading
from pathlib import Path
from typing import Any

from _plan_mvg_runtime import pm


RUN_SCHEMA = "newrouge.mvg-planning-run.v1"


PROPOSAL_SCHEMA = "newrouge.mvg-planning-proposal.v1"


SUPPORTED_LLM_BACKENDS = {"codex-cli", "gemini-cli", "openai-api", "copilot-cli"}


DEFAULT_RUN_ROOT = Path("logs/ci/mvg-planning")


FORMAL_TRACE_ROOT = Path("docs/testing/mvg/planning")


TASK_VIEWS = (
    Path(".taskmaster/tasks/tasks_back.json"),
    Path(".taskmaster/tasks/tasks_gameplay.json"),
)


SOURCE_MANIFEST = Path("logs/ci/task-generation/source-manifest.v1.json")


LEDGER = Path("logs/ci/task-generation/source-blocks.v1.json")


SEMANTICS = Path("logs/ci/task-generation/semantic-requirements.v1.json")


MVG_REVIEW_ATTEMPT_LIMIT = 10


MVG_ERROR_MESSAGE_LIMIT = 2000


MVG_REVIEW_WORKSPACE_LIMIT = 850_000


MVG_REVIEW_EVIDENCE_EXCERPT_CHARS = 2400


MVG_CANDIDATE_LABELS = ("candidate-1", "candidate-2", "candidate-3")


MVG_SELECTION_SCHEMA = "newrouge.mvg-selection-review.v1"


MVG_SELECTION_ATTEMPT_LIMIT = 3


MVG_REPAIR_ATTEMPT_LIMIT = 3


MVG_CANDIDATE_ATTEMPT_LIMIT = 64


MVG_CANDIDATE_INVOCATION_LIMIT = 64


MVG_REPLACEMENT_ROUND_LIMIT = 3


RESTRICTED_PATCH_KEYS = {"coverage_additions", "flow_updates", "handoff_updates", "entrypoint_additions"}


PATCH_IDENTITY_KEYS = {"schema_version", "analysis_identity_sha256"}


SEGMENT_SCHEMA = "newrouge.mvg-planning-segment.v1"


PROMPT = """You are planning cumulative MVG integration scope after Capability planning.

Read every file under analysis-input/. `capabilities.v1.json` is the explicit and exclusive Capability SSoT for this run: use only its Capability IDs, titles, boundaries, and Requirement membership. Do not create, rename, merge, split, or infer Capabilities from the GDD, task views, tests, contracts, or an existing MVG manifest. Those other files are auxiliary evidence for journey semantics, ownership, implementation, and verification only. The exact Capability file must not be modified. `coverage-skeleton.json` is a non-droppable ledger: every active delivery Requirement must remain represented; you must not delete or silently omit its rows. Authoritative design semantics remain the GDD/source and reviewed Requirements, but they cannot override the selected Capability version's membership. Existing task/Acceptance/contracts/tests and an existing manifest, when present, are evidence.

Return JSON only with schema_version = "newrouge.mvg-planning-proposal.v1".
Required fields:
- schema_version
- analysis_identity_sha256 (copy from analysis-input/analysis-index.json)
- planning_status: draft | ready_for_validation
- manifest_candidate: one complete newrouge.mvg-integration.v1 document
- coverage_table
- entrypoints
- gaps
- manual_obligations
- change_reviews
- retirement_reviews
- coverage_review
- notes

Design flows from player goals, triggers, actions, cross-system state changes, observable outcomes, failure/recovery and real handoffs. A flow may span many Capabilities and a Capability may participate in many flows. Do not create one flow per Capability mechanically.

Every flow in manifest_candidate may use additional requirement_ids and capability_refs fields for traceability. task_ids and handoff producer/consumer/owner must be real Taskmaster IDs. contract_ref must refer to an existing repository contract; if no real contract exists, record a gap and keep planning_status=draft rather than inventing one.

entrypoints rows use status existing_verified or planned. existing_verified must point to an input file actually present in references/ or sources/. planned must name a real owner_task plus target path/symbol, inputs, state, assertions and implementation acceptance; it must not claim the file exists.

For every handoff success/failure/recovery assertion, explicitly identify the producer request data, the consumer-observable result or failure signal, and the owned state transition that makes the assertion testable. Request/contract data alone is not proof of completion. A success-only input cannot exercise the failure branch. Explain how prepared recovery/retry/permission fields constrain the consumer's result and recovery state. A planned owned entrypoint may specify a proposed result callback or failure input as an implementation obligation, but must label it planned rather than invent an existing contract member. If an actual required contract or upstream semantic decision is missing, retain a genuine gap. Make these relationships explicit in inputs, state, assertions and implementation_acceptance so the independent reviewer can verify the whole handoff.

Preserve the source-specified producer/consumer system roles for every required interaction and map each role to its real owning Task ID. Task IDs identify owners; they do not replace distinct services, terminals, UI surfaces or domain consumers named by the source. One task may own more than one such role, so do not collapse a required internal system boundary merely because its roles share a task. State which system sends which contract/request/result, which receiving system consumes it, and the receiving system's observable state change. Make the same named producer-to-consumer interaction explicit in the flow/handoff, owned entrypoints and planned test scenarios/assertions; generic producer/consumer task labels alone cannot substantiate domain-integration evidence. Preserve source roles without inventing new components or existing implementations.

Tests may be planned or implemented using the existing MVG schema. implemented means implementation exists in the prepared references/ or sources/, not passed. Every claimed existing source, contract, entrypoint, verification or reviewed authority must also be readable in this fixed bundle. If missing, report the dependency so the operator can prepare a new run with --evidence-ref; never validate a newly read repository file outside the prepared input. Do not set runtime_verified and do not claim any plan validation is a runtime run.
Reserve gaps for unresolved upstream design, Requirement, ownership, Acceptance or required real-contract evidence. A correctly specified planned entrypoint/test is a future implementation obligation, not an upstream gap. Missing runtime execution is expected at this planning stage, not a gap. Record those boundaries in notes/manual_obligations and keep the entrypoint/test state planned. Use planning_status=ready_for_validation with gaps=[] when all upstream evidence and planning obligations are complete; use draft for a genuine unresolved upstream gap. Never erase or disguise a genuine gap just to make validation pass.
When an existing manifest is present, preserve old flow/test IDs and obligations unless an explicit reviewed specification supports update/retire/coverage weakening. Provide those reviews in change_reviews / retirement_reviews / coverage_review.

coverage_table must account for EVERY active delivery-relevant Requirement. Start from coverage-skeleton.json and preserve every row; assign flow_id and rationale without deleting rows. Every flow row requires requirement_id, capability_ref, integer task_id, flow_id, and a nonempty string field named rationale, consistent with both the flow's requirement_ids/capability_refs/task_ids and the actual Requirement-to-Capability and Requirement-to-Task membership. Use the literal JSON key rationale, not coverage_rationale or reason. Other verification rows require disposition=other_verification, sink_id from the Requirement's non_task_sinks, verification_ref to an existing prepared file and rationale. Deferred rows require disposition=deferred and the same resolvable authority_ref/authority_review contract used for baseline weakening. Never leave coverage_table empty. entrypoint-skeleton.json is intentionally empty: derive executable entrypoints from real Capability journey boundaries, not Task enumeration. Task IDs are evidence owners, not runtime API obligations. A test or governance task remains verification/review evidence even when referenced by a legacy handoff. Do not convert data-only contracts into executable APIs. Evidence-only owners do not need entrypoints; a flow with runtime handoffs still needs real executable boundary evidence, checked by independent semantic review.
"""


class MVGSegmentRoutingError(ValueError):
    """A bounded segment failed deterministic routing and remains repairable."""

    def __init__(self, message: str, issues: list[dict[str, str]] | None = None) -> None:
        super().__init__(message)
        self.issues = issues or pm.segment_route_validation_issues(message)


class MVGRoutingSourceGapError(MVGSegmentRoutingError):
    """The model explicitly reported a missing non-runtime evidence source."""

    def __init__(self, gaps: list[str]) -> None:
        self.gaps = list(gaps)
        super().__init__("routing_source_evidence_missing:" + ";".join(self.gaps), [
            {"code": "routing_source_gap:" + gap.split(":", 1)[0], "path": "routing", "detail": gap}
            for gap in self.gaps])


class MVGGenerationStoppedError(RuntimeError):
    """Stop new model work when a sibling has failed execution."""


class MVGReviewAttemptBudgetError(ValueError):
    """Terminal review retry error carrying the diagnostic that exhausted retries."""

    def __init__(self, *, error_type: str, attempts_used: int, attempt_limit: int, last_error: str):
        self.error_type = error_type
        self.attempts_used = attempts_used
        self.attempt_limit = attempt_limit
        self.last_error = last_error
        super().__init__(
            "MVG independent review execution attempt budget exhausted; upstream proposal is preserved; "
            f"error_type={error_type}; attempts={attempts_used}/{attempt_limit}; "
            f"last_error={pm._compact_exception_message(last_error)}"
        )


class MVGCandidateInvocationBudgetError(RuntimeError):
    error_type = "candidate_lineage_invocation_budget_exhausted"


class MVGReviewPreparationError(ValueError):
    """Terminal deterministic review-input failure; no model attempt was made."""

    def __init__(self, *, error_type: str, last_error: str, attempt_limit: int):
        self.error_type = error_type
        self.attempts_used = 0
        self.attempt_limit = attempt_limit
        self.last_error = last_error
        super().__init__(
            "MVG independent review preparation blocked; upstream proposal is preserved; "
            f"error_type={error_type}; attempts=0/{attempt_limit}; "
            f"last_error={pm._compact_exception_message(last_error)}"
        )


_candidate_invocation_lock_guard = threading.Lock()


_candidate_invocation_locks: dict[str, threading.Lock] = {}


def _candidate_invocation_lock(path: Path) -> threading.Lock:
    """Return the process-local lock for one durable lineage counter.

    Segmented candidate generation intentionally runs independent model calls
    in parallel.  All segments still reserve from one lineage counter, so the
    read/modify/atomic-replace sequence must be serialized on Windows where
    concurrent replacement of the shared ``.tmp`` path raises WinError 32.
    """
    key = str(path.resolve())
    with pm._candidate_invocation_lock_guard:
        return pm._candidate_invocation_locks.setdefault(key, threading.Lock())


def reserve_candidate_model_invocation(candidate_root: Path, candidate: str, lineage: str,
                                       ) -> int:
    """Reserve one model call under the durable hard lineage ceiling."""
    path = candidate_root / "lineage-execution.json"
    with pm._candidate_invocation_lock(path):
        current = pm.load_json(path, {})
        if current and (current.get("candidate") != candidate or current.get("lineage") != lineage):
            raise ValueError("candidate lineage execution identity changed")
        count = int(current.get("model_invocation_count", 0) or 0)
        if count >= pm.MVG_CANDIDATE_INVOCATION_LIMIT:
            raise pm.MVGCandidateInvocationBudgetError(
                f"candidate lineage reached {pm.MVG_CANDIDATE_INVOCATION_LIMIT} model invocations")
        count += 1
        pm.atomic_json(path, {"candidate": candidate, "lineage": lineage,
                           "model_invocation_count": count})
        return count


def reserve_issue_repair(candidate_root: Path, issue: dict[str, Any]) -> int | None:
    """Reserve before a correction call; internal and outer repairs share this ledger."""
    path = candidate_root / "issue-repair-counts.json"
    key = pm.admission_issue_id(str(issue.get("code") or "issue"), str(issue.get("path") or ""))
    with pm._candidate_invocation_lock(path):
        counts = pm.load_json(path, {})
        used = int(counts.get(key, 0) or 0)
        if used >= pm.MVG_REPAIR_ATTEMPT_LIMIT:
            return None
        counts[key] = used + 1
        pm.atomic_json(path, counts)
        return used + 1


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def _run_dir(root: Path, run_id: str) -> Path:
    from _mvg_planning_boundary import safe_run_dir
    return safe_run_dir(root, run_id)


def _load_run(root: Path, run_id: str) -> tuple[Path, dict[str, Any]]:
    path = pm._run_dir(root, run_id) / "run.json"
    payload = pm.load_json(path, {})
    if payload.get("schema_version") != pm.RUN_SCHEMA:
        raise ValueError(f"missing or invalid MVG planning run: {run_id}")
    from _mvg_planning_boundary import planning_targets, reject
    if payload.get("run_id") != run_id:
        reject(root, "run_identity_changed", run_id=run_id)
    from _mvg_global_audit import assert_no_pending_reopen
    assert_no_pending_reopen(path.parent)
    if payload.get("recovery"):
        from _mvg_capability_recovery import assert_active_chain
        assert_active_chain(root, payload, path.parent)
    if payload.get("manifest_path") is not None:
        planning_targets(root, run_id, payload["manifest_path"])
    return path, payload


def _copy_file(root: Path, source: Path, bundle: Path, rel: str | None = None) -> str:
    if not source.is_file():
        raise ValueError(f"missing planning input: {source}")
    target = bundle / (rel or source.resolve().relative_to(root.resolve()).as_posix())
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)
    return pm.file_sha(target)


def _task_ids(root: Path) -> set[int]:
    from _capability_input_integrity import task_master_rows, task_master_identity
    path = root / ".taskmaster/tasks/tasks.json"
    payload = pm.load_json(path, None) if path.is_file() else {"tasks": []}
    return {
        int(task_master_identity(row))
        for row in task_master_rows(payload)
        if isinstance(row, dict) and task_master_identity(row) is not None
        and task_master_identity(row).isdigit()
    }


def _task_view_rows(root: Path) -> list[dict[str, Any]]:
    rows = []
    for path in pm.TASK_VIEWS:
        payload = pm.load_json(root / path, [])
        if isinstance(payload, list):
            rows.extend(row for row in payload if isinstance(row, dict))
    return rows


def _task_readiness(root: Path, task_ids: list[str], allow_unready: bool) -> dict[str, Any]:
    from chapter5_semantic_reconciliation import load_task_readiness
    from _planning_scope import round_scope

    scope = round_scope(root, task_ids, root / pm.LEDGER, root / pm.SEMANTICS)

    rows = []
    all_ready = not scope["errors"]
    for task_id in sorted(set(task_ids + ([scope["global_chapter5_witness"]] if scope.get("global_chapter5_witness") else []))):
        ok, payload, reason = load_task_readiness(root, task_id)
        rows.append({
            "task_id": task_id,
            "ready": bool(ok),
            "reason": reason,
            "readiness": payload.get("readiness") if isinstance(payload, dict) else None,
        })
        all_ready = all_ready and ok
    if not all_ready and not allow_unready:
        raise ValueError(
            "MVG formal planning requires current Chapter 5 readiness for the explicit task scope"
        )
    return {
        "schema_version": "newrouge.mvg-planning-readiness-summary.v1",
        "formal_ready": all_ready,
        "allow_unready_draft": bool(allow_unready),
        "tasks": rows,
        "round_scope": scope,
    }


def _reject_if_legacy_a_write_revoked(root: Path) -> None:
    pol_path = Path(root) / "docs/planning/b-route/policy.v1.json"
    if pol_path.is_file():
        from _b_route_codec import strict_json_loads
        pol_doc = strict_json_loads(pol_path.read_bytes())
        if isinstance(pol_doc, dict) and (pol_doc.get("switch_boundary") or {}).get("a_write_allowed") is False:
            raise ValueError("Legacy A planning writes are revoked by policy.v1.json (a_write_allowed=false)")

EXPORTS = ('RUN_SCHEMA', 'PROPOSAL_SCHEMA', 'SUPPORTED_LLM_BACKENDS', 'DEFAULT_RUN_ROOT', 'FORMAL_TRACE_ROOT', 'TASK_VIEWS', 'SOURCE_MANIFEST', 'LEDGER', 'SEMANTICS', 'MVG_REVIEW_ATTEMPT_LIMIT', 'MVG_ERROR_MESSAGE_LIMIT', 'MVG_REVIEW_WORKSPACE_LIMIT', 'MVG_REVIEW_EVIDENCE_EXCERPT_CHARS', 'MVG_CANDIDATE_LABELS', 'MVG_SELECTION_SCHEMA', 'MVG_SELECTION_ATTEMPT_LIMIT', 'MVG_REPAIR_ATTEMPT_LIMIT', 'MVG_CANDIDATE_ATTEMPT_LIMIT', 'MVG_CANDIDATE_INVOCATION_LIMIT', 'MVG_REPLACEMENT_ROUND_LIMIT', 'RESTRICTED_PATCH_KEYS', 'PATCH_IDENTITY_KEYS', 'SEGMENT_SCHEMA', 'PROMPT', 'MVGSegmentRoutingError', 'MVGRoutingSourceGapError', 'MVGGenerationStoppedError', 'MVGReviewAttemptBudgetError', 'MVGCandidateInvocationBudgetError', 'MVGReviewPreparationError', '_candidate_invocation_lock_guard', '_candidate_invocation_locks', '_candidate_invocation_lock', 'reserve_candidate_model_invocation', 'reserve_issue_repair', 'now', '_run_dir', '_load_run', '_copy_file', '_task_ids', '_task_view_rows', '_task_readiness', '_reject_if_legacy_a_write_revoked',)
