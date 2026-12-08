#!/usr/bin/env python3
"""Governed Stage-5 MVG obligations or legal other_verification binding CLI; no default B activation."""
import sys

sys.dont_write_bytecode = True

import argparse
from dataclasses import replace
import json
from pathlib import Path

import _b_route_codec as codec
import _b_route_commit as commit
import _b_route_commit_projection as projection
import _b_route_records as records
import _b_route_stage5_obligations as service
import _planning_apply_journal as journal

import _bind_b_route_stage5_obligations_stages as _stages
import _bind_b_route_stage5_obligations_published as _published
from _plan_mvg_runtime import _LiveModuleProxy

_M = _LiveModuleProxy()
_M.bind(globals())


STAGES = (
    "preview",
    "prepare",
    "reserve",
    "inspect",
    "apply",
    "verify",
    "publish",
    "read",
    "recover-inspect",
    "recover",
)
FLAGS = {
    "readiness": False,
    "runtime_verified": False,
    "default_b_enabled": False,
}


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise codec.CodecError(
            codec.Diagnostic(
                codec.ReasonCode.INVALID_ARGUMENT,
                codec.Stage.PATH,
                None,
                "explicit b-route-stage5-obligations stage arguments",
                message,
                None,
            )
        )


def register_arguments(parser: argparse.ArgumentParser) -> argparse.ArgumentParser:
    parser.add_argument("--root", default=".", help="Explicit repository root")
    parser.add_argument(
        "--stage",
        choices=STAGES,
        required=True,
        help="Governed Stage-5 obligations stage (preview|prepare|reserve|inspect|apply|verify|publish|read|recover-inspect|recover)",
    )
    parser.add_argument("--operation-id", required=True, help="Stable portable operation ID (FileId)")
    parser.add_argument(
        "--request",
        default=None,
        help="Repository-relative POSIX path to stage5 obligations request JSON (preview/prepare stages only)",
    )
    parser.set_defaults(func=run)
    return parser


def build_parser() -> argparse.ArgumentParser:
    return register_arguments(_Parser(description=__doc__, allow_abbrev=False))


def _blocked(diagnostic: codec.Diagnostic, operation_id: str | None) -> dict:
    if isinstance(operation_id, str):
        try:
            operation_id.encode("utf-8")
        except UnicodeEncodeError:
            operation_id = None
    if diagnostic.entity_id is None and operation_id is not None:
        diagnostic = replace(diagnostic, entity_id=operation_id)
    diag_dict = diagnostic.to_dict()
    attribution = service.extract_mismatch_attribution(diag_dict)
    return {
        "status": "blocked",
        "producer": service.PRODUCER,
        "operation_id": operation_id,
        "scope_ids": None,
        "state": None,
        "formal_adoption": False,
        "return_stage": attribution["return_stage"] if attribution else None,
        "mismatch_attribution": attribution,
        **FLAGS,
        "diagnostics": [diag_dict],
    }


def _emit(value: dict) -> None:
    print(json.dumps(value, ensure_ascii=True, allow_nan=False))


def _guard_stage5_operation(root: Path, op_id: str) -> dict:
    """Verify op_id (if present in operation inventory) belongs to stage5_obligations."""
    graph = journal.operation_state_graph(root)
    inv_map = {r["operation_id"]: r for r in graph["operations"]}
    if op_id in inv_map:
        op_row = inv_map[op_id]
        if op_row["schema_version"] != service.OPERATION_SCHEMA:
            raise codec.CodecError(
                codec.Diagnostic(
                    codec.ReasonCode.SCHEMA_MISMATCH,
                    codec.Stage.BUNDLE,
                    op_id,
                    service.OPERATION_SCHEMA,
                    op_row["schema_version"],
                    journal._operation_ref(op_id),
                )
            )
    return graph


def _execute(args: argparse.Namespace) -> dict:
    return _stages._execute(_M, args)


def run(args: argparse.Namespace) -> int:
    try:
        payload = _execute(args)
    except codec.CodecError as error:
        _emit(_blocked(error.diagnostic, getattr(args, "operation_id", None)))
        return 2 if error.diagnostic.reason_code is codec.ReasonCode.INVALID_ARGUMENT else 1
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as error:
        diagnostic = codec.Diagnostic(
            codec.ReasonCode.IDENTITY_UNPROVABLE,
            codec.Stage.BUNDLE,
            getattr(args, "operation_id", None),
            "complete governed stage5 obligations stage",
            f"{type(error).__name__}: {error}",
            None,
        )
        _emit(_blocked(diagnostic, getattr(args, "operation_id", None)))
        return 1
    _emit(payload)
    return 1 if payload.get("status") == "blocked" else 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except codec.CodecError as error:
        _emit(_blocked(error.diagnostic, None))
        return 2
    return run(args)


if __name__ == "__main__":
    raise SystemExit(main())
