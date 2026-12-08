"""Observability aggregate state."""

from __future__ import annotations

from typing import Any


def _initialize_event_accumulators(_owner, self):
    self.has_hard_conflict: bool = False
    self.original_timestamps_preserved: bool = True

    # Timing & budget accumulators
    self.active_elapsed_sum: float = 0.0
    self.measured_event_count: int = 0
    self.unmeasured_event_count: int = 0
    self.wall_clock_spans: list[dict[str, Any]] = []
    self.reserved_budget_entries: list[dict[str, Any]] = []
    self.observed_actual_dispatches: int = 0
    self.reserved_only_not_dispatched: int = 0
    self.correlated_dispatches: list[dict[str, Any]] = []
    self._seen_dispatch_keys: set[tuple[str, str]] = set()
    self.estimated_tokens_in: int = 0
    self.estimated_tokens_out: int = 0
    self.estimated_cost_usd: float = 0.0
    self.has_model_estimates: bool = False
    self.verified_billed_cost: float | None = None
    self.verified_billed_currency: str | None = None

    # Build / prewarm & test execution tracking
    self.build_prewarm_summary: dict[str, int] = {
        "dotnet_build_executed": 0,
        "dotnet_build_reused": 0,
        "godot_prewarm_executed": 0,
        "godot_prewarm_reused": 0,
    }
    self._test_executions: dict[tuple[str, str], dict[str, Any]] = {}
    self._seen_receipt_paths: set[str] = set()

    # Three strictly separate reuse classes (AC-4) with deduplication indexes
    self.planning_adoption_reuse: list[dict[str, Any]] = []
    self._planning_adoption_index: dict[tuple[str, str, str], int] = {}
    self.apply_idempotent_noop: list[dict[str, Any]] = []
    self._seen_journal_keys: set[tuple[str, str, str]] = set()
    self.runtime_build_and_test_reuse: list[dict[str, Any]] = []

    # Stop-loss, no-progress retries & rework returns (AC-5)
    self.stop_loss: dict[str, list[dict[str, Any]]] = {
        "rerun_guard": [],
        "llm_retry_stop_loss": [],
        "sc_test_retry_stop_loss": [],
        "waste_signals": [],
        "deterministic_stop_loss": [],
    }
    self._attempt_history: dict[tuple[str, str], list[dict[str, Any]]] = {}
    self.rework_returns: list[dict[str, Any]] = []

    # Quality floor regressions (AC-5)
    self.quality_regressions: list[dict[str, Any]] = []
    self._seen_regression_keys: set[str] = set()

    # Scope / obligation denominator for baseline comparison (AC-2)
    self.observed_scope_ids: set[str] = set()
    self.observed_flow_ids: set[str] = set()
    self.observed_obligation_ids: set[str] = set()


def _aggregate_init(_owner, self, root, operation_id, run_id, scope_id, flow_id, stage, task_id):
    self.root = root
    self.filter_operation_id = operation_id
    self.filter_run_id = run_id
    self.filter_scope_id = scope_id
    self.filter_flow_id = flow_id
    self.filter_stage = stage
    self.filter_task_id = task_id

    self.events: list[dict[str, Any]] = []
    self._seen_event_ids: set[str] = set()
    self.deduplicated_duplicate_events_count: int = 0

    self.diagnostics: list[dict[str, Any]] = []
    self._seen_diag_keys: set[str] = set()
    self.data_gaps: list[dict[str, Any]] = []
    self._seen_gap_keys: set[str] = set()

    _initialize_event_accumulators(_owner, self)


def _aggregate_matches_filters(_owner, self, operation_or_run_id, scope_or_flow_id, stage, task_id):
    if self.filter_operation_id is not None and operation_or_run_id != self.filter_operation_id:
        return False
    if self.filter_run_id is not None and operation_or_run_id != self.filter_run_id:
        return False
    if self.filter_scope_id is not None and scope_or_flow_id != self.filter_scope_id:
        return False
    if self.filter_flow_id is not None and scope_or_flow_id != self.filter_flow_id:
        return False
    if self.filter_stage is not None and (stage or "").lower() != self.filter_stage.lower():
        return False
    if self.filter_task_id is not None:
        if task_id is None or isinstance(task_id, bool) or str(task_id) != self.filter_task_id:
            return False
    return True


def _aggregate_add_diagnostic(_owner, self, diag):
    key = _owner.codec.canonical_digest({
        "reason_code": diag.get("reason_code"),
        "stage": diag.get("stage"),
        "entity_id": diag.get("entity_id"),
        "expected": diag.get("expected"),
        "actual": diag.get("actual"),
        "resume_ref": diag.get("resume_ref"),
        "diagnostic_category": diag.get("diagnostic_category"),
    })
    if key not in self._seen_diag_keys:
        self._seen_diag_keys.add(key)
        self.diagnostics.append(diag)


