#!/usr/bin/env python3
"""Governed Story 5.10 conditional A-write revocation and bounded-block CLI (`dev_cli.py b-route-a-revocation`).

Enforces real-time Story 5.9 A-exit gate re-verification under shared scope leases before
revoking `a_write_allowed`. On repos where Story 5.9 returns `blocked` or `unknown`,
refuses revocation with exit code 2 on `--apply` and proves bounded block with zero
mutations on `--inspect` / `--verify-bounded-block` / `--verify-readiness`.
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import argparse
import json

import _b_route_a_revocation as a_revocation
import _b_route_codec as codec
import _b_route_observability as observability


FORBIDDEN_FLAGS: tuple[str, ...] = (
    "--force",
    "--use-cached-allow",
    "--bypass-59-gate",
    "--delete-code",
    "--delete-source",
    "--mutate-tasks",
    "--write-tasks",
    "--set-status",
    "--draft",
    "--allow-unready",
    "--refresh-knowledge",
    "--mark-done",
    "--create-tasks",
    "--create-readiness",
)


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise codec.CodecError(codec.Diagnostic(
            codec.ReasonCode.INVALID_ARGUMENT,
            codec.Stage.TARGET,
            None,
            "valid Story 5.10 b-route-a-revocation CLI options",
            message,
            None,
        ))


def register_arguments(parser: argparse.ArgumentParser) -> argparse.ArgumentParser:
    parser.add_argument(
        "--root",
        default=".",
        help="Explicit repository root directory (defaults to current directory)",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--inspect",
        action="store_true",
        help="Read-only inspection of live Story 5.9 gate, policy state, and Story 5.10 completion truth (default)",
    )
    mode.add_argument(
        "--verify-bounded-block",
        action="store_true",
        help="Read-only proof that unmet Story 5.9 prerequisites keep live repo boundedly blocked without disturbing default B",
    )
    mode.add_argument(
        "--verify-readiness",
        action="store_true",
        help="Read-only Story 5.10 readiness and bounded-block / completion-truth verifier",
    )
    mode.add_argument(
        "--completion-check",
        action="store_true",
        help="Read-only 3-requirement Story 5.10 completion truth gate check",
    )
    mode.add_argument(
        "--apply",
        action="store_true",
        help="Apply governed policy revocation (a_write_allowed=false) via journal/receipt/catalog after real-time Story 5.9 gate pass",
    )
    mode.add_argument(
        "--compensate",
        action="store_true",
        help="Apply governed policy-only compensation referencing --compensates-operation-id (never claims source-code restoration)",
    )
    mode.add_argument(
        "--recover",
        action="store_true",
        help="Recover an interrupted Story 5.10 revocation operation from journal/receipt without overwriting post-edits",
    )
    mode.add_argument(
        "--recover-inspect",
        action="store_true",
        help="Read-only recovery inspection for a Story 5.10 revocation operation",
    )
    parser.add_argument(
        "--operation-id",
        default=a_revocation.DEFAULT_OPERATION_ID,
        help="Governed operation ID (default: OP-b-route-a-revocation-510)",
    )
    parser.add_argument(
        "--prior-eligibility",
        default=None,
        help="Optional repository-relative path to a prior Story 5.9 allowed eligibility report for drift re-verification",
    )
    parser.add_argument(
        "--compensates-operation-id",
        default=None,
        help="Prior revocation operation ID referenced by --compensate",
    )
    parser.add_argument(
        "--require-scope-leases",
        action="store_true",
        help="Acquire shared business scope leases during read-only inspection/verification",
    )
    parser.add_argument(
        "--require-complete",
        action="store_true",
        help="Exit 2 unless all three Story 5.10 completion truth requirements are satisfied",
    )
    parser.add_argument(
        "--report",
        default=None,
        help="Optional non-existing repository-relative non-reserved logs/**/*.json report output path",
    )
    return parser


def build_parser() -> argparse.ArgumentParser:
    return register_arguments(_Parser(
        description="Governed Story 5.10 conditional A-write revocation, bounded-block, and completion-truth CLI.",
        allow_abbrev=False,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    ))


def _emit(payload: dict) -> None:
    print(json.dumps(payload, ensure_ascii=True, allow_nan=False, separators=(",", ":")))


def _failure(diagnostic: dict) -> dict:
    return {
        "schema_version": a_revocation.REPORT_SCHEMA,
        "ok": False,
        "revocation_status": "rejected",
        "applied": False,
        "published": False,
        "noop": False,
        "reason_code": diagnostic["reason_code"],
        "story_5_10_completed": False,
        "a_write_compatibility_retired": False,
        "story_5_10_status": "blocked",
        "diagnostics": [diagnostic],
        "invariants": {
            **a_revocation.STATIC_SAFETY_INVARIANTS,
            "a_write_compatibility_retired": False,
        },
    }


def main(argv: list[str] | None = None) -> int:
    """Governed Story 5.10 conditional A-write revocation CLI."""
    sys.dont_write_bytecode = True
    argv = list(sys.argv[1:] if argv is None else argv)
    try:
        for token in argv:
            head = token.split("=", 1)[0]
            if head in FORBIDDEN_FLAGS or head.startswith("--skip-"):
                raise codec.CodecError(codec.Diagnostic(
                    codec.ReasonCode.INVALID_ARGUMENT,
                    codec.Stage.TARGET,
                    head,
                    "governed Story 5.10 b-route-a-revocation option without bypass/force/source-delete/skip flags",
                    head,
                    None,
                ))

        args = build_parser().parse_args(argv)
        root_path = observability._validate_root(args.root)

        if args.report is not None:
            a_revocation.validate_revocation_report_path(root_path, args.report)

        if args.verify_bounded_block:
            result = a_revocation.verify_bounded_block(
                root_path,
                require_scope_leases=bool(args.require_scope_leases),
            )
            rc = 0 if result.get("ok") else 2
        elif args.verify_readiness:
            inspected = a_revocation.inspect_a_revocation(
                root_path,
                prior_eligibility=args.prior_eligibility,
                require_scope_leases=bool(args.require_scope_leases),
            )
            if not inspected.get("gate_allowed") and inspected.get("eligibility_status") in ("blocked", "unknown"):
                result = a_revocation.verify_bounded_block(
                    root_path,
                    require_scope_leases=bool(args.require_scope_leases),
                    inspected=inspected,
                )
            else:
                result = {**inspected, "mode": "verify_readiness"}
            rc = 0 if result.get("ok") else 2
        elif args.completion_check:
            result = a_revocation.evaluate_story_5_10_completion(root_path)
            rc = 0 if (result.get("ok") and (not args.require_complete or result.get("story_5_10_completed"))) else 2
        elif args.apply:
            result = a_revocation.apply_a_revocation(
                root_path,
                operation_id=args.operation_id,
                action="revoke_a_write_compatibility",
                prior_eligibility=args.prior_eligibility,
            )
            rc = 0 if result.get("ok") else 2
        elif args.compensate:
            result = a_revocation.apply_a_revocation(
                root_path,
                operation_id=args.operation_id,
                action="compensate_a_revocation",
                compensates_operation_id=args.compensates_operation_id,
            )
            rc = 0 if result.get("ok") else 2
        elif args.recover:
            result = a_revocation.recover_a_revocation(
                root_path,
                operation_id=args.operation_id,
                inspect_only=False,
            )
            rc = 0 if result.get("ok") else 2
        elif args.recover_inspect:
            result = a_revocation.recover_a_revocation(
                root_path,
                operation_id=args.operation_id,
                inspect_only=True,
            )
            rc = 0 if result.get("ok") else 2
        else:
            result = a_revocation.inspect_a_revocation(
                root_path,
                prior_eligibility=args.prior_eligibility,
                require_scope_leases=bool(args.require_scope_leases),
            )
            rc = 0 if (result.get("ok") and (not args.require_complete or result.get("story_5_10_completed"))) else 2

        if args.require_complete and not result.get("story_5_10_completed"):
            rc = 2

        if args.report is not None:
            a_revocation.write_revocation_report(root_path, args.report, result)

        _emit(result)
        return rc
    except codec.CodecError as err:
        _emit(_failure(err.diagnostic.to_dict()))
        return 2
    except Exception as exc:  # pragma: no cover - fail closed
        diag = codec.Diagnostic(
            codec.ReasonCode.IDENTITY_UNPROVABLE,
            codec.Stage.BUNDLE,
            None,
            "valid Story 5.10 b-route-a-revocation execution",
            f"{type(exc).__name__}: {exc}",
            None,
        ).to_dict()
        _emit(_failure(diag))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
