#!/usr/bin/env python3
"""Core CI, gate, smoke, preflight, and image-generation handlers for dev_cli."""

from __future__ import annotations

import argparse
import base64
import datetime as dt
import functools
import json
import os
import sys
from pathlib import Path
from typing import Any, Callable

from dev_cli_builders import (
    DEFAULT_GATE_BUNDLE_TASK_FILES,
    build_gate_bundle_hard_cmd,
    build_legacy_ci_pipeline_cmd,
    build_preflight_cmd,
    build_quality_gates_cmd,
    build_run_dotnet_cmd,
    build_run_gdunit_full_cmd,
    build_run_gdunit_hard_cmd,
    build_smoke_strict_cmd,
)
from local_hard_checks_harness import run_local_hard_checks
from solution_resolver import resolve_test_solution_path


def _resolve_cli_mod(cli_mod: Any) -> Any:
    if cli_mod is not None:
        return cli_mod
    import dev_cli

    return dev_cli


def _read_prompt(args: argparse.Namespace) -> str:
    if str(args.prompt or "").strip():
        return str(args.prompt).strip()
    if str(args.prompt_file or "").strip():
        return Path(args.prompt_file).read_text(encoding="utf-8").strip()
    raise ValueError("prompt is required via --prompt or --prompt-file")


def _write_json_manifest(manifest_path: Path | None, manifest: dict[str, object]) -> None:
    if manifest_path is None:
        return
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _build_image_context(args: argparse.Namespace, prompt: str) -> tuple[dict[str, object], dict[str, Any]]:
    model = str(args.model or os.environ.get("AIARTMIRROR_IMAGE_MODEL") or "gpt-image-2").strip() or "gpt-image-2"
    group = str(args.group or os.environ.get("AIARTMIRROR_IMAGE_GROUP") or "").strip()
    base_url = str(args.base_url or os.environ.get("AIARTMIRROR_BASE_URL") or "").strip()
    api_key_env = str(args.api_key_env or "AIARTMIRROR_API_KEY").strip() or "AIARTMIRROR_API_KEY"
    api_key = str(os.environ.get(api_key_env) or "").strip()
    output_path = Path(args.out)
    manifest_path = Path(args.manifest_out) if str(args.manifest_out or "").strip() else None
    manifest: dict[str, object] = {
        "prompt": prompt, "model": model, "group": group or None, "size": args.size,
        "quality": args.quality, "background": args.background or "",
        "output_format": args.output_format, "response_format": args.response_format,
        "api_key_env": api_key_env, "base_url": base_url or None,
        "out": str(output_path), "dry_run": bool(args.dry_run),
    }
    ctx = {
        "model": model, "group": group, "base_url": base_url, "api_key_env": api_key_env,
        "api_key": api_key, "output_path": output_path, "manifest_path": manifest_path,
    }
    return manifest, ctx


def _request_generated_image(cli_mod: Any, args: argparse.Namespace, prompt: str, ctx: dict[str, Any]) -> Any:
    client = cli_mod._create_openai_image_client(
        api_key=ctx["api_key"],
        base_url=ctx["base_url"],
        timeout=float(args.timeout),
    )
    request_kwargs: dict[str, object] = {
        "model": ctx["model"],
        "prompt": prompt,
        "size": args.size,
        "quality": args.quality,
        "output_format": args.output_format,
        "response_format": args.response_format,
    }
    if args.background:
        request_kwargs["background"] = args.background
    if ctx["group"]:
        request_kwargs["extra_headers"] = {"X-Image-Group": ctx["group"]}
    return client.images.generate(**request_kwargs)


