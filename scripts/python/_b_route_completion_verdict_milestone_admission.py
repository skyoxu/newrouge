"""Completion verdict milestone admission."""

from __future__ import annotations

from typing import Any


def _load_milestone_flow_classifications(
    _owner, manifest_doc, manifest_rel, manifest_sha, payload, bindings, scope_doc,
    loaded_receipts,
):
    if manifest_doc is None or not manifest_rel or not manifest_sha:
        raise _owner._err(
            _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            _owner.codec.Stage.PATH,
            manifest_rel,
            "cumulative full MVG manifest (--manifest) with valid SHA-256 for level=milestone",
            None,
            manifest_rel,
        )
    if scope_doc is None:
        raise _owner._err(
            _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            _owner.codec.Stage.PATH,
            manifest_rel,
            "sealed VerificationScope (--verification-scope) for level=milestone",
            None,
            manifest_rel,
        )
    if not loaded_receipts:
        raise _owner._err(
            _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            _owner.codec.Stage.PATH,
            manifest_rel,
            "sealed coverage-receipt.json (--receipt) for level=milestone",
            [],
            manifest_rel,
        )
    coverage = manifest_doc.get("coverage") if isinstance(manifest_doc.get("coverage"), dict) else {}
    cov_mode = str(coverage.get("mode") or "partial").strip().lower()

    # Dedicated integration owners across the entire cumulative manifest + bindings
    dedicated_owners = _owner._compute_dedicated_integration_owners(manifest_doc, bindings)
    payload["dedicated_integration_owner_task_ids"] = sorted(dedicated_owners)

    # Check out_of_scope_future flows vs in-scope flows (AC-4)
    out_of_scope_flows: list[dict[str, Any]] = []
    out_of_scope_flow_ids: set[str] = set()
    in_scope_flow_ids: set[str] = set()
    existing_required_flow_ids: set[str] = set()
    current_new_flow_ids: set[str] = set()
    for fc in scope_doc.get("flow_classifications") or []:
        if not isinstance(fc, dict) or not fc.get("flow_id"):
            continue
        fid = str(fc["flow_id"])
        tiers = set(fc.get("tiers") or [])
        if _owner._is_flow_out_of_scope_future(fc):
            out_of_scope_flow_ids.add(fid)
            follow_ups = sorted({
                resp
                for o in (scope_doc.get("obligations") or [])
                if isinstance(o, dict) and fid in (o.get("flow_ids") or []) and o.get("tier") == "out_of_scope_future"
                for resp in (o.get("follow_up_responsibilities") or [])
            })
            out_of_scope_flows.append({
                "flow_id": fid,
                "completed": False,
                "status": "out_of_scope_future",
                "follow_up_responsibilities": follow_ups,
            })
            payload["flow_verdicts"][fid] = {
                "flow_id": fid,
                "flow_completed": False,
                "flow_status": "out_of_scope_future",
                "follow_up_responsibilities": follow_ups,
            }
        else:
            in_scope_flow_ids.add(fid)
            if "existing_required" in tiers or fc.get("has_existing_required"):
                existing_required_flow_ids.add(fid)
            if "current_new" in tiers or fc.get("has_current_new"):
                current_new_flow_ids.add(fid)

    payload["out_of_scope_future_tracked"] = out_of_scope_flows
    payload["forced_premature_future_implementation"] = False
    return (coverage, cov_mode, dedicated_owners, out_of_scope_flow_ids, in_scope_flow_ids,
            existing_required_flow_ids, current_new_flow_ids)


def _record_partial_manifest_verdict(_owner, cov_mode, manifest_rel, payload):
    if cov_mode != "full":
        payload["verified_scope"] = cov_mode if cov_mode in {"pilot", "critical"} else "partial"
        payload["cumulative_full_mvg_completed"] = False
        payload["milestone_completed"] = False
        payload["ok"] = False
        payload["verdict_status"] = "partial_scope_only"
        payload["reason_code"] = _owner.codec.ReasonCode.CONFLICT.value
        payload["reason"] = f"partial_or_non_full_manifest_cannot_claim_cumulative_full_mvg:{cov_mode}"
        payload["diagnostics"] = [
            _owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.CONTENT,
                manifest_rel,
                "coverage.mode == 'full'",
                cov_mode,
                manifest_rel,
            )
        ]
        return False

    # On a full manifest, verified_scope stays "partial" until ALL obligations/Ch7/manual pass!
    payload["verified_scope"] = "partial"
    return True


def _validate_full_milestone_snapshot(_owner, scope_doc, manifest_rel, manifest_sha, payload, root, loaded_receipts):
    auth_refs = scope_doc.get("authority_refs") if isinstance(scope_doc.get("authority_refs"), dict) else {}
    scope_manifest_pairs = {
        (str(r.get("path") or ""), str(r.get("manifest_sha256") or ""))
        for key in ("manifest_refs", "cumulative_baseline_refs")
        for r in (auth_refs.get(key) or [])
        if isinstance(r, dict)
    }
    if (manifest_rel, manifest_sha) not in scope_manifest_pairs:
        raise _owner._err(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            manifest_rel,
            {"manifest_path": manifest_rel, "manifest_sha256": manifest_sha, "in_scope_authority_refs": True},
            sorted(scope_manifest_pairs),
            payload.get("verification_scope_path"),
        )

    # Check clean committed snapshot matching HEAD (fail closed if git fails!)
    if payload["workspace_dirty"]:
        payload["cumulative_full_mvg_completed"] = False
        payload["milestone_completed"] = False
        payload["ok"] = False
        payload["verdict_status"] = "blocked"
        payload["reason_code"] = _owner.codec.ReasonCode.CONFLICT.value
        payload["reason"] = "workspace_dirty_cannot_claim_formal_cumulative_full_mvg"
        payload["diagnostics"] = [
            _owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.CONTENT,
                loaded_receipts[0]["path"],
                {"workspace_dirty": False},
                {"workspace_dirty": True},
                loaded_receipts[0]["path"],
            )
        ]
        return False

    git_head, git_dirty = _owner._git_head_and_dirty(root)
    if payload["source_revision"] != git_head:
        raise _owner._err(
            _owner.codec.ReasonCode.REVISION_MISMATCH,
            _owner.codec.Stage.CONTENT,
            loaded_receipts[0]["path"],
            git_head,
            payload["source_revision"],
            loaded_receipts[0]["path"],
        )
    if git_dirty:
        raise _owner._err(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            manifest_rel,
            {"workspace_dirty": False},
            {"workspace_dirty": True, "reason": "live_workspace_dirty"},
            manifest_rel,
        )
    return True
