"""Resolve the configured dotnet solution and test paths."""


def _script_repo_root(m) -> str:
    return m.os.path.abspath(m.os.path.join(m.os.path.dirname(m.__file__), "..", ".."))


def _resolve_default_solution(m, root: str | None) -> str:
    """Resolve default solution path with stable priority."""
    resolved_root = root or m._script_repo_root()
    repo_name = m.os.path.basename(resolved_root.rstrip("\\/"))
    try:
        candidates = sorted(
            entry
            for entry in m.os.listdir(resolved_root)
            if entry.lower().endswith(".sln")
        )
    except OSError:
        return "Game.sln"
    if not candidates:
        return "Game.sln"
    by_name = {item.lower(): item for item in candidates}
    preferred_names = (
        f"{repo_name}.sln",
        "NewRouge.sln",
        "GodotGame.sln",
        "Game.sln",
    )
    for preferred in preferred_names:
        matched = by_name.get(preferred.lower())
        if matched is not None:
            return matched
    return candidates[0]


def _normalize_solution_arg(m, raw: str | None) -> str:
    value = str(raw or "").strip()
    if value.lower() == "auto":
        return ""
    return value


def _solution_contains_tests(m, root: str, solution: str) -> bool:
    if not str(solution).lower().endswith(".sln"):
        return True
    path = m.os.path.join(root, solution)
    if not m.os.path.isfile(path):
        return False
    try:
        with m.io.open(path, "r", encoding="utf-8", errors="ignore") as fh:
            text = fh.read()
    except OSError:
        return False
    lowered = text.lower()
    return ".tests\\" in lowered or ".tests/" in lowered or "game.core.tests" in lowered


def _resolve_test_target_for_auto(m, root: str, resolved_solution: str) -> str:
    if m._solution_contains_tests(root, resolved_solution):
        return resolved_solution
    preferred = [
        m.os.path.join("Game.Core.Tests", "Game.Core.Tests.csproj"),
    ]
    for candidate in preferred:
        candidate_path = m.os.path.join(root, candidate)
        if not m.os.path.isfile(candidate_path):
            continue
        if candidate.lower().endswith(".sln") and not m._solution_contains_tests(root, candidate):
            continue
        return candidate.replace("\\", "/")
    return resolved_solution


def ensure_dir(m, path):
    m.os.makedirs(path, exist_ok=True)
