"""Clean clone replay."""

from __future__ import annotations

def _verify_clean_clone_read_and_recover(
    _owner, diagnostics, formal_paths, plan_id, operation_id, root, read_target_op_id, probes,
    commit_doc, tmpdir,
):
    tmp_root = _owner.Path(tmpdir).resolve()
    _owner._seed_isolated_formal_repo(root, tmp_root, plan_id, operation_id, read_target_op_id, commit_doc)

    # Probe 1: Clean-clone logless read --context (rc=0) vs inspect --context (rc=2) & recover-inspect fail-closed
    p1_before = _owner._snapshot_raw_digests(tmp_root, formal_paths)
    p1_read_rc, p1_read_out, _ = _owner._run_adoption_cli(
        tmp_root, ["--stage", "read", "--operation-id", read_target_op_id, "--context"]
    )
    p1_insp_rc, p1_insp_out, _ = _owner._run_adoption_cli(
        tmp_root, ["--stage", "inspect", "--operation-id", read_target_op_id, "--context"]
    )
    p1_rec_rc, p1_rec_out, _ = _owner._run_adoption_cli(
        tmp_root, ["--stage", "recover-inspect", "--operation-id", read_target_op_id]
    )
    p1_after = _owner._snapshot_raw_digests(tmp_root, formal_paths)
    rec_logless_blocked = (
        (p1_rec_rc != 0 or (p1_rec_out or {}).get("state") != "complete")
        and (p1_rec_out or {}).get("formal_adoption") is False
    )
    p1_ok = (
        p1_read_rc == 0
        and isinstance(p1_read_out, dict)
        and p1_read_out.get("formal_adoption") is True
        and p1_insp_rc == 2
        and isinstance(p1_insp_out, dict)
        and p1_insp_out.get("formal_adoption") is False
        and rec_logless_blocked
        and p1_before == p1_after
    )
    probes["clean_clone_logless_read_vs_inspect"] = {
        "ok": p1_ok,
        "read_rc": p1_read_rc,
        "read_formal_adoption": (p1_read_out or {}).get("formal_adoption"),
        "inspect_rc": p1_insp_rc,
        "inspect_formal_adoption": (p1_insp_out or {}).get("formal_adoption"),
        "recover_inspect_logless_rc": p1_rec_rc,
        "recover_inspect_logless_blocked": rec_logless_blocked,
        "bytes_unchanged": p1_before == p1_after,
    }
    if not p1_ok:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.BUNDLE,
            "ac4_probe_clean_clone",
            "logless read rc=0 formal_adoption=true and inspect/recover-inspect fail closed with formal_adoption=false",
            probes["clean_clone_logless_read_vs_inspect"],
            None,
        ))
    return tmp_root, p1_before, p1_read_out


def _verify_idempotent_replay_keeps_original_bytes(
    _owner, diagnostics, formal_paths, read_target_op_id, probes, tmp_root, p1_before, p1_read_out,
):
    p2_rc, p2_out, _ = _owner._run_adoption_cli(
        tmp_root, ["--stage", "read", "--operation-id", read_target_op_id, "--context"]
    )
    p2_after = _owner._snapshot_raw_digests(tmp_root, formal_paths)
    p2_ok = (
        p2_rc == 0
        and isinstance(p2_out, dict)
        and p2_out.get("catalog_raw_digest") == (p1_read_out or {}).get("catalog_raw_digest")
        and p2_out.get("input_set_digest") == (p1_read_out or {}).get("input_set_digest")
        and p2_out.get("scope_ids") == (p1_read_out or {}).get("scope_ids")
        and p1_before == p2_after
    )
    probes["idempotent_repeat_read_noop"] = {
        "ok": p2_ok,
        "digests_identical": p2_out is not None and p2_out.get("input_set_digest") == (p1_read_out or {}).get("input_set_digest"),
        "bytes_unchanged": p1_before == p2_after,
    }
    if not p2_ok:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.BUNDLE,
            "ac4_probe_idempotent_repeat",
            "identical digests and scope_ids on repeat read without mutation",
            probes["idempotent_repeat_read_noop"],
            None,
        ))
