"""Task preview preview admission."""

from __future__ import annotations

from pathlib import Path


def _resolve_existing_preview_root(_owner, root):
    try:
        root_path = Path(root).resolve(strict=True)
    except (OSError, ValueError) as error:
        _owner._fail(
            _owner.codec.ReasonCode.INVALID_ARGUMENT,
            owning_stage="3C",
            stage=_owner.codec.Stage.PATH,
            entity_id=str(root),
            expected="existing resolvable repository root directory",
            actual=f"{type(error).__name__}: {error}",
            path=str(root),
        )
    return root_path


def _observe_preview_root(_owner, root_path):
    if not root_path.is_dir():
        _owner._fail(
            _owner.codec.ReasonCode.INVALID_ARGUMENT,
            owning_stage="3C",
            stage=_owner.codec.Stage.PATH,
            entity_id=str(root_path),
            expected="existing repository root directory",
            actual="not a directory",
            path=str(root_path),
        )
    obs = _owner.preflight.Observations(root_path)
    return obs
