"""Adoption probes and receipts."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _run_adoption_cli(_owner, root: Path, argv: list[str]) -> tuple[int, dict[str, Any] | None, str]:
    buf = _owner.io.StringIO()
    with _owner.contextlib.redirect_stdout(buf):
        rc = _owner.adoption_cli.main(["--root", str(root), *argv])
    raw_out = buf.getvalue().strip()
    if not raw_out:
        return rc, None, ""
    try:
        parsed = _owner.codec.strict_json_loads(raw_out.encode("utf-8"))
        if type(parsed) is dict:
            return rc, parsed, raw_out
    except _owner.codec.CodecError:
        pass
    return rc, None, raw_out


def _formal_paths_for(_owner, plan_id: str, operation_id: str) -> tuple[str, ...]:
    return (
        _owner.CATALOG_PATH,
        _owner.POLICY_PATH,
        _owner.ORIGINS_PATH,
        f"docs/planning/b-route/plans/{plan_id}/1.json",
        f"docs/planning/b-route/commits/{operation_id}.json",
    )


def _snapshot_raw_digests(_owner, root: Path, rel_paths: tuple[str, ...]) -> dict[str, str | None]:
    out: dict[str, str | None] = {}
    for rel in rel_paths:
        try:
            raw = _owner._safe_read_bytes(root, rel, allow_logs=rel.startswith("logs/"))
            out[rel] = _owner.codec.raw_digest(raw)
        except (OSError, ValueError):
            out[rel] = None
    return out


def _encode_json_bytes(_owner, value: Any) -> bytes:
    return (_owner.json.dumps(value, ensure_ascii=True, allow_nan=False, indent=2) + "\n").encode("utf-8")


def _write_temp_file(_owner, base: Path, rel: str, data: bytes) -> Path:
    dest = base.joinpath(*rel.split("/"))
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    return dest


def _contains_key_recursive(_owner, obj: Any, target_key: str) -> bool:
    if isinstance(obj, dict):
        if target_key in obj:
            return True
        return any(_owner._contains_key_recursive(v, target_key) for v in obj.values())
    if isinstance(obj, list):
        return any(_owner._contains_key_recursive(item, target_key) for item in obj)
    return False


def _scan_bounded_json_paths(_owner, root: Path, base_rel: str, *, allow_logs: bool) -> list[str]:
    try:
        base = _owner._safe_path(root, base_rel, allow_logs=allow_logs)
    except (OSError, ValueError):
        return []
    if not base.is_dir():
        return []
    found: list[str] = []
    try:
        entries = sorted(base.iterdir(), key=lambda p: p.name)[:200]
    except OSError:
        return []
    for entry in entries:
        try:
            _owner.inventory.no_reparse(entry)
        except ValueError:
            continue
        rel_e = f"{base_rel}/{entry.name}"
        if entry.is_file() and entry.suffix == ".json":
            found.append(rel_e)
        elif entry.is_dir():
            try:
                sub_entries = sorted(entry.iterdir(), key=lambda p: p.name)[:200]
            except OSError:
                continue
            for sub in sub_entries:
                try:
                    _owner.inventory.no_reparse(sub)
                except ValueError:
                    continue
                if sub.is_file() and sub.suffix == ".json":
                    found.append(f"{rel_e}/{sub.name}")
    return found
