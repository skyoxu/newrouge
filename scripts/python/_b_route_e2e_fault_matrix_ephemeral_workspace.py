"""Ephemeral workspace."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _git(_owner, root: Path, *args: str) -> str:
    env = dict(_owner.os.environ)
    env["GIT_CONFIG_NOSYSTEM"] = "1"
    env["GIT_CONFIG_GLOBAL"] = "NUL" if _owner.os.name == "nt" else "/dev/null"
    env["GIT_TERMINAL_PROMPT"] = "0"
    try:
        proc = _owner.subprocess.run(
            ["git", "-C", str(root), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
            timeout=30,
            env=env,
        )
    except (_owner.subprocess.SubprocessError, OSError) as exc:
        raise _owner.codec.CodecError(_owner.codec.Diagnostic(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.BUNDLE,
            "git",
            f"git {' '.join(args)} exit 0",
            str(exc)[:200],
            None,
        )) from exc
    return proc.stdout.strip()


def _ephemeral_temp_base(_owner) -> str:
    """Choose a short plain non-reparse temp directory on Windows; fail closed if none is safe."""
    for candidate in (
        _owner.os.environ.get("SC_KNOWLEDGE_PLANNING_CHECKOUT_ROOT"),
        _owner.os.environ.get("ADOPTION_TEST_TEMP"),
        _owner.os.environ.get("BR_TEST_TEMP"),
        _owner.tempfile.gettempdir(),
    ):
        if not candidate:
            continue
        p = _owner.Path(candidate)
        if p.is_dir():
            try:
                for anc in reversed((p.absolute(), *p.absolute().parents)):
                    _owner.inventory.no_reparse(anc)
                return str(p.resolve())
            except (OSError, ValueError):
                continue
    raise _owner.codec.CodecError(_owner.codec.Diagnostic(
        _owner.codec.ReasonCode.UNSAFE_PATH,
        _owner.codec.Stage.PATH,
        "temp_base",
        "safe non-reparse temporary directory",
        None,
        None,
    ))


def _rmtree_readonly_safe(_owner, path: Path) -> None:
    """Remove an ephemeral workspace with read-only S_IWRITE reset and bounded Windows retry."""
    def _on_exc(func: Any, p: str, _exc: Any) -> None:
        try:
            _owner.os.chmod(p, _owner.stat.S_IWRITE)
        except OSError:
            pass
        try:
            func(p)
        except OSError:
            pass

    for attempt in range(6):
        if not _owner.os.path.lexists(path):
            return
        try:
            _owner.shutil.rmtree(path, onexc=_on_exc)
            return
        except OSError:
            if attempt == 5:
                _owner.shutil.rmtree(path, ignore_errors=True)
                return
            _owner.time.sleep(0.05 * (attempt + 1))


def _temp_workspace(_owner, prefix: str):
    base = _owner._ephemeral_temp_base()
    tmp_dir = _owner.Path(_owner.tempfile.mkdtemp(prefix=prefix, dir=base)).resolve()
    try:
        yield tmp_dir
    finally:
        _owner._rmtree_readonly_safe(tmp_dir)


def _copy_repo_schemas_and_adr(_owner, source_root: Path, dest_root: Path) -> None:
    adr_rel = _owner.task_resolver.ADR_0040
    _owner._put_bytes(dest_root, adr_rel, (source_root / adr_rel).read_bytes())
    schemas_dir = source_root / "docs/planning/b-route/schemas"
    for schema_file in sorted(schemas_dir.glob("*.schema.json")):
        _owner._put_bytes(dest_root, f"docs/planning/b-route/schemas/{schema_file.name}", schema_file.read_bytes())
    excl_rel = "knowledge/policies/source-exclusions.v1.json"
    if (source_root / excl_rel).is_file():
        _owner._put_bytes(dest_root, excl_rel, (source_root / excl_rel).read_bytes())


def _kill_child_process_tree(_owner, proc: subprocess.Popen[Any]) -> bool:
    """Forcibly terminate a Windows child process tree via taskkill /F /T (or kill on non-Windows)."""
    if proc.poll() is not None:
        return True
    if _owner.os.name == "nt":
        _owner.subprocess.run(
            ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
            capture_output=True,
            timeout=15,
            creationflags=_owner.subprocess.CREATE_NO_WINDOW,
        )
    else:
        proc.kill()
    try:
        proc.wait(timeout=10)
    except _owner.subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=5)
    return proc.returncode is not None
