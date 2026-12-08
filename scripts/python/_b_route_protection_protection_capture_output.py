"""Protection capture output."""

from __future__ import annotations

from pathlib import Path


def create_run_directory(_owner, root: Path, run_id: str) -> Path:
    _owner.inventory.require_runtime()
    if type(run_id) is not str or _owner.re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,95}", run_id) is None:
        _owner._fail(_owner.codec.ReasonCode.INVALID_ARGUMENT, None, "1-96 ASCII run-id characters", run_id)
    _owner.inventory.canonical_path(run_id)
    root = _owner.Path(root).absolute()
    relative = "logs/ci/" + _owner.dt.datetime.now(_owner.dt.timezone.utc).date().isoformat() + "/b-route-protection/" + run_id
    try:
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
        _owner._fail(_owner.codec.ReasonCode.CONFLICT if isinstance(error, FileExistsError) else _owner.codec.ReasonCode.UNSAFE_PATH,
              relative, "new contained logs directory without links or aliases", type(error).__name__)


def _output_relative_path(_owner, root: Path, output: Path) -> str:
    """Compare existing physical identities without discarding original links."""
    root, output = _owner.Path(root).absolute(), _owner.Path(output).absolute()
    try:
        for original in (root, output):
            for ancestor in reversed((original, *original.parents)):
                _owner.inventory.no_reparse(ancestor)
        for anchor in (output, *output.parents):
            if anchor.samefile(root):
                relative = output.relative_to(anchor).as_posix()
                break
        else:
            raise ValueError("Output has no physical repository root ancestor")
        if not relative.startswith("logs/ci/"):
            _owner._fail(_owner.codec.ReasonCode.UNSAFE_PATH, relative, "new logs/ci run directory", relative)
        target = _owner.inventory.safe_input(root, relative, allow_logs=True)
        physical_relative = target.resolve(strict=True).relative_to(root.resolve(strict=True)).as_posix()
        if physical_relative != relative or not target.samefile(output):
            raise ValueError("Output physical identity or descendant spelling differs")
        return relative
    except _owner.codec.CodecError:
        raise
    except (OSError, ValueError) as error:
        _owner._fail(_owner.codec.ReasonCode.UNSAFE_PATH, str(output), "contained logs output without link ancestors", type(error).__name__)


def write_capture(_owner, output: Path, capture: ProtectionCapture) -> None:
    """Write only an already-created empty run; never overwrite any evidence."""
    output = _owner.Path(output).absolute()
    _owner._output_relative_path(capture.root, output)
    if not output.is_dir() or any(output.iterdir()):
        _owner._fail(_owner.codec.ReasonCode.CONFLICT, str(output), "empty new run directory", "missing or nonempty directory")
    (output / "raw").mkdir(exist_ok=False)
    seen = set()
    for data in capture.raw_files.values():
        digest = _owner.codec.raw_digest(data)[7:]
        if digest not in seen:
            with (output / "raw" / (digest + ".bin")).open("xb") as stream:
                stream.write(data)
            seen.add(digest)
    for name, payload in (("inventory.json", capture.inventory), ("snapshot.json", capture.snapshot)):
        with (output / name).open("xb") as stream:
            stream.write(_owner._json_bytes(payload))
