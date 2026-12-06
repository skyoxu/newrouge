"""Pure path, log-template, and acceptance-reference helpers for MVG envelopes."""
from __future__ import annotations

from pathlib import Path
import re

ENVELOPE_SCHEMA = "newrouge.mvg-input-envelope.v1"
TOPOLOGY_MANIFEST = Path("docs/planning/semantic-topology/topology-manifest.v1.json")
TOPOLOGY_EDGES = Path("docs/planning/semantic-topology/topology-edges.v1.json")


def _reference_path(value):
    value = "" if value is None else str(value).strip().replace("\\", "/")
    return re.sub(r":\d+(?::\d+)?$", "", value.split("#", 1)[0])


def _looks_like_path(value):
    return "/" in value or Path(value).suffix.lower() in {
        ".cs", ".gd", ".md", ".json", ".txt", ".yaml", ".yml", ".tscn", ".tres"}


def _is_log_template(value):
    """Recognize dated log examples, not executable test or authority paths."""
    return str(value).startswith(("logs/ci/<date>/", "logs/ci/<YYYY-MM-DD>/"))


def _acceptance_refs(value):
    """Extract Refs files, excluding explicit acceptance-anchor annotations."""
    tail = str(value).split("Refs:", 1)[1]
    # Anchors describe the preceding file; they are not repository paths.
    # Remove only the established annotation form so unknown/missing file
    # references, including extensionless files after an anchor, stay required.
    tail = re.sub(r"\(\s*anchor:\s*ACC:T\d+\.\d+\s*\)", " ", tail, flags=re.IGNORECASE)
    refs = []
    for token in re.split(r"[\s,;]+", tail.strip()):
        token = token.strip().strip("`").rstrip(".,;)")
        if token:
            refs.append(token)
    return refs
