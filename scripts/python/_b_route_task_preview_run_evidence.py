"""Task preview run evidence."""

from __future__ import annotations

from pathlib import Path


def create_run_directory(_owner, root: Path | str, run_id: str) -> Path:
    """Exclusively create logs/ci/<YYYY-MM-DD>/b-route-task-preview/<run-id>."""
    if (
        type(run_id) is not str
        or _owner.re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,95}", run_id) is None
        or run_id.upper() in _owner._WINDOWS_RESERVED_RUN_IDS
    ):
        _owner._fail(
            _owner.codec.ReasonCode.INVALID_ARGUMENT,
            owning_stage="3C",
            stage=_owner.codec.Stage.PATH,
            entity_id=str(run_id),
            expected="1-96 ASCII non-reserved run-id characters [A-Za-z0-9][A-Za-z0-9_-]{0,95}",
            actual=run_id,
        )
    try:
        root_path = Path(root).resolve(strict=True)
    except (OSError, ValueError) as error:
        _owner._fail(
            _owner.codec.ReasonCode.INVALID_ARGUMENT,
            owning_stage="3C",
            stage=_owner.codec.Stage.PATH,
            entity_id=str(root),
            expected="existing explicit root directory",
            actual=f"{type(error).__name__}: {error}",
            path=str(root),
        )
    relative = (
        "logs/ci/"
        + _owner.dt.datetime.now(_owner.dt.timezone.utc).date().isoformat()
        + "/b-route-task-preview/"
        + run_id
    )
    try:
        if not root_path.is_dir():
            _owner._fail(
                _owner.codec.ReasonCode.INVALID_ARGUMENT,
                owning_stage="3C",
                stage=_owner.codec.Stage.PATH,
                entity_id=str(root_path),
                expected="existing explicit root directory",
                actual="missing root",
                path=str(root_path),
            )
        _owner.inventory.no_reparse(root_path)
        target = _owner.inventory.safe_input(root_path, relative, allow_logs=True)
        current = root_path
        for component in relative.split("/")[:-1]:
            current /= component
            current.mkdir(exist_ok=True)
            _owner.inventory.no_reparse(current)
        target.mkdir(exist_ok=False)
        _owner.inventory.no_reparse(target)
        return target
    except _owner.codec.CodecError:
        raise
    except (OSError, ValueError) as error:
        _owner._fail(
            _owner.codec.ReasonCode.CONFLICT if isinstance(error, FileExistsError) else _owner.codec.ReasonCode.UNSAFE_PATH,
            owning_stage="3C",
            stage=_owner.codec.Stage.PATH,
            entity_id=run_id,
            expected="new contained logs run directory (existing run is never overwritten)",
            actual=type(error).__name__,
            resume_ref=relative,
            path=relative,
        )