def cmd_generate_image(args: argparse.Namespace, *, cli_mod: Any = None) -> int:
    """Generate an image through the OpenAI-compatible image endpoint."""

    mod = _resolve_cli_mod(cli_mod)
    try:
        prompt = _read_prompt(args)
    except Exception as exc:  # noqa: BLE001
        print(f"[dev_cli] error: {exc}", file=sys.stderr)
        return 2

    manifest, ctx = _build_image_context(args, prompt)
    if args.dry_run:
        _write_json_manifest(ctx["manifest_path"], manifest)
        print("[dev_cli] generate-image dry-run complete")
        return 0
    if not ctx["api_key"]:
        print(f"[dev_cli] error: environment variable {ctx['api_key_env']} is not set", file=sys.stderr)
        return 2

    try:
        response = _request_generated_image(mod, args, prompt, ctx)
    except Exception as exc:  # noqa: BLE001
        print(f"[dev_cli] error: image generation failed: {exc}", file=sys.stderr)
        return 1

    data = getattr(response, "data", None) or []
    first = data[0] if data else None
    if first is None:
        print("[dev_cli] error: image generation returned no image payload", file=sys.stderr)
        return 1
    image_b64 = str(getattr(first, "b64_json", "") or "").strip()
    if not image_b64:
        print("[dev_cli] error: only b64_json image responses are currently supported", file=sys.stderr)
        return 1

    output_path: Path = ctx["output_path"]
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(base64.b64decode(image_b64))
    manifest["revised_prompt"] = str(getattr(first, "revised_prompt", "") or "").strip() or None
    manifest["created"] = getattr(response, "created", None)
    _write_json_manifest(ctx["manifest_path"], manifest)
    print(f"[dev_cli] generated image: {output_path}")
    return 0


def cmd_run_ci_basic(args: argparse.Namespace, *, cli_mod: Any = None) -> int:
    """Run hard gate bundle, with optional legacy preflight appended."""

    mod = _resolve_cli_mod(cli_mod)
    default_files = getattr(mod, "DEFAULT_GATE_BUNDLE_TASK_FILES", DEFAULT_GATE_BUNDLE_TASK_FILES)
    task_files = list(args.task_file or default_files)
    gate_cmd = build_gate_bundle_hard_cmd(
        delivery_profile=args.delivery_profile,
        task_files=task_files,
        out_dir=args.out_dir,
        run_id=args.run_id,
    )
    rc = mod.run(gate_cmd)
    if rc != 0 or not args.legacy_preflight:
        return rc
    if not args.godot_bin:
        print("[dev_cli] error: --godot-bin is required when --legacy-preflight is enabled", file=sys.stderr)
        return 2
    resolver = getattr(mod, "resolve_test_solution_path", resolve_test_solution_path)
    solution = resolver(args.solution)
    return mod.run(
        build_legacy_ci_pipeline_cmd(
            solution=solution,
            configuration=args.configuration,
            godot_bin=args.godot_bin,
        )
    )


def cmd_run_quality_gates(args: argparse.Namespace, *, cli_mod: Any = None) -> int:
    """Run quality_gates.py all with optional hard GdUnit and smoke."""

    mod = _resolve_cli_mod(cli_mod)
    resolver = getattr(mod, "resolve_test_solution_path", resolve_test_solution_path)
    solution = resolver(args.solution)
    return mod.run(
        build_quality_gates_cmd(
            solution=solution,
            configuration=args.configuration,
            build_solutions=bool(args.build_solutions),
            godot_bin=args.godot_bin,
            delivery_profile=args.delivery_profile,
            task_files=list(args.task_file or []),
            out_dir=args.out_dir,
            run_id=args.run_id,
            gdunit_hard=bool(args.gdunit_hard),
            smoke=bool(args.smoke),
        )
    )


def cmd_run_gdunit_hard(args: argparse.Namespace, *, cli_mod: Any = None) -> int:
    """Run hard GdUnit set (Adapters/Config + Security)."""

    mod = _resolve_cli_mod(cli_mod)
    return mod.run(build_run_gdunit_hard_cmd(godot_bin=args.godot_bin, report_dir="logs/e2e/dev-cli/gdunit-hard"))


