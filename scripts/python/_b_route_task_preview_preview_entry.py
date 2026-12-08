"""Task preview preview entry."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from typing import Callable
import _b_route_task_preview_preview_admission as _preview_admission
import _b_route_task_preview_preview_inputs as _preview_inputs
import _b_route_task_preview_preview_output as _preview_output
import _b_route_task_preview_preview_outputs as _preview_outputs
import _b_route_task_preview_preview_reread as _preview_reread


def preview_task_changes(
    _owner, root: Path | str, *, plan_id: str, scope_id: str, audit_ref: str,
    protection_ref: str | None, manifest_ref: str | None, change_intents_ref: str | None,
    before_reread: Callable[[], None] | None,
) -> dict[str, Any]:
    """Run read-only 3C reuse inventory and task-change preview."""
    root_path: Path | None = None
    obs: preflight.Observations | None = None
    audit_obs: sources.Observations | None = None
    diagnostics: list[dict[str, Any]] = []
    result = _preview_output._initial_task_change_preview(_owner, plan_id, scope_id, audit_ref, diagnostics)
    committed_catalog_digest: str | None = None
    try:
        root_path = _preview_admission._resolve_existing_preview_root(_owner, root)
        obs = _preview_admission._observe_preview_root(_owner, root_path)
        _owner._validate_nonempty_str(plan_id, "plan-id", owning_stage="3C")
        _owner._validate_nonempty_str(scope_id, "scope-id", owning_stage="3C")
        _owner.preflight.path(audit_ref)
        # 1. Validate committed 3B formal adoption closure.
        committed_bundle = _owner._load_committed_plan(root_path, obs, plan_id=plan_id, scope_id=scope_id)
        committed_catalog_digest = committed_bundle["committed"]["catalog_raw_digest"]
        plan = committed_bundle["plan"]
        plan_ref = committed_bundle["plan_ref"]
        origins = committed_bundle["origins"]
        existing_binding = committed_bundle["existing_binding"]
        flows_by_id = _owner._resolve_plan_flows(plan, committed_bundle["catalog_flows_by_id"])
        # 2. Verify current 3A source audit proof & plan.source_identity alignment.
        audit_obs, source_audit_summary = _owner._verify_3a_and_source_identity(
            root_path,
            obs,
            audit_ref=audit_ref,
            scope_id=scope_id,
            plan=plan,
            plan_path=plan_ref["path"],
        )
        ledger_blocks = source_audit_summary.pop("ledger_blocks")
        result["source_audit"] = source_audit_summary
        dispositions, triplet, manifest_info, change_intents = _preview_inputs._validate_preview_delta_inputs(_owner,
            result, root_path, obs, plan, plan_ref, protection_ref, manifest_ref, change_intents_ref, flows_by_id, ledger_blocks,
        )
        inventory_result = _preview_outputs._assemble_task_change_preview(_owner,
            result, plan, plan_ref, flows_by_id, dispositions, triplet, existing_binding, manifest_info,
            change_intents, ledger_blocks, origins,
        )
        _preview_outputs._describe_task_preview_reuse(_owner, result, flows_by_id, dispositions, inventory_result)
    except _owner.codec.CodecError as error:
        diagnostics.append(
            _owner._tag_diagnostic(error.diagnostic, owning_stage="3C", entity_id=plan_id, resume_ref=audit_ref)
        )
    except (OSError, ValueError, KeyError, TypeError, AttributeError, UnicodeError, RecursionError) as error:
        diagnostics.append(
            _owner._diag(
                _owner.codec.ReasonCode.IDENTITY_UNPROVABLE,
                owning_stage="3C",
                stage=_owner.codec.Stage.BUNDLE,
                entity_id=plan_id,
                expected="complete valid 3A/3B/triplet inputs",
                actual=f"{type(error).__name__}: {error}",
                resume_ref=audit_ref,
            )
        )
    # Testing hook for deterministic mid-run concurrent edit injection before re-read.
    if before_reread is not None:
        before_reread()
    drift_diags = _preview_reread._reread_preview_observations(_owner,
        audit_obs, obs, root_path, committed_catalog_digest, scope_id, audit_ref,
    )
    return _preview_output._finalize_preview_digest(_owner, result, diagnostics, drift_diags, obs)
