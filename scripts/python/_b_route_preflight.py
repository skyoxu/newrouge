"""Read-only migration preview over original bytes and explicit external intents.

No normalization, ID allocation, semantic approval, publication or recovery runs
here. The five Story 1.5 authorization fields always remain false.
"""
from __future__ import annotations

import datetime as dt
import os
import re
from pathlib import Path
from typing import Any, Callable

import _b_route_codec as codec
import _b_route_preflight_preflight_candidate_inventory as _preflight_candidate_inventory
import _b_route_preflight_preflight_candidate_refs as _preflight_candidate_refs
import _b_route_preflight_preflight_changes as _preflight_changes
import _b_route_preflight_preflight_current_inventory as _preflight_current_inventory
import _b_route_preflight_preflight_governance as _preflight_governance
import _b_route_preflight_preflight_intent_import as _preflight_intent_import
import _b_route_preflight_preflight_owned_refs as _preflight_owned_refs
import _b_route_preflight_preflight_pending as _preflight_pending
import _b_route_preflight_preflight_primitives as _preflight_primitives
import _b_route_preflight_preflight_protection as _preflight_protection
import _b_route_preflight_preflight_run_directory as _preflight_run_directory
import _b_route_preflight_preflight_service as _preflight_service
import _b_route_preflight_preflight_task_views as _preflight_task_views
from functools import partial as _bind_child
from _plan_mvg_runtime import _LiveModuleProxy

_OWNER = _LiveModuleProxy()
_OWNER.bind(globals())
import _b_route_inventory as inventory
import _b_route_protection as protection
import _b_route_records as records
from _b_route_record_owners import resolve_owned_ref

SCHEMA = "newrouge.b-route-migration-preflight.v1"
INTENTS_VERSION = "newrouge.b-route-preflight-intents.v1"
PROTECTION_VERSION = "newrouge.b-route-protection-input.v1"
ADR = "docs/adr/ADR-0040-b-route-stages-authority-and-activation.md"
GOVERNANCE = ("docs/planning/b-route/policy.v1.json", records.CATALOG_PATH,
              "docs/planning/b-route/task-origins.v1.json")
PENDING = "docs/planning/semantic-topology/capability-apply.pending.json"


def fail(code, path, expected, actual, entity=None):
    return _preflight_primitives.fail(_OWNER, code, path, expected, actual, entity)


def shape(value, fields, path):
    return _preflight_primitives.shape(_OWNER, value, fields, path)


def text(value, path):
    return _preflight_primitives.text(_OWNER, value, path)


def path(value):
    return _preflight_primitives.path(_OWNER, value)


def digest(value, location):
    return _preflight_primitives.digest(_OWNER, value, location)


