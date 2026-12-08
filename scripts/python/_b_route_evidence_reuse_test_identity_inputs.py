"""Evidence reuse test identity inputs."""

from __future__ import annotations


def _read_relevant_test_file_hashes(_owner, exec_root, test_spec, test_path, kind):
    relevant_paths: set[str] = set()
    if test_path:
        relevant_paths.add(test_path)
    for extra in test_spec.get("relevant_paths") or []:
        if isinstance(extra, str) and extra.strip():
            clean = extra.strip().replace("\\", "/")
            while clean.startswith("./"):
                clean = clean.removeprefix("./")
            relevant_paths.add(clean)

    # Always bind test-relevant source/contract/rule/scene inputs (never logs/** or tasks.json status!).
    if kind == "dotnet":
        for rel, fp in _owner._walk_safe_files(exec_root, ignore_workspace_dirs=True):
            low_name = fp.name.lower()
            low_ext = fp.suffix.lower()
            if (
                rel.startswith("Game.Core/")
                or rel.startswith("Game.Core.Tests/")
                or (rel.startswith("Tests/CI/") and low_ext == ".cs")
                or low_ext in {".csproj", ".sln"}
                or low_name in _owner._DOTNET_CONFIG_NAMES
                or low_name.startswith("directory.build.")
            ):
                if low_ext in _owner._DOTNET_SOURCE_EXTS or low_name in _owner._DOTNET_CONFIG_NAMES or low_name.startswith("directory.build."):
                    relevant_paths.add(rel)
    elif kind == "gdunit":
        if test_path:
            relevant_paths.update(_owner._collect_gd_transitive_files(exec_root, test_path))
        for rel, fp in _owner._walk_safe_files(exec_root, ignore_workspace_dirs=True):
            low_ext = fp.suffix.lower()
            if (
                rel in _owner._GODOT_PROJECT_FILES
                or (rel.startswith("Game.Core/") and low_ext in _owner._DOTNET_SOURCE_EXTS)
                or (rel.startswith("Game.Godot/") and low_ext in _owner._GODOT_SOURCE_EXTS)
                or (rel.startswith("Tests.Godot/") and low_ext in {".cs", ".csproj"})
                or (rel.startswith("Tests.Godot/addons/gdUnit4/") and not _owner._is_benign_engine_metadata(rel))
            ):
                relevant_paths.add(rel)

    file_hashes: dict[str, str] = {}
    for rel in sorted(relevant_paths):
        try:
            fp = _owner.safe_path(exec_root, rel)
        except ValueError:
            continue
        if fp.is_file() and not fp.is_symlink():
            _owner.inventory.no_reparse(fp)
            file_hashes[rel] = _owner._sha256_file(fp)
        else:
            file_hashes[rel] = "missing"
    return file_hashes
