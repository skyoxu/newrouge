"""Scope tracked files and git."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _read_tracked_files(_owner, root: Path, diagnostics: list[dict[str, Any]]) -> tuple[dict[str, dict[str, Any]], dict[str, bytes], dict[str, Any]]:
    file_digests: dict[str, dict[str, _owner.Any]] = {}
    raw_map: dict[str, bytes] = {}
    parsed_json: dict[str, _owner.Any] = {}
    for rel in _owner.TRACKED_INVENTORY_FILES:
        try:
            raw = _owner._safe_read_bytes(root, rel, allow_logs=False)
            raw_dg = _owner.codec.raw_digest(raw)
            norm_dg, parsed = _owner._normalized_digest(rel, raw)
            raw_map[rel] = raw
            if parsed is not None:
                parsed_json[rel] = parsed
            file_digests[rel] = {
                "path": rel,
                "size_bytes": len(raw),
                "raw_digest": raw_dg,
                "normalized_digest": norm_dg,
            }
        except _owner.codec.CodecError as exc:
            diagnostics.append(exc.diagnostic.to_dict())
        except UnicodeDecodeError as exc:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.INVALID_UTF8,
                _owner.codec.Stage.CONTENT,
                rel,
                "valid UTF-8 encoded repository file",
                str(exc)[:200],
                rel,
            ))
        except (OSError, ValueError) as exc:
            diagnostics.append(_owner._diag(
                _owner._classify_read_exc(exc),
                _owner.codec.Stage.PATH,
                rel,
                "readable canonical repository file without reparse",
                str(exc)[:200],
                rel,
            ))
    return file_digests, raw_map, parsed_json


def _capture_live_git_identity(_owner, root: Path) -> dict[str, Any]:
    git_dir = root / ".git"
    if not _owner.os.path.lexists(git_dir):
        return {
            "git_available": False,
            "branch": None,
            "head": None,
            "detached": True,
            "dirty": False,
            "dirty_count": 0,
            "dirty_paths": [],
        }
    try:
        info = _owner.inventory.git_identity(root)
        changes = info.get("changes", [])
        return {
            "git_available": True,
            "branch": info.get("branch"),
            "head": info.get("head"),
            "detached": bool(info.get("detached")),
            "dirty": len(changes) > 0,
            "dirty_count": len(changes),
            "dirty_paths": sorted(
                str(item.get("path", "")) for item in changes if isinstance(item, dict)
            ),
            "status_porcelain_z_sha256": info.get("status_porcelain_z_sha256"),
        }
    except ValueError as exc:
        return {
            "git_available": False,
            "branch": None,
            "head": None,
            "detached": True,
            "dirty": False,
            "dirty_count": 0,
            "dirty_paths": [],
            "error": str(exc)[:200],
        }