class Observations:
    """Cache every successful or absent observation and re-read before output."""
    def __init__(self, root):
        self.root = Path(root).absolute()
        self.values: dict[str, bytes | None] = {}
        self.errors: dict[str, dict] = {}
        self.directories: dict[str, list[str]] = {}

    def read(self, source, *, optional=False):
        source = path(source)
        try:
            inventory.safe_input(self.root, source, allow_logs=True)
            data = codec.read_reference_bytes(self.root, source)
        except codec.CodecError as error:
            # Only a proved missing path is a legal absence observation.
            if error.diagnostic.reason_code == codec.ReasonCode.FILE_NOT_FOUND:
                data = None
                if source in self.values and self.values[source] is not None:
                    fail(codec.ReasonCode.FILE_CHANGED, source, "original bytes", "now missing")
                self.values[source] = None
                if optional:
                    return None
            self.errors[source] = error.diagnostic.to_dict()
            raise
        except (OSError, ValueError) as error:
            fail(codec.ReasonCode.UNSAFE_PATH, source, "safe contained regular file", type(error).__name__)
        if source in self.values and self.values[source] != data:
            fail(codec.ReasonCode.FILE_CHANGED, source, "same original bytes", "changed on repeated read")
        self.values[source] = data
        return data

    def merge_verified(self, observed: dict[str, bytes]) -> None:
        """Merge pre-verified raw bytes while enforcing identical-byte drift checks."""
        for obs_rel, obs_bytes in observed.items():
            if obs_rel in self.values and self.values[obs_rel] != obs_bytes:
                fail(codec.ReasonCode.FILE_CHANGED, obs_rel, "same original bytes", "changed on repeated read")
            self.values[obs_rel] = obs_bytes

    def json(self, source):
        return codec.strict_json_loads(self.read(source))

    def scan(self, directory):
        """Record membership too, so newly added governance cannot evade drift."""
        directory = path(directory)
        result = []
        candidate = inventory.safe_input(self.root, directory, allow_logs=True)
        # safe_input checked the caller's spelling and every original ancestor
        # before resolving the physical anchor (including Windows 8.3 aliases).
        physical_root = self.root.resolve(strict=True)
        if candidate.exists():
            inventory.no_reparse(candidate)
            if not candidate.is_dir():
                fail(codec.ReasonCode.INVALID_TYPE, directory, "directory", "non-directory")
            def traversal_error(error):
                fail(codec.ReasonCode.READ_ERROR, directory, "readable complete directory membership", type(error).__name__)
            for current, dirs, files in os.walk(candidate, followlinks=False, onerror=traversal_error):
                for name in dirs + files:
                    inventory.no_reparse(Path(current, name))
                for name in files:
                    source = (Path(current) / name).relative_to(physical_root).as_posix()
                    result.append(source)
        result.sort()
        if directory in self.directories and self.directories[directory] != result:
            fail(codec.ReasonCode.FILE_CHANGED, directory, self.directories[directory], result)
        self.directories[directory] = result
        return result

    def finish(self):
        import _b_route_commit as commit
        diagnostics = []
        with commit.pass_cache_scope(fresh=True):
            for source, before in list(self.values.items()):
                try:
                    after = self.read(source, optional=before is None)
                    if after != before:
                        fail(codec.ReasonCode.FILE_CHANGED, source, "original observation", "changed")
                except codec.CodecError as error:
                    diagnostics.append(error.diagnostic.to_dict())
            for source in list(self.errors):
                if source in self.values:
                    continue
                try:
                    self.read(source, optional=True)
                except codec.CodecError as error:
                    if error.diagnostic.to_dict() == self.errors[source]:
                        continue
                diagnostics.append(codec.Diagnostic(codec.ReasonCode.FILE_CHANGED, codec.Stage.BUNDLE,
                    expected={"path": source, "value": "same failed observation"},
                    actual="changed observation", resume_ref=source).to_dict())
            for directory in list(self.directories):
                try:
                    self.scan(directory)
                except (codec.CodecError, OSError, ValueError) as error:
                    diagnostics.append(error.diagnostic.to_dict() if isinstance(error, codec.CodecError)
                        else codec.Diagnostic(codec.ReasonCode.FILE_CHANGED, codec.Stage.BUNDLE,
                            expected=directory, actual="directory changed", resume_ref=directory).to_dict())
        return diagnostics

    def identities(self):
        return [{"path": key, "exists": value is not None,
                 "raw_digest": codec.raw_digest(value) if value is not None else None}
                for key, value in sorted(self.values.items())]


def owned(value, observations):
    return _preflight_owned_refs.owned(_OWNER, value, observations)


def _binding(value, observations, *, allow_missing=False):
    return _preflight_owned_refs._binding(_OWNER, value, observations, allow_missing=allow_missing)
_load_protection = _bind_child(_preflight_protection._load_protection, _OWNER)
_carrier = _bind_child(_preflight_candidate_refs._carrier, _OWNER)
_references = _bind_child(_preflight_candidate_refs._references, _OWNER)
_task_entities = _bind_child(_preflight_task_views._task_entities, _OWNER)
_state_preserved = _bind_child(_preflight_task_views._state_preserved, _OWNER)
_file_locator = _bind_child(_preflight_task_views._file_locator, _OWNER)
_change = _bind_child(_preflight_task_views._change, _OWNER)
_changes = _bind_child(_preflight_changes._changes, _OWNER)
_intents = _bind_child(_preflight_intent_import._intents, _OWNER)
_governance = _bind_child(_preflight_governance._governance, _OWNER)
_native_diagnostics = _bind_child(_preflight_current_inventory._native_diagnostics, _OWNER)
_current_inventory = _bind_child(_preflight_current_inventory._current_inventory, _OWNER)


class CandidateView:
    """Resolve logical files to complete candidate bytes, then observed disk."""
    def __init__(self, observations, candidate):
        self.observations, self.candidate = observations, candidate

    def read(self, source):
        # Even an overlaid/new target keeps its original presence observation.
        current = self.observations.read(source, optional=True)
        return self.candidate.get(source, current)
_candidate_inventory = _bind_child(_preflight_candidate_inventory._candidate_inventory, _OWNER)
_pending = _bind_child(_preflight_pending._pending, _OWNER)


def preflight(root: Path, epics: str, protection_input: str, candidate_path: str, intents_path: str,
              *, before_reread: Callable[[], None] | None = None) -> dict:
    """Return a preview; the optional callback is an explicit fault-test seam."""
    return _preflight_service.preflight(
        _OWNER, root, epics, protection_input, candidate_path, intents_path, before_reread=before_reread,
    )


def create_run_directory(root, run_id):
    return _preflight_run_directory.create_run_directory(_OWNER, root, run_id)
