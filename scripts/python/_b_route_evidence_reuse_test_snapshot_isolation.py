"""Evidence reuse test snapshot isolation."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def prepare_isolated_test_env(_owner, base_env: dict[str, str] | None, step_out_dir: Path) -> dict[str, str]:
    """Create fresh per-test isolated user-data and temp directories and return isolated env."""
    step_dir = Path(step_out_dir)
    user_data_dir = step_dir / "isolated-user-data"
    temp_dir = step_dir / "isolated-temp"

    for d in (user_data_dir, temp_dir):
        if d.exists():
            _owner.shutil.rmtree(d)
        d.mkdir(parents=True, exist_ok=True)
    local_dir = user_data_dir / "local"
    config_dir = user_data_dir / "config"
    local_dir.mkdir(parents=True, exist_ok=True)
    config_dir.mkdir(parents=True, exist_ok=True)

    env = dict(base_env if base_env is not None else _owner.os.environ)
    env["APPDATA"] = str(user_data_dir)
    env["LOCALAPPDATA"] = str(local_dir)
    env["XDG_DATA_HOME"] = str(user_data_dir)
    env["XDG_CONFIG_HOME"] = str(config_dir)
    env["TEMP"] = str(temp_dir)
    env["TMP"] = str(temp_dir)
    env["NEWROGUE_ISOLATED_USER_DATA"] = str(user_data_dir)
    env["NEWROGUE_ISOLATED_TEMP"] = str(temp_dir)
    env["GDUNIT_STRICT_EXIT_CODE"] = "1"
    return env


def capture_snapshot_file_hashes(_owner, execution_root: Path) -> dict[str, str]:
    """Capture sha256 hashes of all tracked/non-regenerable files inside execution_root."""
    hashes: dict[str, str] = {}
    for rel, fp in _owner._walk_safe_files(execution_root, ignore_workspace_dirs=True):
        hashes[rel] = _owner._sha256_file(fp)
    return hashes


def _safe_clean_ephemeral_dir(_owner, exec_root: Path, rel_dir: str) -> bool:
    """Safely remove an ephemeral test output dir inside execution_root after verifying zero reparse points."""
    target = _owner.safe_path(exec_root, rel_dir)
    if not _owner.os.path.lexists(target):
        return False
    _owner._check_ancestors_no_reparse(target, stop_at=exec_root)
    _owner.inventory.no_reparse(target)
    if not target.is_dir():
        raise ValueError(f"Unexpected non-directory at ephemeral path in snapshot: {rel_dir}")
    for dirpath, dirnames, filenames in _owner.os.walk(target, followlinks=False):
        cur = Path(dirpath)
        _owner.inventory.no_reparse(cur)
        for dname in dirnames:
            _owner.inventory.no_reparse(cur / dname)
        for fname in filenames:
            _owner.inventory.no_reparse(cur / fname)
    _owner.shutil.rmtree(target)
    return True


def verify_post_test_isolation(
    _owner, execution_root: Path, pre_snapshot_hashes: dict[str, str], step_out_dir: Path,
) -> dict[str, Any]:
    """Verify a test step did not mutate tracked files or create foreign reparse points inside execution_root."""
    step_dir = Path(step_out_dir)
    exec_root = Path(execution_root).resolve()
    cleaned_ephemeral_dirs: list[str] = []
    try:
        for rel_dir in _owner._EPHEMERAL_TEST_DIRS:
            if _owner._safe_clean_ephemeral_dir(exec_root, rel_dir):
                cleaned_ephemeral_dirs.append(rel_dir)
        post_hashes = _owner.capture_snapshot_file_hashes(exec_root)
    except ValueError as exc:
        return {
            "isolated": False,
            "pollution_detected": True,
            "reason_code": "mutable_test_state_pollution_detected",
            "reason": f"Snapshot isolation check failed closed: {exc}",
            "modified_files": [],
            "added_files": [],
            "deleted_files": [],
            "cleaned_ephemeral_dirs": cleaned_ephemeral_dirs,
            "isolated_user_data_dir": str(step_dir / "isolated-user-data"),
            "isolated_temp_dir": str(step_dir / "isolated-temp"),
        }

    pre_keys = set(pre_snapshot_hashes.keys())
    post_keys = set(post_hashes.keys())

    modified = sorted(k for k in (pre_keys & post_keys) if pre_snapshot_hashes[k] != post_hashes[k])
    added = sorted(post_keys - pre_keys)
    deleted = sorted(pre_keys - post_keys)
    polluted = bool(modified or added or deleted)

    return {
        "isolated": not polluted,
        "pollution_detected": polluted,
        "reason_code": "mutable_test_state_pollution_detected" if polluted else "ok",
        "reason": (
            f"Test mutated tracked snapshot state: modified={modified}, added={added}, deleted={deleted}"
            if polluted
            else "snapshot_immutable_and_per_test_dirs_isolated"
        ),
        "modified_files": modified,
        "added_files": added,
        "deleted_files": deleted,
        "cleaned_ephemeral_dirs": cleaned_ephemeral_dirs,
        "isolated_user_data_dir": str(step_dir / "isolated-user-data"),
        "isolated_temp_dir": str(step_dir / "isolated-temp"),
    }
