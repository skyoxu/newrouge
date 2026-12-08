"""Generate, validate, and write each permitted missing test."""

from __future__ import annotations

from pathlib import Path


def _generate_missing_files(
    m,
    *,
    refs: list[str],
    by_ref,
    task_id: str,
    title: str,
    args,
    task_context_md: str,
    out_dir: Path,
    expected_digest: str | None,
):
    results: list[GenResult] = []
    created = 0
    any_gd = any(Path(ref).suffix.lower() == ".gd" for ref in refs)
    primary_ref = None
    missing_refs = [
        ref
        for ref in refs
        if not (m.repo_root() / str(ref).replace("\\", "/")).exists()
    ]
    context_excerpt = m._load_optional_prd_excerpt(
        include_prd_context=bool(args.include_prd_context),
        prd_context_path=str(args.prd_context_path),
    )
    if str(args.tdd_stage) == "red-first" and missing_refs:
        m._revalidate_b_route_boundary(task_id, step_name="before_select_primary_ref", expected_digest=expected_digest)
        primary_ref, primary_meta = m._select_primary_ref_with_llm(
            task_id=task_id,
            title=title,
            by_ref={ref: [item.get("text", "") for item in entries] for ref, entries in by_ref.items()},
            context_excerpt=context_excerpt,
            timeout_sec=int(args.select_timeout_sec),
            out_dir=out_dir,
            llm_backend=str(getattr(args, "llm_backend", "codex-cli") or "codex-cli"),
        )
        m.write_json(out_dir / f"primary-select.{task_id}.json", primary_meta)


    for ref in refs:
        wrote_file, result = _generate_ref(m, ref, by_ref, task_id, title, args, task_context_md, out_dir, expected_digest)
        if wrote_file:
            created += 1
        results.append(result)
    return results, created, any_gd, primary_ref


def _generate_ref(m, ref, by_ref, task_id, title, args, task_context_md, out_dir, expected_digest):
    ref_norm = ref.replace("\\", "/")
    disk = m.repo_root() / ref_norm
    if disk.exists():
        return False, m.GenResult(ref=ref_norm, status="skipped", rc=0)
    intent = "red" if str(args.tdd_stage) == "red-first" else "scaffold"
    required_anchors = sorted({item.get("anchor", "") for item in by_ref.get(ref, []) if str(item.get("anchor", "")).strip()})
    prompt = m._prompt_for_ref(
        task_id=task_id,
        title=title,
        ref=ref_norm,
        acceptance_texts=[item.get("text", "") for item in by_ref.get(ref, [])],
        required_anchors=required_anchors,
        intent=intent,
        task_context_markdown=task_context_md,
    )
    token = m._artifact_token_for_ref(ref_norm)
    prompt_path = out_dir / f"prompt-{task_id}-{token}.txt"
    output_path = out_dir / f"codex-last-{task_id}-{token}.txt"
    trace_path = out_dir / f"codex-trace-{task_id}-{token}.log"
    m._revalidate_b_route_boundary(task_id, step_name="before_llm_exec", expected_digest=expected_digest)
    m.write_text(prompt_path, prompt)
    rc, trace_out, _cmd = m._run_codex_exec(
        backend=str(getattr(args, "llm_backend", "codex-cli") or "codex-cli"),
        prompt=prompt,
        out_last_message=output_path,
        timeout_sec=int(args.timeout_sec),
    )
    m.write_text(trace_path, trace_out)
    last_msg = m._read_text(output_path) if output_path.exists() else ""
    if rc != 0 or not last_msg.strip():
        return False, m.GenResult(
            ref=ref_norm, status="fail", rc=rc, prompt_path=str(prompt_path), trace_path=str(trace_path),
            output_path=str(output_path), error="llm backend failed/empty output",
        )
    return _write_candidate(
        m, last_msg, ref_norm, required_anchors, task_id, expected_digest, disk,
        prompt_path, trace_path, output_path,
    )



def _write_candidate(
    m, last_msg, ref_norm, required_anchors, task_id, expected_digest, disk, prompt_path, trace_path, output_path,
):
    wrote = False
    results = []
    try:
        obj = m._extract_json_object(last_msg)
        file_path = str(obj.get("file_path") or "").replace("\\", "/")
        content = str(obj.get("content") or "")
        if file_path != ref_norm:
            raise ValueError(f"unexpected file_path: {file_path}")
        if not content.strip():
            raise ValueError("empty content")
        valid_content, quality_errors = m._validate_generated_test_content(ref=ref_norm, content=content)
        if not valid_content:
            raise ValueError("; ".join(quality_errors))
        ok, anchor_error = m._validate_anchor_binding(ref=ref_norm, content=content, required_anchors=required_anchors)
        if not ok:
            raise ValueError(anchor_error or "anchor binding validation failed")
        m._revalidate_b_route_boundary(task_id, step_name="before_write_test", expected_digest=expected_digest)
        disk.parent.mkdir(parents=True, exist_ok=True)
        disk.write_text(content.replace("\r\n", "\n"), encoding="utf-8", newline="\n")
        wrote = True
        results.append(
            m.GenResult(
                ref=ref_norm,
                status="ok",
                rc=0,
                prompt_path=str(prompt_path),
                trace_path=str(trace_path),
                output_path=str(output_path),
            )
        )
    except Exception as exc:
        results.append(
            m.GenResult(
                ref=ref_norm,
                status="fail",
                rc=1,
                prompt_path=str(prompt_path),
                trace_path=str(trace_path),
                output_path=str(output_path),
                error=str(exc),
            )
        )
    return wrote, results[0]
