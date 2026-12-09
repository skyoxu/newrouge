"""Run the existing guarded acceptance-test generator entry."""

from __future__ import annotations

from pathlib import Path


def main(m) -> int:
    ap = m.argparse.ArgumentParser(description="Generate missing tests from acceptance Refs with an LLM backend.")
    ap.add_argument("--task-id", required=True, help="Task id (master id, e.g. 11).")
    ap.add_argument(
        "--llm-backend",
        default=None,
        choices=m.KNOWN_LLM_BACKENDS,
        help="LLM transport backend. Default: env SC_LLM_BACKEND or codex-cli.",
    )
    ap.add_argument("--timeout-sec", type=int, default=600, help="Per-file LLM backend timeout (seconds).")
    ap.add_argument("--select-timeout-sec", type=int, default=120, help="LLM primary-ref selection timeout (seconds).")
    ap.add_argument("--tdd-stage", choices=["normal", "red-first"], default="normal")
    ap.add_argument("--verify", choices=["none", "unit", "all", "auto"], default="auto")
    ap.add_argument("--godot-bin", default=None, help="Required when verify=all/auto and .gd files are involved.")
    ap.add_argument("--include-prd-context", action="store_true", help="Include PRD excerpt in primary-ref selection prompt.")
    ap.add_argument("--prd-context-path", default=".taskmaster/docs/prd.txt", help="Repo-relative PRD path.")
    args = ap.parse_args()
    args.llm_backend = m.resolve_llm_backend(getattr(args, "llm_backend", None))

    task_id = str(args.task_id).split(".", 1)[0].strip()
    if m._ch6_gate.STRICT_TASK_ID_RE.fullmatch(task_id) is None:
        print("SC_LLM_ACCEPTANCE_TESTS ERROR: --task-id must be an ASCII positive integer master id.")
        return 2

    entry_gate = m._ch6_gate.enforce_internal_script_gate(
        m.repo_root(),
        task_id,
        consumer="llm_generate_tests_from_acceptance_refs",
    )
    if not entry_gate.get("ok"):
        print(m._ch6_gate.format_gate_block_message("sc-llm-acceptance-tests", entry_gate))
        return 2
    expected_digest = entry_gate.get("input_set_digest")

    out_dir = m.ci_dir("sc-llm-acceptance-tests")
    status, task_context_md = _prepare_task(m, task_id, out_dir)
    if status:
        return status
    return _collect_and_generate(m, args, task_id, out_dir, task_context_md, expected_digest)


def _prepare_task(m, task_id, out_dir):
    gate_cmd = [
        "py",
        "-3",
        "scripts/python/validate_acceptance_refs.py",
        "--task-id",
        task_id,
        "--stage",
        "red",
        "--out",
        str(out_dir / f"acceptance-refs.{task_id}.json"),
    ]
    gate_rc, gate_out = m.run_cmd(gate_cmd, cwd=m.repo_root(), timeout_sec=60)
    gate_json_path = out_dir / f"acceptance-refs.{task_id}.json"
    m.write_text(out_dir / f"acceptance-refs.{task_id}.log", gate_out)
    if gate_rc != 0:
        proceed_with_warning = False
        try:
            gate_obj = m.codec.strict_json_loads(m._read_text(gate_json_path)) if gate_json_path.exists() else {}
            errs = gate_obj.get("errors") if isinstance(gate_obj, dict) else None
            proceed_with_warning = isinstance(errs, list) and bool(errs) and all("not an allowed test path" in str(err or "") for err in errs)
        except Exception:
            proceed_with_warning = False
        if not proceed_with_warning:
            print(f"SC_LLM_ACCEPTANCE_TESTS ERROR: acceptance refs gate failed rc={gate_rc} out={out_dir}")
            return 1, ''
        print("SC_LLM_ACCEPTANCE_TESTS WARN: acceptance refs include non-test paths; continuing with test-path subset only.")

    analyze_cmd = ["py", "-3", "scripts/sc/analyze.py", "--task-id", task_id, "--focus", "all", "--depth", "quick", "--format", "json"]
    analyze_rc, analyze_out = m.run_cmd(analyze_cmd, cwd=m.repo_root(), timeout_sec=900)
    m.write_text(out_dir / f"analyze-{task_id}.log", analyze_out)
    if analyze_rc != 0:
        print("SC_LLM_ACCEPTANCE_TESTS WARN: sc-analyze returned non-zero; attempting to continue with available task_context artifacts.")

    task_context = m._flow_helpers.load_task_context(
        task_id=task_id,
        out_dir=out_dir,
        repo_root_fn=m.repo_root,
        read_text_fn=m._read_text,
    )
    task_context_md = str(task_context.get("taskdoc_markdown") or "")
    if not task_context_md:
        taskdoc_path = str(task_context.get("taskdoc_path") or "").strip()
        if taskdoc_path:
            taskdoc = Path(taskdoc_path)
            if not taskdoc.is_absolute():
                taskdoc = m.repo_root() / taskdoc_path
            if taskdoc.exists():
                task_context_md = m._read_text(taskdoc)
    return 0, task_context_md



def _collect_and_generate(m, args, task_id, out_dir, task_context_md, expected_digest):
    triplet = m.resolve_triplet(task_id=task_id)
    title = str(triplet.master.get("title") or "").strip()
    if not triplet.back and not triplet.gameplay:
        m.write_json(out_dir / f"triplet-{task_id}.json", triplet.__dict__)
        print(f"SC_LLM_ACCEPTANCE_TESTS ERROR: task mapping missing in both tasks_back/tasks_gameplay for task_id={task_id}")
        return 1

    by_ref, refs, _skipped = m._flow_helpers.collect_refs(
        task_id=task_id,
        triplet=triplet,
        out_dir=out_dir,
        extract_acceptance_refs_with_anchors_fn=m._extract_acceptance_refs_with_anchors,
        is_allowed_test_path_fn=m._is_allowed_test_path,
        write_json_fn=m.write_json,
    )
    red_requirement = m._red_requirement_state(triplet, task_id=task_id)
    if str(args.tdd_stage) == "red-first" and bool(red_requirement.get("red_not_required")):
        summary = {
            "cmd": "sc-llm-generate-tests-from-acceptance-refs",
            "task_id": task_id,
            "title": title,
            "tdd_stage": str(args.tdd_stage),
            "primary_ref": "",
            "refs_total": len(refs),
            "created": 0,
            "sync_test_refs_rc": 0,
            "verify_mode": "none",
            "test_step": None,
            "llm_backend": str(args.llm_backend),
            "results": [],
            "red_not_required": True,
            "red_requirement": red_requirement,
            "out_dir": str(out_dir),
        }
        m.write_json(out_dir / f"summary-{task_id}.json", summary)
        print(f"SC_LLM_ACCEPTANCE_TESTS status=ok created=0 red_not_required=true out={out_dir}")
        return 0
    if not refs:
        print(f"SC_LLM_ACCEPTANCE_TESTS ERROR: no allowed test refs found for task_id={task_id}.")
        return 1

    try:
        results, created, any_gd, primary_ref = m._generate_missing_files(
            refs=refs,
            by_ref=by_ref,
            task_id=task_id,
            title=title,
            args=args,
            task_context_md=task_context_md,
            out_dir=out_dir,
            expected_digest=expected_digest,
        )
    except m._ch6_gate.Chapter6GateBlockedError as exc:
        print(m._ch6_gate.format_gate_block_message("sc-llm-acceptance-tests", exc.gate_result))
        return 2
    return m._verification._verify_generated(m, args, task_id, title, refs, out_dir, results, created, any_gd, primary_ref)
