"""Synchronize and verify the generated acceptance-test evidence."""

from __future__ import annotations


def _verify_generated(m, args, task_id, title, refs, out_dir, results, created, any_gd, primary_ref):
    sync_cmd = ["py", "-3", "scripts/python/update_task_test_refs_from_acceptance_refs.py", "--task-id", task_id, "--mode", "replace", "--write"]
    sync_rc, sync_out = m.run_cmd(sync_cmd, cwd=m.repo_root(), timeout_sec=60)
    m.write_text(out_dir / f"sync-test-refs-{task_id}.log", sync_out)
    require_strict_red = str(args.tdd_stage) == "red-first" and created > 0
    effective_verify = str(args.verify)
    if require_strict_red:
        effective_verify = "all" if any_gd else "unit"
    verify_mode, test_step = m._flow_helpers.run_verify(
        verify=effective_verify,
        task_id=task_id,
        any_gd=any_gd,
        godot_bin=args.godot_bin,
        out_dir=out_dir,
        strict_red=require_strict_red,
        red_first=str(args.tdd_stage) == "red-first",
        run_cmd_fn=m.run_cmd,
        repo_root_fn=m.repo_root,
        write_text_fn=m.write_text,
    )

    summary = {
        "cmd": "sc-llm-generate-tests-from-acceptance-refs",
        "task_id": task_id,
        "title": title,
        "tdd_stage": str(args.tdd_stage),
        "primary_ref": primary_ref,
        "refs_total": len(refs),
        "created": created,
        "sync_test_refs_rc": sync_rc,
        "verify_mode": verify_mode,
        "test_step": test_step,
        "llm_backend": str(args.llm_backend),
        "results": [result.__dict__ for result in results],
        "out_dir": str(out_dir),
    }

    if require_strict_red:
        verify_log = out_dir / f"verify-{task_id}.log"
        verify_out = m._read_text(verify_log) if verify_log.is_file() else ""
        red_verify = m._evaluate_red_verification(
            out_dir=out_dir,
            verify_mode=verify_mode,
            test_step=test_step,
            verify_log_text=verify_out,
            expected_test_refs=[result.ref for result in results if result.status == "ok"],
        )
        summary["red_verify"] = red_verify
    m.write_json(out_dir / f"summary-{task_id}.json", summary)

    if require_strict_red:
        gen_fail = any(result.status == "fail" for result in results) or sync_rc != 0
        red_verify = summary.get("red_verify") if isinstance(summary.get("red_verify"), dict) else {}
        hard_fail = gen_fail or str(red_verify.get("status")) != "ok"
        print(f"SC_LLM_ACCEPTANCE_TESTS status={'fail' if hard_fail else 'ok'} created={created} out={out_dir}")
        return 1 if hard_fail else 0

    hard_fail = any(result.status == "fail" for result in results) or sync_rc != 0 or (test_step and test_step.get("rc") not in (None, 0))
    print(f"SC_LLM_ACCEPTANCE_TESTS status={'fail' if hard_fail else 'ok'} created={created} out={out_dir}")
    return 1 if hard_fail else 0
