"""Preflight run directory."""

from __future__ import annotations

def create_run_directory(_owner, root, run_id):
    if type(run_id) is not str or _owner.re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,95}", run_id) is None:
        _owner.fail(_owner.codec.ReasonCode.INVALID_ARGUMENT, None, "1-96 ASCII run-id characters", run_id)
    root = _owner.Path(root).absolute()
    relative = "logs/ci/" + _owner.dt.datetime.now(_owner.dt.timezone.utc).date().isoformat() + "/b-route-preflight/" + run_id
    try:
        if not root.is_dir():
            _owner.fail(_owner.codec.ReasonCode.INVALID_ARGUMENT, str(root), "existing explicit root directory", "missing root")
        _owner.inventory.no_reparse(root)
        target = _owner.inventory.safe_input(root, relative, allow_logs=True)
        current = root
        for component in relative.split("/")[:-1]:
            current /= component
            current.mkdir(exist_ok=True)
            _owner.inventory.no_reparse(current)
        target.mkdir(exist_ok=False)
        _owner.inventory.no_reparse(target)
        return target
    except (OSError, ValueError) as error:
        _owner.fail(_owner.codec.ReasonCode.CONFLICT if isinstance(error, FileExistsError) else _owner.codec.ReasonCode.UNSAFE_PATH,
             relative, "new contained logs directory", type(error).__name__)