def cmd_run_gdunit_full(args: argparse.Namespace, *, cli_mod: Any = None) -> int:
    """Run a broad GdUnit set (Adapters + Security + Integration + UI)."""

    mod = _resolve_cli_mod(cli_mod)
    return mod.run(build_run_gdunit_full_cmd(godot_bin=args.godot_bin))


def cmd_run_preflight(args: argparse.Namespace, *, cli_mod: Any = None) -> int:
    """Run local pre-flight checks (dotnet --info + core tests)."""

    mod = _resolve_cli_mod(cli_mod)
    return mod.run(build_preflight_cmd(test_project=args.test_project, configuration=args.configuration))


def _acceptance_preflight_out_dir(task_id: str, stage: str, out_dir: str) -> Path:
    """Resolve the output directory for acceptance preflight artifacts."""

    if str(out_dir or "").strip():
        return Path(out_dir)
    task_label = f"task-{task_id}" if str(task_id or "").strip() else "task-current"
    return Path("logs") / "ci" / dt.date.today().isoformat() / f"acceptance-preflight-{task_label}-{stage}"


def _build_acceptance_preflight_cmd(script_name: str, *, task_id: str, stage: str, out_path: Path) -> list[str]:
    """Build one acceptance preflight command."""
    cmd = ["py", "-3", f"scripts/python/{script_name}", "--stage", stage, "--out", str(out_path).replace("\\", "/")]
    if str(task_id or "").strip():
        cmd.extend(["--task-id", str(task_id)])
    return cmd


def _has_b_route_presence(root: Path) -> bool:
    import _b_route_chapter6_gate as ch6_gate

    presence = ch6_gate.detect_b_route_presence(root, None)
    return bool(
        presence.get("has_b_traces")
        or presence.get("capability_apply_pending")
        or presence.get("pending_journals")
        or presence.get("na_labels")
    )


def _enforce_dev_cli_task_gate(root: Path, task_id: str, *, consumer: str) -> int | None:
    """Enforce the unified Chapter 6 gate on task-scoped dev_cli subcommands."""

    if not str(task_id or "").strip():
        return None
    import _b_route_chapter6_gate as ch6_gate

    gate_res = ch6_gate.enforce_internal_script_gate(root, str(task_id), consumer=consumer)
    if not gate_res.get("ok"):
        print(ch6_gate.format_gate_block_message(consumer, gate_res), file=sys.stderr)
        print(json.dumps(gate_res, ensure_ascii=True, allow_nan=False, separators=(",", ":")))
        return 2
    return None


def cmd_run_acceptance_preflight(args: argparse.Namespace, *, cli_mod: Any = None) -> int:
    """Run the lightweight acceptance refs + anchors preflight."""

    mod = _resolve_cli_mod(cli_mod)
    root = mod.REPO_ROOT
    raw_tid = str(args.task_id or "")
    if not raw_tid.strip():
        if _has_b_route_presence(root):
            print(
                "[run-acceptance-preflight] BLOCKED by b-route-chapter6-gate: "
                "--task-id is required on B-route repositories",
                file=sys.stderr,
            )
            payload = {
                "ok": False, "reason_code": "invalid_argument",
                "reason": "task_id_required_on_b_route_repository", "return_stage": "5",
                "runtime_verified": False, "default_b_enabled": False,
            }
            print(json.dumps(payload, ensure_ascii=True, allow_nan=False, separators=(",", ":")))
            return 2
    else:
        gate_fn = getattr(mod, "_enforce_dev_cli_task_gate", _enforce_dev_cli_task_gate)
        blocked_rc = gate_fn(root, raw_tid, consumer="run-acceptance-preflight")
        if blocked_rc is not None:
            return blocked_rc

    out_dir = _acceptance_preflight_out_dir(task_id=args.task_id, stage=args.stage, out_dir=args.out_dir)
    refs_cmd = _build_acceptance_preflight_cmd(
        "validate_acceptance_refs.py",
        task_id=args.task_id,
        stage=args.stage,
        out_path=out_dir / "acceptance-refs.json",
    )
    refs_rc = mod.run(refs_cmd)
    if refs_rc != 0:
        return refs_rc
    anchors_cmd = _build_acceptance_preflight_cmd(
        "validate_acceptance_anchors.py",
        task_id=args.task_id,
        stage=args.stage,
        out_path=out_dir / "acceptance-anchors.json",
    )
    return mod.run(anchors_cmd)