def _aggregate_add_data_gap(_owner, self, gap):
    key = _owner.codec.canonical_digest(gap)
    if key not in self._seen_gap_keys:
        self._seen_gap_keys.add(key)
        self.data_gaps.append(gap)


def _aggregate_add_planning_adoption_record(_owner, self, rec):
    """Deduplicate Story 2.9 planning adoption entries by (source_transaction_id, target_run_id, capability_id)."""
    dedup_key = (
        str(rec.get("source_transaction_id") or ""),
        str(rec.get("target_run_id") or ""),
        str(rec.get("capability_id") or ""),
    )
    # Only deduplicate when at least transaction_id or capability_id is populated.
    if dedup_key != ("", "", ""):
        existing_idx = self._planning_adoption_index.get(dedup_key)
        if existing_idx is not None:
            existing = self.planning_adoption_reuse[existing_idx]
            # Revocation / epoch invalidation always wins over adopted.
            if rec.get("decision") == "revoked" and existing.get("decision") != "revoked":
                self.planning_adoption_reuse[existing_idx] = rec
            return
        self._planning_adoption_index[dedup_key] = len(self.planning_adoption_reuse)
    self.planning_adoption_reuse.append(rec)


def _aggregate_add_apply_journal_record(_owner, self, rec, target_path, phase):
    """Deduplicate journal entries across .json/.pending.json/operations/<id> by (operation_id, target_path, phase)."""
    jkey = (str(rec.get("operation_id") or ""), target_path, phase)
    if jkey in self._seen_journal_keys:
        return
    self._seen_journal_keys.add(jkey)
    self.apply_idempotent_noop.append(rec)


def _aggregate_record_model_estimates(_owner, self, payload):
    tok_in = _owner._first_nonneg_int(payload.get("estimated_tokens_in"), payload.get("input_tokens"))
    tok_out = _owner._first_nonneg_int(payload.get("estimated_tokens_out"), payload.get("output_tokens"))
    est_usd = _owner._finite_nonneg_float(payload.get("estimated_cost_usd"))
    if tok_in is not None:
        self.estimated_tokens_in += tok_in
        self.has_model_estimates = True
    if tok_out is not None:
        self.estimated_tokens_out += tok_out
        self.has_model_estimates = True
    if est_usd is not None:
        self.estimated_cost_usd = round(self.estimated_cost_usd + est_usd, 6)
        self.has_model_estimates = True

    # Only accept explicitly verified billing receipts (never estimates/reservations).
    receipt = payload.get("verified_billing_receipt")
    if isinstance(receipt, dict) and receipt.get("verified") is True:
        amt = _owner._finite_nonneg_float(receipt.get("billed_amount"))
        if amt is not None:
            self.verified_billed_cost = round((self.verified_billed_cost or 0.0) + amt, 6)
            self.verified_billed_currency = str(receipt.get("currency") or "USD")


def _aggregate_compute_no_progress_retries(_owner, self):
    results: list[dict[str, Any]] = []
    for (entity_id, stage), hist in sorted(self._attempt_history.items()):
        if len(hist) < 2:
            continue
        for prev, curr in zip(hist, hist[1:]):
            same_failure = (
                prev["reason_code"] == curr["reason_code"]
                and prev["failed_step"] == curr["failed_step"]
            )
            non_decreasing_issues = (
                prev["issue_count"] is not None
                and curr["issue_count"] is not None
                and curr["issue_count"] >= prev["issue_count"]
            )
            if same_failure or non_decreasing_issues:
                results.append({
                    "entity_id": entity_id,
                    "stage": stage,
                    "attempts": [prev["attempt"], curr["attempt"]],
                    "reason_code": curr["reason_code"],
                    "failed_step": curr["failed_step"] or None,
                    "issue_counts": [prev["issue_count"], curr["issue_count"]],
                    "locators": [prev["locator"], curr["locator"]],
                })
    return results


def _aggregate_compute_duplicate_test_executions(_owner, self):
    dups: list[dict[str, Any]] = []
    for (snap, selector), info in sorted(self._test_executions.items()):
        if info["fresh_execution_count"] > 1:
            dups.append({
                "selector": selector,
                "snapshot_digest": snap,
                "fresh_execution_count": info["fresh_execution_count"],
                "reused_skip_count": info["reused_skip_count"],
                "run_ids": sorted(info["run_ids"]),
                "locators": sorted(info["locators"]),
            })
    return dups
