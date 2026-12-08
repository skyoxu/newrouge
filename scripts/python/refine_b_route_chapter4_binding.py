#!/usr/bin/env python3
"""Governed Chapter 4 production contract and four-part binding CLI; no default B activation."""
import sys

sys.dont_write_bytecode = True

import argparse
from dataclasses import replace
import json
from pathlib import Path

import _b_route_chapter4_binding as service
import _b_route_codec as codec
import _b_route_commit as commit
import _b_route_commit_projection as projection
import _b_route_records as records
import _planning_apply_journal as journal

import _refine_b_route_chapter4_binding_stages as _stages
import _refine_b_route_chapter4_binding_published as _published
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
                "explicit b-route-chapter4-binding stage arguments",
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
        help="Governed Chapter 4 binding stage (preview|prepare|reserve|inspect|apply|verify|publish|read|recover-inspect|recover)",
    )
    parser.add_argument("--operation-id", required=True, help="Stable portable operation ID (FileId)")
    parser.add_argument(
        "--request",
        default=None,
        help="Repository-relative POSIX path to chapter4 binding request JSON (preview/prepare stages only)",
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


def _execute(args: argparse.Namespace) -> dict:
    return _stages._execute(_M, args)


def run(args: argparse.Namespace) -> int:
    sys.dont_write_bytecode = True
    operation_id = getattr(args, "operation_id", None)
    try:
        value = _execute(args)
    except codec.CodecError as error:
        if (
            isinstance(operation_id, str)
            and getattr(args, "root", None)
            and getattr(args, "stage", None) not in ("preview", "inspect", "recover-inspect", "read")
        ):
            try:
                service._validate_file_id(operation_id, "operation_id")
                service.append_event(
                    Path(args.root).resolve(),
                    operation_id,
                    str(getattr(args, "stage", "unknown")),
                    "blocked",
                    {"reason_code": error.diagnostic.reason_code.value},
                )
            except (codec.CodecError, OSError, ValueError):
                pass
        _emit(_blocked(error.diagnostic, operation_id))
        return 2
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RuntimeError) as error:
        _emit(
            _blocked(
                codec.Diagnostic(
                    codec.ReasonCode.IDENTITY_UNPROVABLE,
                    codec.Stage.BUNDLE,
                    operation_id,
                    "complete governed chapter4 binding operation",
                    f"{type(error).__name__}: {error}",
                ),
                operation_id,
            )
        )
        return 2
    _emit(value)
    return 2 if value.get("status") == "blocked" else 0


def _operation_hint(arguments: list[str]) -> str | None:
    for index, argument in enumerate(arguments):
        if argument.startswith("--operation-id="):
            return argument.split("=", 1)[1]
        if argument == "--operation-id" and index + 1 < len(arguments):
            return arguments[index + 1]
    return None


def main(argv=None) -> int:
    sys.dont_write_bytecode = True
    arguments = list(sys.argv[1:] if argv is None else argv)
    try:
        args = build_parser().parse_args(arguments)
    except codec.CodecError as error:
        _emit(_blocked(error.diagnostic, _operation_hint(arguments)))
        return 2
    return run(args)


if __name__ == "__main__":
    raise SystemExit(main())
