"""Native review fixture."""

from __future__ import annotations

from pathlib import Path


def _complete_synthetic_review_protocol(_owner, root: Path, operation_id: str, *, thread_id: str) -> None:
    """Write offline synthetic review protocol proof (never invokes any model or external process)."""
    root = root.resolve()
    subject = _owner.adoption_review.read_subject(root, operation_id)
    home = root / _owner.adoption_review.location(operation_id)
    workspace = home / "w"
    packet = _owner.adoption_review.model_packet(root, subject) if subject.get("producer") == "compensation" else None
    checks = [
        {"id": key, "verdict": "approved", "rationale": "Synthetic protocol fixture only: " + key}
        for key in _owner.adoption_review.obligations(subject)
    ]
    bindings = _owner.adoption_review.verdict_bindings(subject, root=root, packet=packet)
    schema = _owner.adoption_review.verdict_schema(subject, root=root, packet=packet)
    prompt = _owner.adoption_review.request_payload(subject, root=root, packet=packet)
    verdict_doc = {**bindings, "verdict": "approved", "findings": [], "checks": checks}
    output = _owner.json.dumps(verdict_doc, separators=(",", ":"))
    cfg = _owner.codex_transport.thread_config()
    cfg["model_reasoning_effort"] = "high"
    start = {
        "cwd": str(workspace), "ephemeral": True, "sandbox": "read-only", "approvalPolicy": "untrusted",
        "dynamicTools": [], "environments": [], "allowProviderModelFallback": False, "config": cfg,
    }
    turn = {"threadId": thread_id, "input": [{"type": "text", "text": prompt}], "outputSchema": schema}
    item = {"type": "agentMessage", "id": "answer", "text": output, "phase": "final_answer"}
    msgs = [
        ("client", {"id": 1, "method": "initialize", "params": {"clientInfo": {"name": "fixture", "version": "1.0"}}}),
        ("server", {"id": 1, "result": {"userAgent": "fixture"}}),
        ("client", {"method": "initialized"}),
        ("client", {"id": 0, "method": "mcpServerStatus/list", "params": {}}),
        ("server", {"id": 0, "result": {"data": [], "nextCursor": None}}),
        ("client", {"id": 2, "method": "thread/start", "params": start}),
        ("server", {"id": 2, "result": {"cwd": str(workspace), "model": "fixture-model", "modelProvider": "openai",
            "reasoningEffort": "high", "sandbox": {"type": "readOnly"},
            "thread": {"id": thread_id, "ephemeral": True, "turns": [], "cwd": str(workspace),
                       "model": "fixture-model", "modelProvider": "openai"}}}),
        ("client", {"id": 3, "method": "mcpServerStatus/list", "params": {"threadId": thread_id}}),
        ("server", {"id": 3, "result": {"data": [], "nextCursor": None}}),
        ("client", {"id": 4, "method": "turn/start", "params": turn}),
        ("server", {"id": 4, "result": {"turn": {"id": "fresh-turn", "status": "inProgress", "items": []}}}),
        ("server", {"method": "turn/started", "params": {"threadId": thread_id, "turn": {"id": "fresh-turn", "status": "inProgress"}}}),
        ("server", {"method": "item/completed", "params": {"threadId": thread_id, "turnId": "fresh-turn", "item": item}}),
        ("server", {"method": "turn/completed", "params": {"threadId": thread_id, "turn": {"id": "fresh-turn", "status": "completed", "items": [item], "error": None}}}),
    ]
    src_cat = _owner.json.dumps({"models": [{"slug": "fixture-model"}]}).encode("utf-8")
    cat_file = workspace / "fixture-catalog.json"
    launch = {"direction": "host", "message": {"event": "launch", "executable": "fixture",
        "command": _owner.codex_transport.command("fixture", cat_file), "catalog_path": str(cat_file),
        "source_catalog_base64": _owner.base64.b64encode(src_cat).decode("ascii"),
        "source_catalog_sha256": _owner.codex_transport.digest(src_cat),
        "restricted_catalog_sha256": _owner.codex_transport.digest(_owner.codex_transport.restricted_catalog(src_cat))}}
    raw_lines = ("\n".join(_owner.json.dumps(r, ensure_ascii=False, separators=(",", ":"))
                           for r in [launch, *[{"direction": d, "message": m} for d, m in msgs]]) + "\n").encode("utf-8")
    output_text, proof = _owner.codex_transport.replay(raw_lines)
    receipt = {
        "schema_version": "newrouge.isolated-model-runner-receipt.v1",
        "model": proof["model"], "model_provider": proof["model_provider"],
        "model_identity": "openai/" + proof["model"], "model_identity_source": _owner.codex_transport.SOURCE,
        "model_identity_scope": "runtime_configuration", "evidence_policy": _owner.codex_transport.POLICY,
        "runtime_identity_verified": True, "model_identity_verified": False, "provider_identity_verified": False,
        "provider_reported_model": None, "provider_dispatch_count": "unknown", "model_identity_evidence": [proof],
        "model_tools": [], "request_count_observable": True, "model_request_count": 1, "runner_invocations": 1,
        "workspace": workspace.as_posix(), "output_chars": len(output_text),
    }
    stdout = _owner.json.dumps(receipt) + "\n"
    execution = {
        "command": _owner.adoption_review.runner_command(root, operation_id), "status": "completed", "returncode": 0,
        "runner_dispatch_count": 1, "active_elapsed_seconds": 1.0, "stdout": stdout,
        "stdout_base64": _owner.base64.b64encode(stdout.encode("utf-8")).decode("ascii"),
    }
    (home / "synthetic-fixture-origin.txt").write_text("Offline constructed bytes; no provider/OS execution.\n", encoding="utf-8")
    (home / "execution.json").write_bytes(_owner.adoption_review.raw(execution))
    (workspace / "output.json").write_bytes(output_text.encode("utf-8"))
