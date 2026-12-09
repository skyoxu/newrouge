"""Entrypoint parity handoff inputs."""

from __future__ import annotations

from typing import Any


def _audit_handoff_consumers(_owner, root_path):
    consumers_status: list[dict[str, Any]] = []
    missing_consumers: list[str] = []
    consumer_ok_map: dict[str, bool] = {}
    for rel in _owner.EPIC3_CONSUMERS:
        p = root_path / rel
        exists = p.is_file()
        req_syms = _owner._CONSUMER_REQUIRED_SYMBOLS.get(rel, ())
        wired, missing_syms = _owner._verify_consumer_wiring(p, req_syms) if exists else (False, list(req_syms))
        row_ok = exists and wired
        consumer_ok_map[rel] = row_ok
        consumers_status.append(
            {
                "path": rel,
                "exists": exists,
                "wired": wired,
                "missing_symbols": missing_syms,
                "sha256": _owner._file_sha256_or_none(p) if exists else None,
            }
        )
        if not row_ok:
            missing_consumers.append(rel if not exists else f"{rel}:missing({','.join(missing_syms)})")
    return consumers_status, missing_consumers, consumer_ok_map


def _audit_handoff_cli(_owner, root_path):
    dev_cli_path = root_path / "scripts/python/dev_cli.py"
    ast_subcommands = _owner._extract_dev_cli_subcommands(dev_cli_path)
    cli_status: list[dict[str, Any]] = []
    missing_cli: list[str] = []
    cli_ok_map: dict[str, bool] = {}
    for cmd_name in _owner.EPIC3_CLI_COMMANDS:
        registered = cmd_name in ast_subcommands
        cli_ok_map[cmd_name] = registered
        cli_status.append({"command": cmd_name, "registered_in_dev_cli": registered})
        if not registered:
            missing_cli.append(cmd_name)
    return cli_status, missing_cli, cli_ok_map


def _audit_handoff_docs(_owner, root_path):
    docs_status: list[dict[str, Any]] = []
    missing_docs: list[str] = []
    doc_ok_map: dict[str, bool] = {}
    for rel in _owner.EPIC3_OWNING_DOCS:
        p = root_path / rel
        exists = p.is_file()
        req_anchors = _owner._DOC_REQUIRED_ANCHORS.get(rel, ())
        missing_anchors: list[str] = []
        if exists and req_anchors:
            text = p.read_text(encoding="utf-8")
            missing_anchors = [anc for anc in req_anchors if anc not in text]
        row_ok = exists and not missing_anchors
        doc_ok_map[rel] = row_ok
        docs_status.append(
            {
                "path": rel,
                "exists": exists,
                "anchors_verified": row_ok,
                "missing_anchors": missing_anchors,
                "sha256": _owner._file_sha256_or_none(p) if exists else None,
            }
        )
        if not row_ok:
            missing_docs.append(rel if not exists else f"{rel}:missing_anchor({','.join(missing_anchors)})")
    return docs_status, missing_docs, doc_ok_map


def _audit_handoff_parity(_owner, root_path, task_ids):
    per_task_parity: list[dict[str, Any]] = []
    traceable_event_refs: list[dict[str, Any]] = []
    for raw_id in task_ids or []:
        p_res = _owner.evaluate_entrypoint_parity(root_path, task_id=raw_id)
        per_task_parity.append(p_res)
        tid_val = p_res.get("task_id")
        if tid_val is not None:
            rdy_rel = f"logs/ci/chapter5/readiness/task-{tid_val}.json"
            rdy_p = root_path / rdy_rel
            if rdy_p.is_file():
                traceable_event_refs.append(
                    {"task_id": tid_val, "kind": "chapter5_readiness", "path": rdy_rel, "sha256": _owner._file_sha256_or_none(rdy_p)}
                )
            ev_rel = f"{_owner.ch6_gate.DEFAULT_EVENTS_DIR}/task-{tid_val}/chapter6-gate-events.jsonl"
            ev_p = root_path / ev_rel
            if ev_p.is_file():
                traceable_event_refs.append(
                    {"task_id": tid_val, "kind": "chapter6_gate_events", "path": ev_rel, "sha256": _owner._file_sha256_or_none(ev_p)}
                )
    return per_task_parity, traceable_event_refs
