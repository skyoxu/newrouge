#!/usr/bin/env python3
"""
Validate scripts/sc internal module wiring.

This is a deterministic "stop-loss" check to prevent broken imports after syncing
scripts between sibling repos. It scans `scripts/sc/*.py` for:
  - `from _<name> import ...`
  - `import _<name>`
and asserts `scripts/sc/_<name>.py` exists.

It does NOT execute any scripts and does NOT require .taskmaster inputs.

Outputs:
  - JSON report to --out

Exit codes:
  - 0: ok
  - 1: missing internal modules
  - 2: unexpected error

Usage (Windows):
  py -3 scripts/python/check_sc_internal_imports.py --out logs/ci/<date>/sc-internal-imports.json
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any


# Only match "single-underscore" internal modules (e.g., _taskmaster),
# and explicitly ignore dunder modules like __future__.
FROM_RE = re.compile(r"^\s*from\s+(_(?!_)[A-Za-z0-9_]+)\s+import\s+", re.MULTILINE)
IMPORT_RE = re.compile(r"^\s*import\s+(_(?!_)[A-Za-z0-9_]+)\b", re.MULTILINE)


def repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _iter_sc_sources(sc_dir: Path) -> list[Path]:
    sources = [p for p in sc_dir.glob("*.py") if not p.name.startswith("__")]
    build_dir = sc_dir / "build"
    if build_dir.is_dir():
        sources.extend(p for p in build_dir.glob("*.py") if not p.name.startswith("__"))
    sources.sort(key=lambda p: p.relative_to(sc_dir).as_posix())
    return sources


def _resolves_internal_module(src: Path, mod: str, *, sc_dir: Path, py_dir: Path) -> bool:
    candidates = (src.parent / f"{mod}.py", sc_dir / f"{mod}.py", py_dir / f"{mod}.py")
    return any(candidate.is_file() for candidate in candidates)


def main() -> int:
    ap = argparse.ArgumentParser(description="Check scripts/sc internal module imports.")
    ap.add_argument("--out", required=True, help="Output JSON path.")
    args = ap.parse_args()

    root = repo_root()
    sc_dir = root / "scripts" / "sc"
    py_dir = root / "scripts" / "python"
    out_path = Path(args.out) if Path(args.out).is_absolute() else (root / args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    if not sc_dir.exists():
        payload: dict[str, Any] = {"status": "skipped", "reason": "missing:scripts/sc", "missing": []}
        out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
        return 0

    sources = _iter_sc_sources(sc_dir)
    imports: dict[str, set[str]] = {}
    src_by_key: dict[str, Path] = {}
    for py in sources:
        rel_key = py.relative_to(sc_dir).as_posix()
        src_by_key[rel_key] = py
        text = py.read_text(encoding="utf-8", errors="strict")
        mods = set(FROM_RE.findall(text)) | set(IMPORT_RE.findall(text))
        if mods:
            imports[rel_key] = set(mods)

    missing: list[dict[str, Any]] = []
    for src_key, mods in sorted(imports.items()):
        src_path = src_by_key[src_key]
        for mod in sorted(mods):
            if not _resolves_internal_module(src_path, mod, sc_dir=sc_dir, py_dir=py_dir):
                expected = src_path.parent / f"{mod}.py"
                missing.append({"source": src_key, "module": mod, "expected": str(expected.relative_to(root).as_posix())})

    payload = {
        "status": "ok" if not missing else "fail",
        "sc_dir": str(sc_dir.relative_to(root).as_posix()),
        "sc_files_scanned": len(sources),
        "imports": {k: sorted(v) for k, v in sorted(imports.items())},
        "missing": missing,
    }
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return 0 if not missing else 1


if __name__ == "__main__":
    raise SystemExit(main())
