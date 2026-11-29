#!/usr/bin/env python3
"""Read-only Story 5.3 Reward incremental Task & Stage-4/5 binding verifier CLI.

Verifies all five Story 5.3 acceptance criteria against published B-route
records, Taskmaster triplet, cumulative MVG baselines, M1 BCL contracts,
standalone Reward.tscn human zones, Stage-4/Stage-5 semantics, Chapter 5
readiness, Chapter 6 gate, and isolated replay/recovery/anti-bypass probes
without modifying any repository file.

Strictly read-only on --root. Forbids --apply, --switch-default-b, --retire-a,
--write-tasks, --publish, --refresh-knowledge, --write, --commit,
--mutate-tasks, --set-status, --create-tasks, --create-readiness, --draft, and
--allow-unready. Fails closed with exit 2 if --skip-contract-probes is passed.
Exit 0 when all checks pass; exit 2 when blocked or arguments/paths are invalid.
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import argparse
import json

import _b_route_codec as codec
import _b_route_observability as observability
import _b_route_reward_incremental_binding as reward_bind


FORBIDDEN_MUTATION_FLAGS = (
    "--apply",
    "--switch-default-b",
    "--retire-a",
    "--write-tasks",
    "--publish",
    "--refresh-knowledge",
    "--write",
    "--commit",
    "--mutate-tasks",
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
            "valid read-only b-route-reward-binding-verify options",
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
        default=reward_bind.DEFAULT_PLAN_ID,
        help="Published B-route plan ID to verify",
    )
    parser.add_argument(
        "--adoption-operation-id",
        default=reward_bind.DEFAULT_ADOPTION_OPERATION_ID,
        help="Published pre-Task Story 5.2 adoption operation ID",
    )
    parser.add_argument(
        "--compile-operation-id",
        default=reward_bind.DEFAULT_3C_OPERATION_ID,
        help="Published Story 5.3 3C task compilation operation ID",
    )
    parser.add_argument(
        "--chapter4-operation-id",
        default=reward_bind.DEFAULT_CH4_OPERATION_ID,
        help="Published Story 5.3 Stage-4 binding operation ID",
    )
    parser.add_argument(
        "--stage5-operation-id",
        default=reward_bind.DEFAULT_STAGE5_OPERATION_ID,
        help="Published Story 5.3 Stage-5 obligations operation ID",
    )
    parser.add_argument(
        "--skip-contract-probes",
        action="store_true",
        default=False,
        help="Skip isolated AC-4/AC-5 contract probes (fails closed with exit 2)",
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
    invariants = {"incremental_binding_verified": False, **reward_bind.INVARIANTS}
    return {
        "schema_version": reward_bind.SCHEMA_VERSION,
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
            if flag in FORBIDDEN_MUTATION_FLAGS:
                raise codec.CodecError(codec.Diagnostic(
                    codec.ReasonCode.CONFLICT,
                    codec.Stage.CONTENT,
                    flag.removeprefix("--"),
                    "read-only b-route-reward-binding-verify CLI (no mutation/switch/draft flags)",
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
        plan_id = reward_bind.validate_id_arg(args.plan_id, "plan_id")
        adopt_op_id = reward_bind.validate_id_arg(args.adoption_operation_id, "adoption_operation_id")
        comp_op_id = reward_bind.validate_id_arg(args.compile_operation_id, "compile_operation_id")
        ch4_op_id = reward_bind.validate_id_arg(args.chapter4_operation_id, "chapter4_operation_id")
        s5_op_id = reward_bind.validate_id_arg(args.stage5_operation_id, "stage5_operation_id")
        if args.report is not None:
            reward_bind.validate_binding_report_path(root_resolved, args.report)
        if args.skip_contract_probes:
            raise codec.CodecError(codec.Diagnostic(
                codec.ReasonCode.CONFLICT,
                codec.Stage.CONTENT,
                "skip_contract_probes",
                "complete Story 5.3 verification with AC-4/AC-5 contract probes enabled",
                "--skip-contract-probes",
                None,
            ))
        payload = reward_bind.verify_reward_incremental_binding(
            root_resolved,
            plan_id=plan_id,
            adoption_operation_id=adopt_op_id,
            compile_operation_id=comp_op_id,
            chapter4_operation_id=ch4_op_id,
            stage5_operation_id=s5_op_id,
            include_contract_probes=True,
        )
        if args.report is not None:
            reward_bind.write_binding_report(root_resolved, args.report, payload)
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