def cmd_run_local_hard_checks(args: argparse.Namespace, *, cli_mod: Any = None) -> int:
    """Run local hard checks via the protocolized harness wrapper."""

    mod = _resolve_cli_mod(cli_mod)
    default_files = getattr(mod, "DEFAULT_GATE_BUNDLE_TASK_FILES", DEFAULT_GATE_BUNDLE_TASK_FILES)
    resolver = getattr(mod, "resolve_test_solution_path", resolve_test_solution_path)
    harness = getattr(mod, "run_local_hard_checks", run_local_hard_checks)
    task_files = list(args.task_file or default_files)
    solution = resolver(args.solution)
    extra_kwargs = {"skip_project_health": True} if bool(getattr(args, "skip_project_health", False)) else {}
    return harness(
        solution=solution,
        configuration=args.configuration,
        godot_bin=args.godot_bin,
        delivery_profile=args.delivery_profile,
        task_files=task_files,
        out_dir=args.out_dir,
        run_id=args.run_id,
        timeout_sec=args.timeout_sec,
        **extra_kwargs,
        run_fn=mod.run,
    )


def cmd_run_local_hard_checks_preflight(args: argparse.Namespace, *, cli_mod: Any = None) -> int:
    """Run the lightweight 6.9 preflight: gate bundle + dotnet only."""

    mod = _resolve_cli_mod(cli_mod)
    default_files = getattr(mod, "DEFAULT_GATE_BUNDLE_TASK_FILES", DEFAULT_GATE_BUNDLE_TASK_FILES)
    task_files = list(args.task_file or default_files)
    gate_rc = mod.run(
        build_gate_bundle_hard_cmd(
            delivery_profile=args.delivery_profile,
            task_files=task_files,
            out_dir=args.out_dir,
            run_id=args.run_id,
        )
    )
    if gate_rc != 0:
        return gate_rc
    resolver = getattr(mod, "resolve_test_solution_path", resolve_test_solution_path)
    solution = resolver(args.solution)
    return mod.run(build_run_dotnet_cmd(solution=solution, configuration=args.configuration))


def cmd_run_smoke_strict(args: argparse.Namespace, *, cli_mod: Any = None) -> int:
    """Run strict headless smoke against Main scene."""

    mod = _resolve_cli_mod(cli_mod)
    return mod.run(build_smoke_strict_cmd(godot_bin=args.godot_bin, timeout_sec=args.timeout_sec))


def _bind_cli_handler(fn: Callable[..., int], cli_mod: Any) -> Callable[[argparse.Namespace], int]:
    @functools.wraps(fn)
    def _wrapped(args: argparse.Namespace) -> int:
        return fn(args, cli_mod=cli_mod)

    return _wrapped


_CORE_HANDLER_FUNCS = (
    cmd_generate_image,
    cmd_run_ci_basic,
    cmd_run_quality_gates,
    cmd_run_gdunit_hard,
    cmd_run_gdunit_full,
    cmd_run_preflight,
    cmd_run_acceptance_preflight,
    cmd_run_local_hard_checks,
    cmd_run_local_hard_checks_preflight,
    cmd_run_smoke_strict,
)


def bind_core_handlers(cli_mod: Any) -> dict[str, Callable[[argparse.Namespace], int]]:
    """Bind core handlers to the live dev_cli module instance for mock.patch seams."""

    return {fn.__name__: _bind_cli_handler(fn, cli_mod) for fn in _CORE_HANDLER_FUNCS}
