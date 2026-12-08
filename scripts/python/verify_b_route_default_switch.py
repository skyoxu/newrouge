#!/usr/bin/env python3
"""Story 5.8 default-B policy switch CLI (`b-route-default-switch` & `b-route-default-switch-verify`).

- `main` (`dev_cli.py b-route-default-switch-verify`): strictly read-only verifier
  for Story 5.8 default-B policy switch, rejecting all mutation/switch/retire/draft/
  allow-unready/`--skip-*` flags (exit 2).
- `switch_main` (`dev_cli.py b-route-default-switch`): governed policy-switch
  execution CLI supporting `--stage inspect|rehearsal|switch` (defaults to read-only
  `inspect`), rejecting `--retire-a`, `--draft`, `--allow-unready`, and `--skip-*`.
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import argparse
import json

import _b_route_codec as codec
import _b_route_default_switch as default_switch
import _b_route_observability as observability


VERIFY_FORBIDDEN_FLAGS: tuple[str, ...] = (
    "--apply",
    "--write",
    "--commit",
    "--publish",
    "--mutate-tasks",
    "--enable-b",
    "--switch-default",
    "--switch-default-b",
    "--retire-a",
    "--write-tasks",
    "--refresh-knowledge",
    "--set-status",
    "--create-tasks",
    "--create-readiness",
    "--draft",
    "--allow-unready",
)

SWITCH_FORBIDDEN_FLAGS: tuple[str, ...] = (
    "--retire-a",
    "--mutate-tasks",
    "--write-tasks",
    "--refresh-knowledge",
    "--set-status",
    "--create-tasks",
    "--create-readiness",
    "--draft",
    "--allow-unready",
)


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise codec.CodecError(codec.Diagnostic(
            codec.ReasonCode.INVALID_ARGUMENT,
            codec.Stage.TARGET,
            None,
            "valid Story 5.8 default-switch CLI options",
            message,
            None,
        ))


def register_arguments(parser: argparse.ArgumentParser) -> argparse.ArgumentParser:
    parser.add_argument(
        "--root",
        default=".",
        help="Explicit repository root directory (defaults to current directory)",
    )
    parser.add_argument(
        "--record",
        default=default_switch.SWITCH_RECORD_PATH,
        help="Repository-relative path to default-switch-record.v1.json",
    )
    parser.add_argument(
        "--report",
        default=None,
        help="Optional non-existing repository-relative non-reserved logs/**/*.json report output path",
    )
    return parser


def register_switch_arguments(parser: argparse.ArgumentParser) -> argparse.ArgumentParser:
    parser.add_argument(
        "--root",
        default=".",
        help="Explicit repository root directory (defaults to current directory)",
    )
    parser.add_argument(
        "--stage",
        choices=("inspect", "rehearsal", "switch", "apply"),
        default="inspect",
        help="Governed switch stage: read-only inspect (default), isolated rehearsal, or live governed switch/apply",
    )
    parser.add_argument(
        "--operation-id",
        default=default_switch.DEFAULT_OPERATION_ID,
        help="Governed policy switch operation ID (default: OP-b-route-default-switch-58)",
    )
    parser.add_argument(
        "--rehearsal-log",
        default=None,
        help="Optional non-existing repository-relative non-reserved logs/**/*.json rehearsal receipt path",
    )
    parser.add_argument(
        "--report",
        default=None,
        help="Optional non-existing repository-relative non-reserved logs/**/*.json report output path",
    )
    return parser


def build_parser() -> argparse.ArgumentParser:
    return register_arguments(_Parser(
        description="Read-only Story 5.8 default-B policy switch verifier CLI.",
        allow_abbrev=False,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    ))


def build_switch_parser() -> argparse.ArgumentParser:
    return register_switch_arguments(_Parser(
        description="Governed Story 5.8 default-B policy switch rehearsal and commit CLI.",
        allow_abbrev=False,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    ))


def _emit(payload: dict) -> None:
    print(json.dumps(payload, ensure_ascii=True, allow_nan=False, separators=(",", ":")))


def _failure(diagnostic: dict) -> dict:
    invariants = {
        "default_b_enabled": False,
        "a_exit_blocked": True,
        **default_switch.STATIC_INVARIANTS,
    }
    return {
        "schema_version": default_switch.VERIFY_REPORT_SCHEMA,
        "ok": False,
        "status": "blocked",
        "reason_code": diagnostic["reason_code"],
        "diagnostics": [diagnostic],
        **invariants,
        "invariants": dict(invariants),
    }


def main(argv: list[str] | None = None) -> int:
    """Strictly read-only Story 5.8 verifier (`b-route-default-switch-verify`)."""
    sys.dont_write_bytecode = True
    argv = list(sys.argv[1:] if argv is None else argv)
    try:
        for token in argv:
            flag = token.split("=", 1)[0]
            if flag in VERIFY_FORBIDDEN_FLAGS or flag.startswith("--skip-"):
                raise codec.CodecError(codec.Diagnostic(
                    codec.ReasonCode.CONFLICT,
                    codec.Stage.CONTENT,
                    flag.removeprefix("--"),
                    "read-only b-route-default-switch-verify CLI (no mutation/switch/retire/draft/skip flags)",
                    token,
                    None,
                ))
        args = build_parser().parse_args(argv)
        if type(args.root) is not str or not args.root.strip():
            raise codec.CodecError(codec.Diagnostic(
                codec.ReasonCode.INVALID_ARGUMENT,
                codec.Stage.PATH,
                None,
                "nonempty repository root directory path",
                args.root,
                None,
            ))
        root_resolved = observability._validate_root(args.root)
        if args.report is not None:
            default_switch.validate_switch_report_path(root_resolved, args.report)
        payload = default_switch.verify_default_switch(
            root_resolved,
            record_path=args.record,
            run_isolated_probes=True,
        )
        if args.report is not None:
            default_switch.write_switch_report(root_resolved, args.report, payload)
    except codec.CodecError as err:
        _emit(_failure(err.diagnostic.to_dict()))
        return 2
    except (OSError, ValueError, UnicodeDecodeError) as err:
        diag = codec.Diagnostic(
            codec.ReasonCode.READ_ERROR if isinstance(err, OSError) else codec.ReasonCode.UNSAFE_PATH,
            codec.Stage.PATH,
            None,
            "valid readable repository path",
            str(err)[:200],
            None,
        ).to_dict()
        _emit(_failure(diag))
        return 2

    _emit(payload)
    return 0 if payload.get("ok") else 2


def switch_main(argv: list[str] | None = None) -> int:
    """Governed Story 5.8 switch CLI (`b-route-default-switch`)."""
    sys.dont_write_bytecode = True
    argv = list(sys.argv[1:] if argv is None else argv)
    try:
        for token in argv:
            flag = token.split("=", 1)[0]
            if flag in SWITCH_FORBIDDEN_FLAGS or flag.startswith("--skip-"):
                raise codec.CodecError(codec.Diagnostic(
                    codec.ReasonCode.CONFLICT,
                    codec.Stage.CONTENT,
                    flag.removeprefix("--"),
                    "governed b-route-default-switch CLI (no retire-a/task-mutation/draft/skip flags)",
                    token,
                    None,
                ))
        args = build_switch_parser().parse_args(argv)
        if type(args.root) is not str or not args.root.strip():
            raise codec.CodecError(codec.Diagnostic(
                codec.ReasonCode.INVALID_ARGUMENT,
                codec.Stage.PATH,
                None,
                "nonempty repository root directory path",
                args.root,
                None,
            ))
        root_resolved = observability._validate_root(args.root)
        codec.validate_business_id(args.operation_id)
        if args.rehearsal_log is not None:
            default_switch.validate_rehearsal_log_path(
                root_resolved,
                args.rehearsal_log,
                require_non_existing=(args.stage == "rehearsal"),
            )
        if args.report is not None:
            default_switch.validate_switch_report_path(root_resolved, args.report)
        if args.stage == "inspect":
            payload = default_switch.check_prerequisites(root_resolved, include_alignment_probes=True)
            payload["boundary"] = default_switch.verify_frozen_a_and_b_origin_boundary(root_resolved)
            payload["ok"] = bool(payload["ok"] and payload["boundary"]["ok"])
            payload["status"] = "ready_for_rehearsal" if payload["ok"] else "blocked"
        elif args.stage == "rehearsal":
            payload = default_switch.run_isolated_rehearsal(
                root_resolved,
                operation_id=args.operation_id,
                rehearsal_log_path=args.rehearsal_log,
            )
        else:
            payload = default_switch.apply_default_switch(
                root_resolved,
                operation_id=args.operation_id,
                rehearsal_log_path=args.rehearsal_log or default_switch.DEFAULT_REHEARSAL_LOG_PATH,
                write_record=True,
                include_alignment_probes=True,
            )
        if args.report is not None:
            default_switch.write_switch_report(root_resolved, args.report, payload)
    except codec.CodecError as err:
        _emit(_failure(err.diagnostic.to_dict()))
        return 2
    except (OSError, ValueError, UnicodeDecodeError) as err:
        diag = codec.Diagnostic(
            codec.ReasonCode.READ_ERROR if isinstance(err, OSError) else codec.ReasonCode.UNSAFE_PATH,
            codec.Stage.PATH,
            None,
            "valid readable repository path",
            str(err)[:200],
            None,
        ).to_dict()
        _emit(_failure(diag))
        return 2

    _emit(payload)
    return 0 if payload.get("ok") else 2


if __name__ == "__main__":
    _argv = list(sys.argv[1:])
    if "--command-mode" in _argv:
        _idx = _argv.index("--command-mode")
        if _idx + 1 < len(_argv) and _argv[_idx + 1] == "switch":
            raise SystemExit(switch_main(_argv[:_idx] + _argv[_idx + 2:]))
    if "--command-mode=switch" in _argv:
        raise SystemExit(switch_main([token for token in _argv if token != "--command-mode=switch"]))
    if any(token == "--stage" or token.startswith("--stage=") for token in _argv):
        raise SystemExit(switch_main(_argv))
    raise SystemExit(main(_argv))
