#!/usr/bin/env python3
"""Loopback-only project-health host with fixed, bounded CLI endpoints."""
from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import subprocess
import sys
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from project_health_knowledge import CONFIG, safe_file, write_json, validate_config, load_config, read_json, base_dir
from _semantic_topology import load_workspace_topology
from _project_health_mvg_versions import with_runtime_evidence
from _project_health_planning import (generated_view, planning_source, public_job, read_job,
                                      recover_stale_jobs, selected_result, mvg_progress)
from _project_health_planning_http import start_planning, cancel_planning, clear_mvg

import _b_route_codec as _codec
import _project_health_http_get as _get
import _project_health_http_b_route_read as _b_route_read
import _project_health_http_post as _post
import _project_health_http_mutate as _mutate
from _plan_mvg_runtime import _LiveModuleProxy

_M = _LiveModuleProxy()
_M.bind(globals())


def image_bytes(root, path, revision):
    safe_file(root, path)
    types = {'.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.webp': 'image/webp', '.svg': 'image/svg+xml', '.gif': 'image/gif'}
    mime = types.get(Path(path).suffix.lower())
    state = read_json(base_dir(root) / 'latest.json')
    if not mime or path not in state.get('file_manifest', []):
        raise ValueError('Image is not in the scanned manifest')
    if revision != state.get('revision') or not re.fullmatch(r'[0-9a-f]{40,64}', revision):
        raise ValueError('Image snapshot changed or is unavailable; scan local main again')
    object_name = revision + ':' + path
    size = subprocess.run(['git', '-C', str(root), 'cat-file', '-s', object_name], capture_output=True, timeout=10, check=True)
    if int(size.stdout) > 16 * 1024 * 1024:
        raise ValueError('Image exceeds the 16 MiB preview limit')
    data = subprocess.run(['git', '-C', str(root), 'cat-file', 'blob', object_name], capture_output=True, timeout=15, check=True).stdout
    return data, mime

RUNTIME_HOST_TIMEOUT_SECONDS = 3690


