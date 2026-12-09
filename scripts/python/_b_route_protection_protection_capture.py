"""Protection capture."""

from __future__ import annotations

from _b_route_protection_protection_capture_package import _assemble_protection_capture
from _b_route_protection_protection_capture_reads import _read_protection_inventory_and_archive
from _b_route_protection_protection_capture_rechecks import _recheck_protection_raw_and_historical_reads
from pathlib import Path
from typing import Callable


def collect_protection(_owner, root: Path, epics: str, *, historical_inventory: str | None, between_reads: Callable[[], None] | None) -> ProtectionCapture:
    """Reuse Story 1.1, recollect its entire raw closure, then check it again.

    The observer has no project lock and never claims isolation or A eligibility.
    Invalid inventory still yields an honest candidate with its unresolved items.
    """
    root = _owner.Path(root).absolute()
    # The Story 1.1 in-process report contains discovery tuples. Its persisted
    # JSON contract uses arrays; convert that derived report, never input bytes.
    report, diagnostics, raw_files, rows, historical = _read_protection_inventory_and_archive(
        _owner, root, epics, historical_inventory, between_reads,
    )
    historical_paths = _recheck_protection_raw_and_historical_reads(
        _owner, root, report, diagnostics, raw_files, rows, historical,
    )
    return _assemble_protection_capture(
        _owner, root, report, diagnostics, raw_files, rows, historical, historical_paths,
    )
