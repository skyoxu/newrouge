"""Dispatch governed binding stages and validate their results."""

import argparse

from pathlib import Path


def _execute(m, args: argparse.Namespace) -> dict:
    m.codec.validate_json_value(args.operation_id)
    m.service._validate_file_id(args.operation_id, "operation_id")
    if args.stage not in m.STAGES:
        raise m.codec.CodecError(
            m.codec.Diagnostic(
                m.codec.ReasonCode.INVALID_ARGUMENT,
                m.codec.Stage.PATH,
                args.operation_id,
                "|".join(m.STAGES),
                args.stage,
            )
        )
    needs_request = args.stage in ("preview", "prepare")
    if needs_request != (args.request is not None):
        raise m.codec.CodecError(
            m.codec.Diagnostic(
                m.codec.ReasonCode.INVALID_ARGUMENT,
                m.codec.Stage.PATH,
                args.operation_id,
                "--request is required on preview/prepare only and forbidden on all other stages",
                {"stage": args.stage, "request_supplied": args.request is not None},
            )
        )
    root = Path(args.root).resolve()
    op_id = args.operation_id
    commit_stage = args.stage in ("apply", "verify", "publish", "read", "recover-inspect", "recover")

    value = _dispatch(m, args, root, op_id)
    m.codec.validate_json_value(value)
    if type(value) is not dict:
        raise m.codec.CodecError(
            m.codec.Diagnostic(
                m.codec.ReasonCode.INVALID_TYPE,
                m.codec.Stage.BUNDLE,
                op_id,
                "service result object",
                type(value).__name__,
            )
        )
    for key, expected_val in m.FLAGS.items():
        if value.get(key, False) is not expected_val:
            raise m.codec.CodecError(
                m.codec.Diagnostic(
                    m.codec.ReasonCode.CONFLICT,
                    m.codec.Stage.BUNDLE,
                    op_id,
                    m.FLAGS,
                    {k: value.get(k) for k in m.FLAGS},
                )
            )
    if commit_stage:
        expected_formal = value.get("published") is True or value.get("status") == "committed"
        if value.get("formal_adoption", False) is not expected_formal:
            raise m.codec.CodecError(
                m.codec.Diagnostic(
                    m.codec.ReasonCode.CONFLICT,
                    m.codec.Stage.BUNDLE,
                    op_id,
                    "formal_adoption only for validated committed publication",
                    args.stage,
                )
            )
    return {
        "producer": m.service.PRODUCER,
        **value,
        **m.FLAGS,
    }


def _dispatch(m, args, root, op_id):
    if args.stage == "preview":
        value = m.service.preview(root, operation_id=op_id, request_ref=args.request)
    elif args.stage == "prepare":
        value = m.service.prepare(root, operation_id=op_id, request_ref=args.request)
    elif args.stage == "reserve":
        value = m.service.reserve(root, operation_id=op_id)
    elif args.stage == "inspect":
        value = m.service.inspect(root, operation_id=op_id)
    elif args.stage == "read":
        value = m._published._read(m, root, op_id)
    elif args.stage == "recover-inspect":
        value = m.commit.inspect_recovery(root, operation_id=op_id)
    elif args.stage == "recover":
        value = m.commit.recover(root, operation_id=op_id)
        try:
            event_log = m.service.append_event(
                root,
                op_id,
                "recover",
                str(value.get("state") or value.get("status") or "recovered"),
                {"published": value.get("published"), "noop": value.get("noop")},
            )
            value = {**value, "event_log": event_log}
        except OSError as exc:
            raise m.codec.CodecError(
                m.codec.Diagnostic(
                    m.codec.ReasonCode.IDENTITY_UNPROVABLE,
                    m.codec.Stage.BUNDLE,
                    op_id,
                    "writable chapter4 binding event audit log",
                    f"{type(exc).__name__}: {exc}",
                    f"{m.service.EVENTS_BASE}/{op_id}/events.jsonl",
                )
            ) from exc
    else:
        value = m.commit.execute(root, operation_id=op_id, stage=args.stage)
        try:
            event_log = m.service.append_event(
                root,
                op_id,
                args.stage,
                str(value.get("state") or args.stage),
                {"published": value.get("published"), "noop": value.get("noop")},
            )
            value = {**value, "event_log": event_log}
        except OSError as exc:
            raise m.codec.CodecError(
                m.codec.Diagnostic(
                    m.codec.ReasonCode.IDENTITY_UNPROVABLE,
                    m.codec.Stage.BUNDLE,
                    op_id,
                    "writable chapter4 binding event audit log",
                    f"{type(exc).__name__}: {exc}",
                    f"{m.service.EVENTS_BASE}/{op_id}/events.jsonl",
                )
            ) from exc

    return value
