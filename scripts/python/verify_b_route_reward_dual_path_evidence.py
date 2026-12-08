#!/usr/bin/env python3
"""Read-only Story 5.7 Windows real-input Reward dual-path evidence verifier CLI.

Verifies committed docs/planning/b-route/reward-dual-path-evidence.v1.json,
tracked gameplay/scene/contract/triplet/plan/binding digests, all 23 AC-BR
items, 7-dimension evidence matrix, manual boundary preservation, and optional
local Windows VerificationScope / coverage-receipt.json artifacts without
mutating any repository file.

Strictly read-only on --root. Forbids --apply, --write, --commit, --publish,
--mutate-tasks, --enable-b, --switch-default, --switch-default-b, --retire-a,
--write-tasks, --refresh-knowledge, --set-status, --create-tasks,
--create-readiness, --draft, --allow-unready, and any --skip-* flag (exit 2).
Exit 0 when all checks pass; exit 2 when blocked or arguments/paths are invalid.
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import argparse
import json

import _b_route_codec as codec
import _b_route_observability as observability
import _b_route_reward_core_commands as reward_core
import _b_route_reward_dual_path_evidence as dual_path

FORBIDDEN_MUTATION_FLAGS: tuple[str, ...] = (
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


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise codec.CodecError(codec.Diagnostic(
            codec.ReasonCode.INVALID_ARGUMENT,
            codec.Stage.TARGET,
            None,
            "valid read-only b-route-reward-dual-path-verify options",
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
        "--plan-id",
        default=dual_path.DEFAULT_PLAN_ID,
        help="Published B-route plan ID to verify",
    )
    parser.add_argument(
        "--evidence",
        default=dual_path.EXPECTED_EVIDENCE_PATH,
        help="Repository-relative path to reward-dual-path-evidence.v1.json",
    )
    parser.add_argument(
        "--scope-report",
        default=None,
        help="Optional local repository-relative logs/**/*.json VerificationScope report",
    )
    parser.add_argument(
        "--receipt",
        action="append",
        default=[],
        help="Optional repeatable local repository-relative logs/**/*.json coverage-receipt.json report",
    )
    parser.add_argument(
        "--report",
        default=None,
        help="Optional non-existing repository-relative non-reserved logs/**/*.json report output path",
    )
    return parser


def build_parser() -> argparse.ArgumentParser:
    return register_arguments(_Parser(
        description=__doc__,
        allow_abbrev=False,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    ))


def _emit(payload: dict) -> None:
    print(json.dumps(payload, ensure_ascii=True, allow_nan=False, separators=(",", ":")))


def _failure(diagnostic: dict) -> dict:
    invariants = {
        "dual_path_evidence_verified": False,
        "automated_flow_passed": False,
        "runtime_verified": False,
        "default_b_enabled": False,
        **dual_path.STATIC_INVARIANTS,
    }
    return {
        "schema_version": dual_path.SCHEMA_VERSION,
        "ok": False,
        "status": "blocked",
        "reason_code": diagnostic["reason_code"],
        "diagnostics": [diagnostic],
        **invariants,
        "invariants": dict(invariants),
    }


def main(argv: list[str] | None = None) -> int:
    sys.dont_write_bytecode = True
    argv = list(sys.argv[1:] if argv is None else argv)
    try:
        for token in argv:
            flag = token.split("=", 1)[0]
            if flag in FORBIDDEN_MUTATION_FLAGS or flag.startswith("--skip-"):
                raise codec.CodecError(codec.Diagnostic(
                    codec.ReasonCode.CONFLICT,
                    codec.Stage.CONTENT,
                    flag.removeprefix("--"),
                    "read-only b-route-reward-dual-path-verify CLI (no mutation/switch/draft/skip flags)",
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
        plan_id = reward_core.validate_id_arg(args.plan_id, "plan_id")
        if args.report is not None:
            dual_path.validate_dual_path_report_path(root_resolved, args.report)
        payload = dual_path.verify_reward_dual_path_evidence(
            root_resolved,
            plan_id=plan_id,
            evidence_path=args.evidence,
            scope_report=args.scope_report,
            receipts=tuple(args.receipt or ()),
        )
        if args.report is not None:
            dual_path.write_dual_path_report(root_resolved, args.report, payload)
    except codec.CodecError as err:
        _emit(_failure(err.diagnostic.to_dict()))
        return 2
    except UnicodeDecodeError as err:
        diag = codec.Diagnostic(
            codec.ReasonCode.INVALID_UTF8,
            codec.Stage.CONTENT,
            None,
            "valid UTF-8 encoded repository file",
            str(err)[:200],
            None,
        ).to_dict()
        _emit(_failure(diag))
        return 2
    except ValueError as err:
        diag = codec.Diagnostic(
            codec.ReasonCode.UNSAFE_PATH,
            codec.Stage.PATH,
            None,
            "valid canonical repository path without reparse",
            str(err)[:200],
            None,
        ).to_dict()
        _emit(_failure(diag))
        return 2
    except OSError as err:
        diag = codec.Diagnostic(
            codec.ReasonCode.READ_ERROR,
            codec.Stage.PATH,
            None,
            "accessible repository path",
            str(err)[:200],
            None,
        ).to_dict()
        _emit(_failure(diag))
        return 2

    _emit(payload)
    return 0 if payload.get("ok") else 2


if __name__ == "__main__":
    raise SystemExit(main())
