"""Evidence reuse build output verification."""

from __future__ import annotations


def _read_verified_build_outputs(_owner, prior_run_dir, prior_art, kind, _reject_build):
    prior_snap = prior_run_dir / "snapshot"
    if not prior_snap.is_dir():
        return _reject_build("build_artifact_missing", "Prior run snapshot directory is not available for build reuse")
    _owner.inventory.no_reparse(prior_snap)
    prior_files = prior_art.get("artifact_files") or {}
    if not isinstance(prior_files, dict) or not prior_files:
        return _reject_build("build_artifact_missing", f"Prior {kind} artifact_files list is empty")

    allowed_prefixes = _owner._ALLOWED_DOTNET_ARTIFACT_PREFIXES if kind == "dotnet_build" else _owner._ALLOWED_GODOT_ARTIFACT_PREFIXES

    # Verify every prior artifact file prefix & digest before hydrating read-only build outputs into execution_root.
    verified_copies: list[tuple[str, bytes]] = []
    for rel_posix, expected_sha in sorted(prior_files.items()):
        if not isinstance(rel_posix, str) or not isinstance(expected_sha, str):
            return _reject_build("corrupt_prior_build_artifact", "Invalid artifact_files entry in prior receipt")
        if not rel_posix.startswith(allowed_prefixes):
            return _reject_build("unsafe_path", f"Prior {kind} artifact path escapes build output directories: {rel_posix}")
        try:
            src = _owner.safe_path(prior_snap, rel_posix)
            _owner._check_ancestors_no_reparse(src, stop_at=prior_snap)
        except ValueError as exc:
            return _reject_build("unsafe_path", str(exc))
        if not src.is_file() or src.is_symlink():
            return _reject_build("build_artifact_missing", f"Missing prior build artifact file: {rel_posix}")
        _owner.inventory.no_reparse(src)
        raw = src.read_bytes()
        if _owner.hashlib.sha256(raw).hexdigest() != expected_sha:
            return _reject_build("build_artifact_digest_mismatch", f"Prior build artifact corrupted: {rel_posix}")
        verified_copies.append((rel_posix, raw))
    return verified_copies
