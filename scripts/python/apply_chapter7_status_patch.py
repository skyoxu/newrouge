#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

import argparse
from copy import deepcopy
import datetime as dt
import json
import os
import re
from pathlib import Path
from typing import Any

import sys
_MODULE_DIR = str(Path(__file__).resolve().parent)
if _MODULE_DIR not in sys.path:
    sys.path.insert(0, _MODULE_DIR)

import _apply_chapter7_status_patch_artifacts as _artifacts
import _apply_chapter7_status_patch_governed as _governed
import _apply_chapter7_status_patch_mutate as _mutate
from _plan_mvg_runtime import _LiveModuleProxy

_M = _LiveModuleProxy()
_M.bind(globals())

_STRICT_TASK_ID_RE = re.compile(r'^[1-9][0-9]*$', re.ASCII)
_MATURE_DONE_STATUSES = frozenset({'done', 'completed', 'complete'})


def _today() -> str:
    return _artifacts._today(_M)


def _load_json(path: Path) -> Any:
    return _artifacts._load_json(_M, path)


def _write_json(path: Path, payload: Any) -> None:
    return _artifacts._write_json(_M, path, payload)


def _apply_master_status(data: dict[str, Any], *, task_id: int, to_status: str) -> bool:
    return _artifacts._apply_master_status(_M, data, task_id=task_id, to_status=to_status)


def _apply_view_status(data: list[dict[str, Any]], *, task_id: int, to_status: str) -> bool:
    return _artifacts._apply_view_status(_M, data, task_id=task_id, to_status=to_status)


def _infer_repo_root_for_task_file(path: Path, *, explicit_repo_root: Path | None = None) -> Path | None:
    return _artifacts._infer_repo_root_for_task_file(_M, path, explicit_repo_root=explicit_repo_root)


def _extract_status_from_doc(doc: Any, *, is_master: bool, task_id: int) -> str:
    return _artifacts._extract_status_from_doc(_M, doc, is_master=is_master, task_id=task_id)


def _check_all_triplet_mature_done(
    root_path: Path,
    *,
    task_id: int,
    target_path: Path,
    view: str,
    to_status: str,
) -> tuple[bool, str | None, str | None]:
    """Fail-closed check across all three triplet files plus target_path for mature done status."""
    return _artifacts._check_all_triplet_mature_done(
        _M, root_path, task_id=task_id, target_path=target_path, view=view, to_status=to_status,
    )


def _apply_operation(
    op: dict[str, Any],
    *,
    dry_run: bool,
    repo_root: Path | None = None,
) -> dict[str, Any]:
    path = Path(str(op.get('path') or ''))
    view = str(op.get('view') or '')
    to_status = str(op.get('to_status') or '')
    raw_tid_val = op.get('task_id')
    raw_tid = '' if raw_tid_val is None else str(raw_tid_val)
    if isinstance(raw_tid_val, bool) or _STRICT_TASK_ID_RE.fullmatch(raw_tid) is None:
        return {
            'path': str(path.resolve()).replace('\\', '/') if str(op.get('path') or '').strip() else '',
            'view': view,
            'task_id': raw_tid_val,
            'task_ref': op.get('task_ref', ''),
            'from_status': op.get('from_status', ''),
            'to_status': to_status,
            'applied': False,
            'dry_run': dry_run,
            'error': 'invalid_task_id',
            'runtime_verified': False,
            'default_b_enabled': False,
        }
    task_id = int(raw_tid)
    inferred_root = _infer_repo_root_for_task_file(path, explicit_repo_root=repo_root)
    if inferred_root is not None:
        import _b_route_chapter6_gate as ch6_gate
        import _b_route_codec as codec
        import _b_route_inventory as inventory
        import _b_route_operation_scope as op_scope
        import _b_route_protection as protection
        import _b_route_task_resolver as task_resolver

        presence = ch6_gate.detect_b_route_presence(inferred_root, task_id)
        if (
            presence.get('has_b_traces')
            or presence.get('capability_apply_pending')
            or presence.get('pending_journals')
            or presence.get('na_labels')
        ):

            modules = (ch6_gate, codec, inventory, op_scope, protection, task_resolver)
            return _governed.apply(_M, op, path, view, task_id, to_status, dry_run, inferred_root, modules)
    payload = _load_json(path)
    if view == 'tasks_json':
        updated = _apply_master_status(payload, task_id=task_id, to_status=to_status)
    else:
        updated = _apply_view_status(payload, task_id=task_id, to_status=to_status)
    if updated and not dry_run:
        _write_json(path, payload)
    return {
        'path': str(path.resolve()).replace('\\', '/'),
        'view': view,
        'task_id': task_id,
        'task_ref': op.get('task_ref', ''),
        'from_status': op.get('from_status', ''),
        'to_status': to_status,
        'applied': bool(updated),
        'dry_run': dry_run,
    }


def apply_patch_contract(
    *,
    patch_path: Path,
    dry_run: bool,
    repo_root: Path | None = None,
) -> tuple[int, dict[str, Any]]:
    contract = _load_json(patch_path)
    operations = list(contract.get('operations') or [])
    results = [_apply_operation(item, dry_run=dry_run, repo_root=repo_root) for item in operations]
    failed = [item for item in results if not item['applied']]
    return (
        0 if not failed else 1,
        {
            'ts': dt.datetime.now(dt.timezone.utc).isoformat(),
            'action': 'apply-chapter7-status-patch',
            'status': 'ok' if not failed else 'fail',
            'dry_run': dry_run,
            'patch_path': str(patch_path.resolve()).replace('\\', '/'),
            'operation_count': len(operations),
            'applied_count': sum(1 for item in results if item['applied']),
            'failed_count': len(failed),
            'results': results,
        },
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description='Apply or preview a Chapter 7 task status patch contract.')
    parser.add_argument('--patch', required=True)
    parser.add_argument('--repo-root', default='')
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--out-json', default='')
    parser.add_argument('--self-check', action='store_true')
    args = parser.parse_args(argv)

    patch_path = Path(args.patch).resolve()
    explicit_root = Path(args.repo_root).resolve() if str(args.repo_root or '').strip() else None
    if args.self_check:
        payload = {
            'ts': dt.datetime.now(dt.timezone.utc).isoformat(),
            'action': 'apply-chapter7-status-patch',
            'status': 'ok',
            'dry_run': bool(args.dry_run),
            'patch': str(patch_path).replace('\\', '/'),
            'repo_root': str(explicit_root).replace('\\', '/') if explicit_root else '',
            'planned_steps': ['load-patch', 'apply-operations', 'emit-summary'],
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    rc, payload = apply_patch_contract(patch_path=patch_path, dry_run=bool(args.dry_run), repo_root=explicit_root)
    out = Path(args.out_json) if args.out_json else (patch_path.parent / ('apply-dry-run-summary.json' if args.dry_run else 'apply-summary.json'))
    _write_json(out, payload)
    print(f"CHAPTER7_STATUS_PATCH status={payload['status']} dry_run={str(bool(args.dry_run)).lower()} out={str(out).replace('\\', '/')}")
    return rc


if __name__ == '__main__':
    raise SystemExit(main())
