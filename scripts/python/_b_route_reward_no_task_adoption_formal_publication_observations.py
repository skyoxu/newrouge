"""Formal publication observations."""

from __future__ import annotations

def _verify_read_only_publication_observation(
    _owner, diagnostics, plan_id, commit_rel, operation_id, root, read_target_op_id,
):
    formal_paths = _owner._formal_paths_for(plan_id, operation_id)
    before_read_digests = _owner._snapshot_raw_digests(root, formal_paths)
    read_rc, read_out, _ = _owner._run_adoption_cli(
        root, ["--stage", "read", "--operation-id", read_target_op_id, "--context"]
    )
    after_read_digests = _owner._snapshot_raw_digests(root, formal_paths)
    live_read_bytes_unchanged = before_read_digests == after_read_digests
    if read_rc != 0 or not isinstance(read_out, dict) or not (
        read_out.get("status") == "committed"
        and read_out.get("formal_adoption") is True
        and read_out.get("readiness") is False
        and read_out.get("runtime_verified") is False
        and read_out.get("default_b_enabled") is False
    ):
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.BUNDLE,
            read_target_op_id,
            "committed b-route-adoption read --context with formal_adoption=true and readiness/runtime_verified/default_b_enabled=false",
            {"rc": read_rc, "status": (read_out or {}).get("status"), "formal_adoption": (read_out or {}).get("formal_adoption")},
            commit_rel,
        ))
    return read_rc, read_out, live_read_bytes_unchanged


def _verify_policy_and_task_time_boundaries(
    _owner, diagnostics, commit_rel, policy_doc, plan_doc, commit_doc, strict_pre_3c,
):
    policy_default_route = None
    a_write_allowed = None
    policy_revision = None
    if isinstance(policy_doc, dict):
        policy_revision = policy_doc.get("policy_revision")
        sw = policy_doc.get("switch_boundary") or {}
        policy_default_route = sw.get("default_route")
        a_write_allowed = sw.get("a_write_allowed")
        if strict_pre_3c or policy_revision == 1:
            if policy_default_route != "A" or a_write_allowed is not True:
                diagnostics.append(_owner._diag(
                    _owner.codec.ReasonCode.CONFLICT,
                    _owner.codec.Stage.CONTENT,
                    _owner.POLICY_PATH,
                    {"default_route": "A", "a_write_allowed": True},
                    {"default_route": policy_default_route, "a_write_allowed": a_write_allowed},
                    _owner.POLICY_PATH,
                ))
        else:
            if (
                not isinstance(policy_revision, int)
                or policy_revision < 1
                or policy_default_route not in ("A", "B")
                or type(a_write_allowed) is not bool
            ):
                diagnostics.append(_owner._diag(
                    _owner.codec.ReasonCode.CONFLICT,
                    _owner.codec.Stage.CONTENT,
                    _owner.POLICY_PATH,
                    "governed policy_revision > 1 with default_route in ('A','B') and boolean a_write_allowed",
                    {"policy_revision": policy_revision, "default_route": policy_default_route,
                     "a_write_allowed": a_write_allowed},
                    _owner.POLICY_PATH,
                ))

    # Pre-Task temporal order proof from immutable revision-1 plan & commit receipt
    pre_task_temporal_proof = False
    if isinstance(commit_doc, dict) and isinstance(plan_doc, dict):
        result_targets = (commit_doc.get("result") or {}).get("target_paths") or []
        receipt_target_paths = [
            str(t.get("path") or "") for t in (commit_doc.get("targets") or []) if isinstance(t, dict)
        ]
        all_tpaths = [*result_targets, *receipt_target_paths]
        pre_task_temporal_proof = (
            plan_doc.get("revision") == 1
            and commit_doc.get("revision") == 1
            and commit_doc.get("binding_refs") == []
            and not any(
                str(p).startswith((".taskmaster/", "Game.Core/", "Game.Godot/")) or "/bindings/" in str(p)
                for p in all_tpaths
            )
            and not _owner._contains_key_recursive(plan_doc, "task_id")
            and not _owner._contains_key_recursive(plan_doc, "task_ids")
        )
        if not pre_task_temporal_proof:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.CONTENT,
                commit_rel,
                "pre-Task temporal adoption proof (revision=1, binding_refs=[], zero task_id/taskmaster/gameplay mutation)",
                {"plan_rev": plan_doc.get("revision"), "commit_rev": commit_doc.get("revision"),
                 "binding_refs": commit_doc.get("binding_refs"), "target_paths": all_tpaths},
                commit_rel,
            ))
    return policy_default_route, a_write_allowed, policy_revision, pre_task_temporal_proof
