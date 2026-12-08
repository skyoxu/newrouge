"""Task compilation compilation inspection."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import _b_route_task_compilation_compilation_inspect_evidence as _compilation_inspect_evidence


def inspect(_owner, root: Path | str, *, operation_id: str) -> dict[str, Any]:
    """Read-only inspection of a prepared/reserved task compilation operation."""
    root_path = Path(root).resolve()
    envelope = _owner.journal.read_operation(root_path, operation_id=operation_id)
    _owner._require(
        envelope["schema_version"] == _owner.OPERATION_SCHEMA,
        _owner.OPERATION_SCHEMA,
        envelope["schema_version"],
        _owner.codec.ReasonCode.SCHEMA_MISMATCH,
        operation_id=operation_id,
    )
    intent = _owner.commit.validate_local(root_path, envelope)
    sealed = _owner.commit._sealed_targets(intent) if intent is not None else None
    snapshot = _owner.CompilationSnapshot(root_path)
    differences: list[dict[str, Any]] = []
    diagnostics: list[dict[str, Any]] = []
    _compilation_inspect_evidence._inspect_compilation_authorities(_owner, root_path, envelope, operation_id, intent, snapshot, diagnostics)
    _compilation_inspect_evidence._inspect_compilation_targets(_owner, root_path, envelope, operation_id, sealed, differences, diagnostics)
    try:
        snapshot.verify()
    except _owner.codec.CodecError as err:
        diagnostics.append(err.diagnostic.to_dict())
    return {
        **_owner._result(envelope),
        "target_differences": differences,
        "diagnostics": diagnostics,
        "status": "blocked" if diagnostics else "inspected",
        "eligibility": "read-only inspect; reserve and apply revalidate current proof and live triplet projection",
    }
