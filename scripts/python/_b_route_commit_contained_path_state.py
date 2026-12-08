"""Repository path traversal state for one contained record lookup."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class ContainedPathWalk:
    path: Any
    bypass_cache: bool
    step_cache: dict[tuple[Path, str], Path]
    active_links: set[Path] = field(default_factory=set)
    steps: int = 0