def run_mvg_manifest(root: Path, expected_revision: str, godot_bin: str,
                     manifest_path: str) -> tuple[int, dict]:
    from _b_route_entrypoint_parity import acquire_runtime_scope_leases, enforce_mvg_manifest_gate
    import _b_route_chapter6_gate as ch6_gate
    import _b_route_codec as codec

    try:
        gate_res = enforce_mvg_manifest_gate(root, manifest_path, consumer='project_health_http_mvg')
    except codec.CodecError as err:
        d = err.diagnostic.to_dict()
        return 422, {
            'status': 'failed',
            'ok': False,
            'admitted': False,
            'route': 'blocked',
            'reason_code': d['reason_code'],
            'public_reason_code': d['reason_code'],
            'reason': f"invalid_manifest_gate:{d['reason_code']}",
            'blocked_by': 'b_route_chapter6_gate',
            'return_stage': '5',
            'diagnostics': [d],
            'runtime_verified': False,
            'default_b_enabled': False,
        }
    if not gate_res.get('ok'):
        return 422, {'status': 'failed', **gate_res}
    command = _manifest_command(root, expected_revision, godot_bin, manifest_path)
    try:
        with acquire_runtime_scope_leases(root, gate_res, consumer='project_health_http_mvg'):
            result = subprocess.run(command, cwd=root, capture_output=True, text=True,
                                    encoding='utf-8', timeout=RUNTIME_HOST_TIMEOUT_SECONDS)
    except ch6_gate.Chapter6GateBlockedError as err:
        return 422, {'status': 'failed', **err.gate_result}
    except codec.CodecError as err:
        d = err.diagnostic.to_dict()
        return 422, {
            'status': 'failed',
            'ok': False,
            'admitted': False,
            'route': 'blocked',
            'reason_code': d['reason_code'],
            'public_reason_code': d['reason_code'],
            'reason': f"mvg_lease_blocked:{d['reason_code']}",
            'blocked_by': 'b_route_chapter6_gate',
            'return_stage': '5',
            'diagnostics': [d],
            'runtime_verified': False,
            'default_b_enabled': False,
        }
    try:
        payload = codec.strict_json_loads(result.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        payload = {'status': 'failed', 'reason': result.stderr[-2000:] or 'Invalid MVG runner response'}
    return (200 if result.returncode == 0 else 422), payload


def _manifest_command(root, expected_revision, godot_bin, manifest_path):
    if not re.fullmatch(r'[0-9a-f]{40}', expected_revision):
        raise ValueError('Current main revision is unavailable; scan local main again')
    def git(*args: str) -> str:
        result = subprocess.run(['git', '-C', str(root), *args], capture_output=True,
                                text=True, encoding='utf-8', timeout=30, check=True)
        return result.stdout.strip()
    main_revision = git('rev-parse', 'refs/heads/main')
    if main_revision != expected_revision or git('rev-parse', 'HEAD') != main_revision:
        raise ValueError('Main revision changed; scan local main again before running MVG')
    generated = selected_result(root, 'mvg')
    if generated and generated.get('manifest') == manifest_path:
        raise ValueError('Commit the generated MVG scope before main runtime verification')
    snapshot = base_dir(root) / 'latest.json'
    state = read_json(snapshot) if snapshot.exists() else {}
    overview = state.get('mvg_overview') or {}
    if state.get('revision') != main_revision or overview.get('revision') != main_revision:
        raise ValueError('MVG overview revision changed; scan local main again')
    manifest = next((row for row in overview.get('manifests', [])
                     if row.get('path') == manifest_path), None)
    if manifest is None:
        raise ValueError('Selected MVG manifest is not in the scanned main scope')
    command = [sys.executable, str(Path(__file__).with_name('dev_cli.py')),
               'run-mvg-acceptance', '--manifest', manifest_path,
               '--mode', 'run', '--snapshot', 'commit', '--revision', 'HEAD',
               '--godot-bin', godot_bin]
    if any(test.get('challenge') == 'disconnect-reward-input'
           for test in manifest.get('tests', [])):
        command.append('--challenge-input')
    return command



def _projection_contract():
    from _b_route_knowledge_projection import VALID_MODES, build_b_route_knowledge_projection

    return VALID_MODES, build_b_route_knowledge_projection


def _read_observability(root, **filters):
    from _b_route_observability import build_b_route_observability_report

    return build_b_route_observability_report(root, **filters)


def _trigger_b_route(root, request):
    from _b_route_entrypoint_parity import handle_page_b_route_trigger

    return handle_page_b_route_trigger(root, request)


def _planning_contract():
    from _b_route_planning_page import INVARIANTS, SCHEMA_VERSION, VALID_MODES, inspect_planning_page_state

    return INVARIANTS, SCHEMA_VERSION, VALID_MODES, inspect_planning_page_state


def handler_factory(root: Path):
    token = secrets.token_urlsafe(32)
    operation = threading.Lock()
    operation_guard = threading.Lock()
    operation_state = {'active': False, 'action': None, 'task_ids': [], 'started_at': None, 'verification_mode': None}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            pass

        def send(self, data, code=200, content_type='application/json; charset=utf-8'):
            body = data if isinstance(data, bytes) else data.encode('utf-8') if isinstance(data, str) else json.dumps(data, ensure_ascii=False, allow_nan=False).encode('utf-8')
            self.send_response(code)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('X-Frame-Options', 'DENY')
            inline = " 'unsafe-inline'" if urlsplit(self.path).path in ('/', '/latest.html') else ''
            self.send_header('Content-Security-Policy', f"default-src 'self'; script-src 'self'{inline}; style-src 'self'{inline}; object-src 'none'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(body)

        def allowed_host(self):
            return self.headers.get('Host') == f'127.0.0.1:{self.server.server_port}'

        def cli(self, action, args=(), request=None):
            if not operation.acquire(blocking=False):
                self.send({'reason': 'Another operation is running'}, 409)
                return
            try:
                task_ids = []
                if action == 'runtime':
                    for index, value in enumerate(args):
                        if value == '--task-id' and index + 1 < len(args):
                            task_ids = [str(args[index + 1])]
                        elif value == '--task-ids' and index + 1 < len(args):
                            task_ids = [item for item in str(args[index + 1]).split(',') if item]
                with operation_guard:
                    operation_state.update(active=True, action=action, task_ids=task_ids,
                                           verification_mode=args[args.index('--mode') + 1] if '--mode' in args else None,
                                           started_at=datetime.now(timezone.utc).isoformat())
                script = 'project_health_runtime.py' if action == 'runtime' else 'project_health_knowledge.py'
                cmd = [sys.executable, str(Path(__file__).with_name(script)), '--repo-root', str(root), *args]
                if action != 'runtime':
                    cmd.insert(2, action)
                host_timeout = RUNTIME_HOST_TIMEOUT_SECONDS if action == 'runtime' else 240
                proc = subprocess.run(cmd, input=json.dumps(request) if request is not None else None,
                                      capture_output=True, text=True, encoding='utf-8', timeout=host_timeout)
                try:
                    payload = _codec.strict_json_loads(proc.stdout)
                except ValueError:
                    payload = {'status': 'failed', 'reason': proc.stderr[-2000:] or 'Invalid CLI response'}
                self.send(payload, 200 if proc.returncode == 0 else 422)
            finally:
                with operation_guard:
                    operation_state.update(active=False, action=None, task_ids=[], started_at=None, verification_mode=None)
                operation.release()

        def do_GET(self):

            return _get.handle(_M, self, root, token, operation_guard, operation_state)

        def do_POST(self):
            return _post.handle(_M, self, root, token, operation, operation_guard, operation_state)

    return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo-root', type=Path, required=True)
    parser.add_argument('--port', type=int, required=True)
    args = parser.parse_args()
    root = args.repo_root.resolve()
    recover_stale_jobs(root)
    server = ThreadingHTTPServer(('127.0.0.1', args.port), handler_factory(root))
    server.serve_forever()


if __name__ == '__main__':
    main()
