"""Evidence reuse build artifact sources."""

from __future__ import annotations


def _collect_dotnet_build_identity(_owner, exec_root, env, configuration, source_files):
    for rel, fp in _owner._walk_safe_files(exec_root, ignore_workspace_dirs=True):
        name_low = fp.name.lower()
        suffix_low = fp.suffix.lower()
        if (
            suffix_low in _owner._DOTNET_SOURCE_EXTS
            or name_low in _owner._DOTNET_CONFIG_NAMES
            or name_low.startswith("directory.build.")
        ):
            source_files[rel] = _owner._sha256_file(fp)
    source_digest = _owner.codec.canonical_digest(source_files)
    toolchain = {
        "os_platform": str(env.get("os_platform") or ""),
        "dotnet_version": str(env.get("dotnet_version") or "unavailable"),
        "dotnet_genuine": bool(env.get("dotnet_genuine", False)),
        "evidence_authenticity": str(env.get("evidence_authenticity") or "protocol_fixture"),
        "protocol_fixture_only": bool(env.get("protocol_fixture_only", True)),
    }
    artifact_files: dict[str, str] = {}
    for art_dir in (
        exec_root / "Game.Core" / "bin" / configuration,
        exec_root / "Game.Core" / "obj",
        exec_root / "Game.Core.Tests" / "bin" / configuration,
        exec_root / "Game.Core.Tests" / "obj",
    ):
        for rel, sha in _owner._collect_artifact_files(art_dir, exec_root).items():
            if not _owner._is_volatile_nuget_metadata(rel):
                artifact_files[rel] = sha
    artifact_files = dict(sorted(artifact_files.items()))
    has_compiled_output = any(
        (rel.startswith(f"Game.Core.Tests/bin/{configuration}/") or rel.startswith(f"Game.Core/bin/{configuration}/"))
        and (
            rel.lower().endswith(".dll")
            or _owner.PurePosixPath(rel).name.lower() in {".build-ready.json", "build-marker.json"}
        )
        for rel in artifact_files
    )
    return source_digest, toolchain, artifact_files, has_compiled_output


def _collect_godot_build_identity(_owner, exec_root, env, source_files):
    for rel, fp in _owner._walk_safe_files(exec_root, ignore_workspace_dirs=True):
        suffix_low = fp.suffix.lower()
        if (
            suffix_low in _owner._GODOT_SOURCE_EXTS
            or rel in _owner._GODOT_PROJECT_FILES
            or (rel.startswith("Tests.Godot/addons/gdUnit4/") and not _owner._is_benign_engine_metadata(rel))
        ):
            source_files[rel] = _owner._sha256_file(fp)
    source_digest = _owner.codec.canonical_digest(source_files)
    toolchain = {
        "os_platform": str(env.get("os_platform") or ""),
        "godot_version": str(env.get("godot_version") or "unavailable"),
        "godot_genuine": bool(env.get("godot_genuine", False)),
        "godot_bin_kind": str(env.get("godot_bin_kind") or "unavailable"),
        "evidence_authenticity": str(env.get("evidence_authenticity") or "protocol_fixture"),
        "protocol_fixture_only": bool(env.get("protocol_fixture_only", True)),
    }
    artifact_files = _owner._collect_artifact_files(exec_root / "Tests.Godot" / ".godot", exec_root)
    if not artifact_files:
        artifact_files = _owner._collect_artifact_files(exec_root / ".godot", exec_root)
    has_compiled_output = bool(artifact_files)
    return source_digest, toolchain, artifact_files, has_compiled_output
