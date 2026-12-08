"""Stage5 obligations task impact paths."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _collect_task_touched_paths(
    _owner, *, root: Path, prior_binding: dict[str, Any], triplet: dict[str, Any],
    conserved_task_ids: list[int], virtual_files: dict[str, bytes] | None,
) -> set[str]:
    """Extract repository-relative paths touched by conserved Tasks' objects, contractRefs, test_refs, and Refs:."""
    vfiles = virtual_files or {}
    paths: set[str] = set()

    def _try_add_existing(candidate: str) -> None:
        cleaned = candidate.strip().strip("`\"'.,;()[]")
        if not cleaned:
            return
        cleaned = cleaned.split("#", 1)[0].strip()
        if "/" not in cleaned:
            return
        try:
            norm = _owner.codec.validate_reference_path(cleaned)
        except _owner.codec.CodecError:
            return
        if norm in vfiles:
            paths.add(norm)
            return
        try:
            disk_path = _owner.journal._operation_path(root, norm)
        except _owner.codec.CodecError:
            return
        if disk_path.is_file():
            paths.add(norm)

    for obj in prior_binding.get("implementation_objects", []):
        tref = obj.get("target_ref")
        if type(tref) is dict:
            for frow in tref.get("files", []):
                if type(frow) is dict and type(frow.get("path")) is str:
                    paths.add(_owner.codec.validate_reference_path(frow["path"]))
    contract_files_dir = root / "Game.Core/Contracts"
    contract_sources: dict[str, bytes] | None = None
    for tid in conserved_task_ids:
        back_rows = [r for r in triplet["docs"]["back"] if r["taskmaster_id"] == tid]
        gameplay_rows = [r for r in triplet["docs"]["gameplay"] if r["taskmaster_id"] == tid]
        rows = [triplet["master"][tid], *back_rows, *gameplay_rows]
        for row in rows:
            for tref_path in row.get("test_refs") or []:
                if type(tref_path) is str:
                    _try_add_existing(tref_path)
            for cref in row.get("contractRefs") or []:
                if type(cref) is str and cref.strip():
                    if contract_sources is None and contract_files_dir.is_dir():
                        contract_sources = _owner.records._Bytes({}, root).contracts()
                    if contract_sources:
                        bound = _owner.contract_bindings.resolve_contract(root, cref.strip(), sources=contract_sources)
                        if bound is not None:
                            for brow in bound["bindings"]:
                                paths.add(_owner.codec.validate_reference_path(brow["path"]))
        for vrow in (*back_rows, *gameplay_rows):
            for acc in vrow.get("acceptance") or []:
                if type(acc) is not str:
                    continue
                match = _owner._REFS_SEGMENT_RE.search(acc)
                if match is None:
                    continue
                for raw_tok in _owner.re.split(r"[\s,;]+", match.group(1)):
                    if raw_tok:
                        _try_add_existing(raw_tok)
    return paths
