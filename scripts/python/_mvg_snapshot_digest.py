"""Deterministic runtime snapshot inventory digest."""
from __future__ import annotations

import hashlib
import json


def snapshot_digest(hashes: dict) -> str:
    """Keep receipt consumers on the producer's exact inventory identity."""
    return hashlib.sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest()
