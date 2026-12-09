"""Scope runner environment probe."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def normalize_evidence_tier(_owner, kind: str, manifest_evidence_level: str | None) -> str:
    """Map runner kind and manifest evidence_level onto the canonical six evidence tiers."""
    k = str(kind or "").strip().lower()
    lvl = str(manifest_evidence_level or "").strip().lower()
    if k == "static-wiring" or lvl == "static-wiring":
        return "static-wiring"
    if k == "manual" or lvl == "manual":
        return "manual"
    if k == "dotnet":
        return "domain-xunit"
    if k == "gdunit":
        if lvl == "engine-input":
            return "engine-input"
        if lvl == "scene-method":
            return "scene-method"
        return "godot-gdunit"
    if k == "other_verification":
        return "other-verification"
    return lvl or k or "godot-gdunit"


def _is_protocol_fixture_bin(_owner, bin_path: str) -> bool:
    if not bin_path:
        return False
    low = bin_path.strip().lower()
    if low.endswith(_owner._PROTOCOL_FIXTURE_EXTS):
        return True
    name = Path(bin_path).name.lower()
    return any(marker in name for marker in _owner._PROTOCOL_FIXTURE_MARKERS)


def _resolve_executable(_owner, bin_path: str) -> str | None:
    if not bin_path or not bin_path.strip():
        return None
    raw = bin_path.strip()
    cand = Path(raw)
    if cand.is_file():
        return str(cand.resolve())
    found = _owner.shutil.which(raw)
    return str(Path(found).resolve()) if found else None


def _is_temp_or_fixture_path(_owner, resolved_exe: str) -> bool:
    low = resolved_exe.lower()
    if low.endswith(_owner._PROTOCOL_FIXTURE_EXTS):
        return True
    p = Path(resolved_exe)
    name = p.name.lower()
    if any(marker in name for marker in _owner._PROTOCOL_FIXTURE_MARKERS):
        return True
    parts_low = {part.lower() for part in p.parts}
    if parts_low & {"fixture", "fixtures", "fake", "mock", "stub", "harness"}:
        return True
    temp_roots = {_owner.tempfile.gettempdir(), _owner.os.environ.get("TEMP", ""), _owner.os.environ.get("TMP", "")}
    for tr in temp_roots:
        if not tr:
            continue
        try:
            if p.resolve().is_relative_to(Path(tr).resolve()):
                return True
        except OSError:
            continue
    return False


def _probe_binary_version(_owner, resolved_exe: str | None, *, tool: str, is_fixture: bool) -> tuple[str, bool]:
    if is_fixture:
        return "protocol_fixture", False
    if not resolved_exe:
        return "unavailable", False
    try:
        proc = _owner.subprocess.run(
            [resolved_exe, "--version"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
            check=False,
        )
        lines = [ln.strip() for ln in (proc.stdout or proc.stderr or "").splitlines() if ln.strip()]
        if proc.returncode != 0 or not lines:
            return "unavailable", False
        first = lines[0]
        if tool == "godot":
            genuine = bool(_owner._GODOT_VERSION_RE.search(first))
            return first, genuine
        if tool == "dotnet":
            genuine = bool(_owner._DOTNET_VERSION_RE.match(first))
            return first, genuine
        return first, True
    except (OSError, _owner.subprocess.SubprocessError):
        return "unavailable", False


def probe_environment(
    _owner, *, dotnet_bin: str, godot_bin: str, explicit_protocol_fixture: bool,
    needs_dotnet: bool, needs_godot: bool,
) -> dict[str, Any]:
    """Collect honest Windows, Python, dotnet, and Godot version & fixture authenticity metadata."""
    dotnet_resolved = _owner._resolve_executable(dotnet_bin)
    godot_resolved = _owner._resolve_executable(godot_bin)

    dotnet_fixture = (
        explicit_protocol_fixture
        or _owner._is_protocol_fixture_bin(dotnet_bin)
        or (bool(dotnet_resolved) and _owner._is_temp_or_fixture_path(dotnet_resolved))
    )
    godot_fixture = (
        explicit_protocol_fixture
        or _owner._is_protocol_fixture_bin(godot_bin)
        or (bool(godot_resolved) and _owner._is_temp_or_fixture_path(godot_resolved))
    )

    if not godot_bin:
        godot_bin_kind = "unavailable"
        godot_version = "unavailable"
        godot_genuine = False
    elif godot_fixture:
        godot_bin_kind = "protocol_fixture"
        godot_version = "protocol_fixture"
        godot_genuine = False
    elif not godot_resolved:
        godot_bin_kind = "unavailable"
        godot_version = "unavailable"
        godot_genuine = False
    else:
        godot_version, godot_genuine = _owner._probe_binary_version(godot_resolved, tool="godot", is_fixture=False)
        godot_bin_kind = "real_godot" if godot_genuine else "protocol_fixture"

    dotnet_version, dotnet_genuine = _owner._probe_binary_version(dotnet_resolved, tool="dotnet", is_fixture=dotnet_fixture)
    dotnet_non_genuine = dotnet_fixture or not dotnet_resolved or not dotnet_genuine
    godot_non_genuine = godot_fixture or not godot_resolved or not godot_genuine

    protocol_fixture_only = bool(
        explicit_protocol_fixture
        or (needs_dotnet and dotnet_non_genuine)
        or (needs_godot and godot_non_genuine)
        or (not needs_dotnet and not needs_godot and (dotnet_fixture or godot_fixture))
    )
    windows_version = "non-windows"
    if hasattr(_owner.sys, "getwindowsversion"):
        wv = _owner.sys.getwindowsversion()
        windows_version = f"Windows-{wv.major}.{wv.minor}.{wv.build}"
    exclusions: list[str] = []
    if protocol_fixture_only:
        exclusions.append(
            "protocol_fixture_only: runner binary is a protocol fixture or unverified executable; proves adapter/report parsing only, not real Godot gameplay"
        )
    if godot_bin_kind == "unavailable" and needs_godot:
        exclusions.append("godot_bin_unavailable: real Godot runtime binary was not available")
    return {
        "os_platform": _owner.platform.platform(),
        "windows_version": windows_version,
        "python_version": _owner.platform.python_version(),
        "python_executable": _owner.sys.executable,
        "dotnet_bin": dotnet_bin,
        "dotnet_resolved_bin": dotnet_resolved or "",
        "dotnet_version": dotnet_version,
        "dotnet_genuine": dotnet_genuine,
        "godot_bin": godot_bin or "",
        "godot_resolved_bin": godot_resolved or "",
        "godot_version": godot_version,
        "godot_bin_kind": godot_bin_kind,
        "godot_genuine": godot_genuine,
        "protocol_fixture_only": protocol_fixture_only,
        "evidence_authenticity": "protocol_fixture" if protocol_fixture_only else "real_runtime",
        "unverified_exclusions": exclusions,
    }
