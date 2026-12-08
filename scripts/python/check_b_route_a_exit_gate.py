#!/usr/bin/env python3
"""Read-only Story 5.9 unified A-exit eligibility gate CLI (`dev_cli.py b-route-a-exit-gate`).

Strictly read-only on repository authorities. Rejects all mutation, revocation,
code-deletion, force, cached-allow, draft, allow-unready, and `--skip-*` flags
with exit code 2.
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import argparse
import json

import _b_route_a_exit_gate as a_exit_gate
import _b_route_codec as codec
import _b_route_observability as observability


FORBIDDEN_FLAGS: tuple[str, ...] = (
    "--apply",
    "--revoke",
    "--retire-a",
    "--delete-code",
    "--write",
    "--commit",
    "--publish",
    "--mutate-tasks",
    "--write-tasks",
    "--set-status",
    "--force",
    "--use-cached-allow",
    "--draft",
    "--allow-unready",
    "--refresh-knowledge",
    "--create-tasks",
    "--create-readiness",
)


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise codec.CodecError(codec.Diagnostic(
            codec.ReasonCode.INVALID_ARGUMENT,
            codec.Stage.TARGET,
            None,
            "valid Story 5.9 b-route-a-exit-gate CLI options",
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
        "--reconsume",
        default=None,
        help="Optional repository-relative path to a prior allowed eligibility report to re-verify against live authority",
    )
    parser.add_argument(
        "--require-scope-leases",
        action="store_true",
        help="Acquire shared policy/authority business scope leases during evaluation (fail closed on lock contention)",
    )
    parser.add_argument(
        "--require-allowed",
        action="store_true",
        help="Exit 2 unless eligibility_status is allowed and allowed is true",
    )
    parser.add_argument(
        "--report",
        default=None,
        help="Optional non-existing repository-relative non-reserved logs/**/*.json report output path",
    )
    return parser


def build_parser() -> argparse.ArgumentParser:
    return register_arguments(_Parser(
        description="Read-only Story 5.9 unified A-exit eligibility gate and post-allow drift verifier CLI.",
        allow_abbrev=False,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    ))


def _emit(payload: dict) -> None:
    print(json.dumps(payload, ensure_ascii=True, allow_nan=False, separators=(",", ":")))


def _failure(diagnostic: dict) -> dict:
    invariants = {
        **a_exit_gate.STATIC_INVARIANTS,
        "default_b_enabled": False,
        "scope_leases_acquired": False,
    }
    return {
        "schema_version": a_exit_gate.SCHEMA_VERSION,
        "ok": False,
        "eligibility_status": "blocked",
        "allowed": False,
        "reason_code": diagnostic["reason_code"],
        "lock_contended": False,
        "story_5_10_recommended_status": "blocked",
        "diagnostics": [diagnostic],
        **a_exit_gate.STATIC_INVARIANTS,
        "invariants": invariants,
    }


def main(argv: list[str] | None = None) -> int:
    """Strictly read-only Story 5.9 A-exit eligibility gate CLI."""
    sys.dont_write_bytecode = True
    argv = list(sys.argv[1:] if argv is None else argv)
    try:
        for token in argv:
            flag = token.split("=", 1)[0]
            if flag in FORBIDDEN_FLAGS or flag.startswith("--skip-"):
                raise codec.CodecError(codec.Diagnostic(
                    codec.ReasonCode.CONFLICT,
                    codec.Stage.CONTENT,
                    flag.removeprefix("--"),
                    "read-only b-route-a-exit-gate CLI (no apply/revoke/retire/delete/write/force/cached/skip flags)",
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
            a_exit_gate.validate_gate_report_path(root_resolved, args.report)
        payload = a_exit_gate.evaluate_a_exit_eligibility(
            root_resolved,
            prior_eligibility=args.reconsume,
            require_scope_leases=bool(args.require_scope_leases),
        )
        if args.report is not None:
            a_exit_gate.write_gate_report(root_resolved, args.report, payload)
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
        )
        _emit(_failure(diag.to_dict()))
        return 2

    _emit(payload)
    if payload.get("lock_contended"):
        return 2
    if args.reconsume is not None and not payload.get("allowed"):
        return 2
    if args.require_allowed and not payload.get("allowed"):
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
