"""Offline, read-only structural validation of B-route candidate records.

These results describe supplied declarations and references. They do not confer
adoption, publication, Task readiness, runtime acceptance, or historical proof.
"""
from __future__ import annotations

import os
import posixpath
import stat
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath
from typing import Any

import _b_route_codec as codec


BASE = "docs/planning/b-route/"
CATALOG_PATH = BASE + "catalog.v1.json"
PROJECTION_CODEC = codec.PROJECTION_CODEC
SCHEMA_DIRECTORY = Path(__file__).resolve().parents[2] / BASE / "schemas"
_DEFAULT_SCHEMA_DIRECTORY = SCHEMA_DIRECTORY
_TASK_DOC_DIGEST_CACHE: dict[tuple[str, str], str] = {}
_VALIDATED_RECORD_SCHEMA_CACHE: set[tuple[str, str]] = set()


def _fail(code: codec.ReasonCode, *, path: str | None = None,
          pointer: str | None = None, expected: Any = None, actual: Any = None,
          entity_id: str | None = None, stage: codec.Stage = codec.Stage.BUNDLE) -> None:
    location = {"path": path, "json_pointer": pointer}
    raise codec.CodecError(codec.Diagnostic(code, stage, entity_id,
        dict(location, value=expected), dict(location, value=actual), path))


def _key(value: Any) -> str:
    # A comparison key only: payloads and original bytes are never rewritten.
    return codec.canonical_digest(value)


def _path(value: str) -> str:
    codec.validate_reference_path(value)
    normalized = posixpath.normpath(value)
    if normalized == ".":
        _fail(codec.ReasonCode.UNSAFE_PATH, path=value, expected="file path", actual=value)
    return normalized


def _managed_candidate(path: str) -> bool:
    return path in (CATALOG_PATH, BASE + "policy.v1.json", BASE + "task-origins.v1.json") or path.startswith((BASE + "plans/", BASE + "bindings/", BASE + "commits/"))


def _unique(rows: list, *, path: str, pointer: str, key=lambda value: value,
            code: codec.ReasonCode = codec.ReasonCode.MAPPING_MISMATCH) -> dict:
    result = {}
    for row in rows:
        identity = key(row)
        if identity in result:
            _fail(code, path=path, pointer=pointer, expected="unique entries", actual=identity)
        result[identity] = row
    return result


@dataclass(frozen=True)
class RecordValidation:
    ok: bool
    diagnostic: codec.Diagnostic
    schema_validated: bool = False
    content_identity: codec.ContentIdentity | None = None
    entity_id: str | None = None
    revision: int | None = None
    path: str | None = None
    claim: str = "record_structure_only"
    references_validated: bool = False
    monotonicity_checked: bool = False
    target_projection_verified: bool = False

    @property
    def raw_identity(self) -> str | None:
        return self.content_identity.raw_digest if self.content_identity is not None else None

    def to_dict(self) -> dict:
        return {"ok": self.ok, "claim": self.claim, "schema_validated": self.schema_validated,
            "references_validated": self.references_validated,
            "monotonicity_checked": self.monotonicity_checked,
            "target_projection_verified": self.target_projection_verified,
            "diagnostic": self.diagnostic.to_dict(), "entity_id": self.entity_id,
            "revision": self.revision, "path": self.path, "raw_identity": self.raw_identity,
            "content_identity": self.content_identity.to_dict() if self.content_identity else None}


@dataclass(frozen=True)
class BundleValidation:
    ok: bool
    diagnostic: codec.Diagnostic
    schema_validated: bool = False
    references_validated: bool = False
    monotonicity_checked: bool = False
    target_projection_verified: bool = False
    claim: str = "candidate_structure_only"
    historical_targets_not_revalidated: tuple = ()

    def to_dict(self) -> dict:
        return {"ok": self.ok, "claim": self.claim, "schema_validated": self.schema_validated,
            "references_validated": self.references_validated,
            "monotonicity_checked": self.monotonicity_checked,
            "target_projection_verified": self.target_projection_verified,
            "diagnostic": self.diagnostic.to_dict(),
            "historical_targets_not_revalidated": list(self.historical_targets_not_revalidated)}


def record_failure(diagnostic: codec.Diagnostic, *, path: str | None = None) -> RecordValidation:
    return RecordValidation(False, diagnostic, path=path)


def bundle_failure(diagnostic: codec.Diagnostic) -> BundleValidation:
    return BundleValidation(False, diagnostic)


def _schema_validator(schema_id):
    from _b_route_schema_resources import validator
    return validator(schema_id, SCHEMA_DIRECTORY)


def _validate_schema(value: dict, path: str | None) -> None:
    schema = value.get("schema_version")
    if type(schema) is not str:
        _fail(codec.ReasonCode.MISSING_REQUIRED_FIELD if "schema_version" not in value else codec.ReasonCode.INVALID_TYPE,
              path=path, pointer="/schema_version", stage=codec.Stage.SCHEMA,
              expected="registered schema string", actual=schema)
    if schema not in codec.SCHEMA_IDENTITY_REGISTRY:
        _fail(codec.ReasonCode.UNKNOWN_SCHEMA, path=path, pointer="/schema_version",
              stage=codec.Stage.SCHEMA, expected="registered schema", actual=schema)
    if codec.SCHEMA_IDENTITY_REGISTRY[schema] is None:
        _fail(codec.ReasonCode.IDENTITY_UNPROVABLE, path=path, stage=codec.Stage.SCHEMA,
              expected="approved record identity adapter", actual=schema)
    try:
        validator = _schema_validator(schema)
    except codec.CodecError:
        raise
    except Exception as error:
        _fail(codec.ReasonCode.SCHEMA_RESOURCE_ERROR, path=path, stage=codec.Stage.SCHEMA,
              expected="locally resolvable schema", actual=type(error).__name__)
    dg = None
    if SCHEMA_DIRECTORY == _DEFAULT_SCHEMA_DIRECTORY and type(value) is dict:
        try:
            dg = codec.canonical_digest(value)
        except Exception:
            dg = None
        if dg is not None and (schema, dg) in _VALIDATED_RECORD_SCHEMA_CACHE:
            return
    try:
        error = next(validator.iter_errors(value), None)
    except codec.CodecError:
        raise
    except Exception as error:
        _fail(codec.ReasonCode.SCHEMA_RESOURCE_ERROR, path=path, stage=codec.Stage.SCHEMA,
              expected="locally resolvable schema", actual=type(error).__name__)
    if error is not None:
        # Closed union branches still report the actual failing field. Choose
        # the branch whose declared discriminators best match the input.
        while error.context and type(error.instance) is dict and ("oneOf" in error.schema or "anyOf" in error.schema):
            branches = error.schema.get("oneOf", error.schema.get("anyOf"))
            def mismatches(index):
                total = 0
                for field, rule in branches[index].get("properties", {}).items():
                    if field in error.instance:
                        total += int("const" in rule and error.instance[field] != rule["const"])
                        total += int("enum" in rule and error.instance[field] not in rule["enum"])
                return total
            indices = {child.schema_path[0] for child in error.context if child.schema_path and type(child.schema_path[0]) is int}
            if not indices:
                break
            selected = min(indices, key=lambda index: (mismatches(index), index))
            error = next(child for child in error.context if child.schema_path and child.schema_path[0] == selected)
        codes = {"required": codec.ReasonCode.MISSING_REQUIRED_FIELD,
                 "additionalProperties": codec.ReasonCode.UNKNOWN_FIELD,
                 "enum": codec.ReasonCode.INVALID_ENUM, "const": codec.ReasonCode.INVALID_ENUM,
                 "type": codec.ReasonCode.INVALID_TYPE,
                 "uniqueItems": codec.ReasonCode.MAPPING_MISMATCH}
        pointer = "/" + "/".join(str(part).replace("~", "~0").replace("/", "~1") for part in error.absolute_path)
        code = codes.get(error.validator, codec.ReasonCode.SCHEMA_VALIDATION_FAILED)
        if error.validator in ("const", "enum") and error.absolute_path and error.absolute_path[-1] == "schema_version":
            code = codec.ReasonCode.SCHEMA_MISMATCH
        _fail(code,
              path=path, pointer=pointer, stage=codec.Stage.SCHEMA,
              expected={"rule": error.validator, "constraint": error.validator_value}, actual=error.message)
    if SCHEMA_DIRECTORY == _DEFAULT_SCHEMA_DIRECTORY and dg is not None:
        if len(_VALIDATED_RECORD_SCHEMA_CACHE) >= 1024:
            _VALIDATED_RECORD_SCHEMA_CACHE.clear()
        _VALIDATED_RECORD_SCHEMA_CACHE.add((schema, dg))


def _managed_path(value: dict) -> str:
    schema, entity_id, revision = codec._record_identity(value)
    kind = schema.removeprefix("newrouge.b-route-").removesuffix(".v1")
    if kind in ("plan", "binding", "commit"):
        if entity_id in (".", "..") or "/" in entity_id:
            _fail(codec.ReasonCode.UNSAFE_PATH, expected="portable identity component", actual=entity_id)
        codec.validate_reference_path(entity_id)
    if kind == "plan":
        return BASE + f"plans/{entity_id}/{revision}.json"
    if kind == "binding":
        return BASE + f"bindings/{entity_id}/{revision}.json"
    if kind == "commit":
        return BASE + f"commits/{entity_id}.json"
    return BASE + {"policy": "policy.v1.json", "origins": "task-origins.v1.json", "catalog": "catalog.v1.json"}[kind]


def plan_relation_checks(value: dict, path: str) -> None:
    requirements = _unique(value["requirements"], path=path, pointer="/requirements", key=lambda row: row["requirement_id"])
    domain = set(requirements)
    verifications = _unique(value["requirement_verification"], path=path, pointer="/requirement_verification", key=lambda row: row["requirement_id"])
    applicable = _unique(value["applicability"], path=path, pointer="/applicability", key=lambda row: row["requirement_id"])
    coverage = _unique(value["coverage_table"], path=path, pointer="/coverage_table", key=lambda row: row["requirement_id"])
    evidence = _unique(value["requirement_evidence"], path=path, pointer="/requirement_evidence", key=lambda row: (row["requirement_id"], row["evidence_id"]))
    if set(verifications) != domain or set(applicable) != domain or set(coverage) != domain:
        _fail(codec.ReasonCode.MAPPING_MISMATCH, path=path, expected="complete Requirement domains", actual="different domains")
    for rid, row in verifications.items():
        if coverage[rid] != {key: item for key, item in row.items() if key != "evidence_ids"}:
            _fail(codec.ReasonCode.MAPPING_MISMATCH, path=path, pointer="/coverage_table", expected="complete seven-field projection", actual=rid)
        if any(row[key] != applicable[rid][key] for key in ("disposition", "rationale")):
            _fail(codec.ReasonCode.MAPPING_MISMATCH, path=path, pointer="/applicability", expected="matching disposition and rationale", actual=rid)
        if row["disposition"] == "other_verification" and row["sink_id"] not in requirements[rid]["non_task_sinks"]:
            _fail(codec.ReasonCode.MAPPING_MISMATCH, path=path, expected="declared Requirement sink", actual=row["sink_id"])
        for eid in row["evidence_ids"]:
            if (rid, eid) not in evidence:
                _fail(codec.ReasonCode.UNRESOLVED_REFERENCE, path=path, expected="same-Requirement evidence", actual=[rid, eid])
    if any(rid not in domain for rid, _eid in evidence):
        _fail(codec.ReasonCode.MAPPING_MISMATCH, path=path, expected="known Requirement evidence", actual="unknown Requirement")
    for plural in ("flows", "commands", "states"):
        definitions = _unique(value["definitions"][plural], path=path, pointer="/definitions/" + plural, key=lambda row: row["id"], code=codec.ReasonCode.DUPLICATE_OWNER)
        for definition in definitions.values():
            if not set(definition["requirement_ids"]) <= domain:
                _fail(codec.ReasonCode.MAPPING_MISMATCH, path=path, expected="declared Requirement IDs", actual=definition["id"])
    _unique(value["requirement_route_memberships"], path=path, pointer="/requirement_route_memberships", key=lambda row: (row["requirement_id"], row["flow_id"]))


def plan_graph_checks(value: dict, path: str) -> None:
    """Reuse native topology checks; historical text-only Flows stay eligible.

    This local adapter has no source ledger context. External owner authority
    remains a bundle responsibility. Local declared endpoints, boundary
    correspondence, reachability and SCC exits share the native graph owner.
    """
    graph_flows = [row for row in value['definitions']['flows'] if 'graph' in row]
    if not graph_flows:
        return
    from _b_route_flow_graph import check_graph, flow_local_predicates
    owners = {(kind, row['id']): (('existing', value['plan_id'], value['revision']), row)
              for kind, plural in (('flow', 'flows'), ('command', 'commands'), ('state', 'states'))
              for row in value['definitions'][plural]}
    def resolve(use, expected_kind=None):
        if expected_kind is not None and use['kind'] != expected_kind:
            _fail(codec.ReasonCode.UNRESOLVED_REFERENCE, path=path,
                  expected=expected_kind, actual=use['kind'])
        if use.get('owner_plan_id') == value['plan_id'] and use.get('owner_revision') == value['revision']:
            key = use['kind'], use['definition_id']
            if key not in owners:
                _fail(codec.ReasonCode.UNRESOLVED_REFERENCE, path=path,
                      expected='declared local logical owner', actual=use['definition_id'])
            return owners[key][1]
        # External LogicalDefinitionUse integrity is already checked by the
        # complete bundle owner; text-only external plans fabricate no nodes.
        return None
    def unique(rows, key, label):
        return _unique(rows, path=path, pointer='/' + label, key=key)
    check_graph({'definitions': {'flows': graph_flows}}, owners, resolve, unique=unique,
        flow_predicates=lambda flow, resolver: flow_local_predicates(flow, resolver, unique=unique))


def plan_evidence_checks(plan: dict, path: str) -> None:
    refs = _unique(plan["evidence_source_refs"], path=path, pointer="/evidence_source_refs", key=lambda row: (row["owner"], row["ref"]))
    used = set()
    locators = []
    for row in plan["requirement_evidence"]:
        owners = ("implementation_reference", "contract") if row["kind"] == "implementation_reference" else (row["kind"],)
        locators.append((owners, row["source_ref"]))
    for row in plan["requirement_verification"]:
        for field, owner in (("verification_ref", "other_verification"), ("authority_ref", "authority")):
            if row[field] is not None:
                locators.append(((owner,), row[field]))
    for owners, locator in locators:
        matching = {(owner, locator) for owner in owners if (owner, locator) in refs}
        if len(matching) != 1:
            _fail(codec.ReasonCode.UNRESOLVED_REFERENCE, path=path, pointer="/evidence_source_refs", expected="exactly one owner/locator binding", actual=locator)
        used.update(matching)
    if used != set(refs):
        _fail(codec.ReasonCode.MAPPING_MISMATCH, path=path, pointer="/evidence_source_refs", expected="only referenced descriptions", actual=sorted(set(refs) - used))


def _local(value: dict, path: str) -> None:
    kind = value["schema_version"]
    if kind.endswith("plan.v1"):
        plan_relation_checks(value, path)
        plan_graph_checks(value, path)
        # The shared graph schema also serves native proposals. Formal records
        # must resolve every proposed owner even in graph/handoff nested uses.
        for child in _walk(value):
            if "proposed_owner_key" in child:
                _fail(codec.ReasonCode.UNRESOLVED_REFERENCE, path=path,
                      expected="fully resolved formal logical owner", actual=child.get("definition_id"))
        previous = value["lineage"]["previous_plan_ref"]
        if previous is not None and (previous["entity_id"] != value["plan_id"] or previous["revision"] >= value["revision"]):
            _fail(codec.ReasonCode.REVISION_MISMATCH, path=path, pointer="/lineage/previous_plan_ref", expected="same plan, older revision", actual=previous)
        for proof in [*value["adoption_proof_refs"], *([value["native_candidate_ref"]] if "native_candidate_ref" in value else [])]:
            proof_path = _path(proof["ref"].partition("#")[0])
            if proof_path.startswith(BASE + "commits/") or proof_path == CATALOG_PATH:
                _fail(codec.ReasonCode.DIGEST_CYCLE, path=path, expected="independent planning proof", actual=proof_path)
    elif kind.endswith("binding.v1"):
        if value["plan_id"] != value["plan_ref"]["entity_id"]:
            _fail(codec.ReasonCode.UNKNOWN_ENTITY, path=path, expected=value["plan_id"], actual=value["plan_ref"]["entity_id"])
        _unique(value["task_mappings"], path=path, pointer="/task_mappings", key=lambda row: row["task_id"])
        parts = _unique(value["parts"], path=path, pointer="/parts", key=lambda row: row["kind"])
        applicable_parts = {kind for kind, row in parts.items() if row["applicability"] == "applicable"}
        for index, mapping in enumerate(value["task_mappings"]):
            if not set(mapping["part_kinds"]) <= applicable_parts:
                _fail(codec.ReasonCode.MAPPING_MISMATCH, path=path,
                      pointer=f"/task_mappings/{index}/part_kinds",
                      expected="declared applicable binding responsibilities",
                      actual=sorted(set(mapping["part_kinds"]) - applicable_parts))
        _unique(value["implementation_objects"], path=path, pointer="/implementation_objects", key=lambda row: row["id"])
        _unique(value["obligations"], path=path, pointer="/obligations", key=lambda row: row["id"])


def _reference_syntax(value: dict, path: str) -> None:
    """Validate declared reference spelling without observing any target bytes."""
    reference_fields = {"path", "schema_version", "entity_id", "revision", "digest", "verification_mode", "codec_version"}

    def check_path(candidate: str, pointer: str) -> None:
        try:
            codec.validate_reference_path(candidate)
        except codec.CodecError as error:
            diagnostic = error.diagnostic
            _fail(diagnostic.reason_code, path=path, pointer=pointer,
                  expected=diagnostic.expected, actual=candidate,
                  stage=diagnostic.stage or codec.Stage.PATH)

    def visit(item: Any, pointer: str) -> None:
        if type(item) is dict:
            if set(item) == reference_fields:
                try:
                    codec.TypedReference.from_value(item)
                except codec.CodecError as error:
                    diagnostic = error.diagnostic
                    _fail(diagnostic.reason_code, path=path, pointer=pointer + "/path",
                          expected=diagnostic.expected, actual=item["path"],
                          entity_id=item["entity_id"], stage=diagnostic.stage or codec.Stage.REFERENCE)
            elif "path" in item:
                check_path(item["path"], pointer + "/path")
            if set(item) == {"owner", "ref", "files"} and item["owner"] != "contract":
                check_path(item["ref"].partition("#")[0], pointer + "/ref")
            if "target_paths" in item:
                for index, target in enumerate(item["target_paths"]):
                    check_path(target, pointer + f"/target_paths/{index}")
            for key, child in item.items():
                component = key.replace("~", "~0").replace("/", "~1")
                visit(child, pointer + "/" + component)
        elif type(item) is list:
            for index, child in enumerate(item):
                visit(child, pointer + "/" + str(index))

    visit(value, "")


def validate_record(data: bytes | str | dict, *, path: str | None = None) -> RecordValidation:
    try:
        value, identity = codec._decode_content(data)
        if type(value) is not dict:
            _fail(codec.ReasonCode.INVALID_TYPE, path=path, stage=codec.Stage.SCHEMA, expected="record object", actual=type(value).__name__)
        _validate_schema(value, path)
        schema, entity_id, revision = codec._record_identity(value)
        expected_path = _managed_path(value)
        if path is not None and (codec.validate_reference_path(path) != expected_path):
            _fail(codec.ReasonCode.INVALID_REFERENCE, path=path, stage=codec.Stage.PATH, expected=expected_path, actual=path)
        _reference_syntax(value, path or expected_path)
        _local(value, path or expected_path)
        return RecordValidation(True, codec.Diagnostic(codec.ReasonCode.OK, codec.Stage.SCHEMA, entity_id),
                                True, identity, entity_id, revision, path)
    except codec.CodecError as error:
        return record_failure(error.diagnostic, path=path)


@dataclass(frozen=True)
class TaskJoinContext:
    master: Any
    back: Any
    gameplay: Any

    def indexes(self) -> tuple[dict, dict]:
        def located(diagnostic: codec.Diagnostic, context: str, pointer: str) -> None:
            location = {"context": "task_join." + context, "json_pointer": pointer}
            raise codec.CodecError(codec.Diagnostic(
                diagnostic.reason_code, diagnostic.stage, diagnostic.entity_id,
                dict(location, value=diagnostic.expected), dict(location, value=diagnostic.actual),
                diagnostic.resume_ref))

        def checked(function, value: Any, context: str, pointer: str):
            try:
                return function(value)
            except codec.CodecError as error:
                located(error.diagnostic, context, pointer)

        def invalid(code: codec.ReasonCode, context: str, pointer: str,
                    expected: Any, actual: Any) -> None:
            located(codec.Diagnostic(code, codec.Stage.BUNDLE, expected=expected, actual=actual),
                    context, pointer)

        values = []
        for name, value in (("master", self.master), ("back", self.back), ("gameplay", self.gameplay)):
            if type(value) in (bytes, str):
                value = checked(codec.strict_json_loads, value, name, "/task_join/" + name)
            checked(codec.validate_json_value, value, name, "/task_join/" + name)
            values.append(value)
        master, back, gameplay = values
        if type(master) is not dict or type(master.get("master")) is not dict or type(master["master"].get("tasks")) is not list:
            pointer = "/task_join/master"
            if type(master) is dict:
                pointer += "/master"
                if type(master.get("master")) is dict:
                    pointer += "/tasks"
            invalid(codec.ReasonCode.INVALID_TYPE, "master", pointer,
                    "master.tasks array", "invalid Taskmaster shape")
        tasks = {}
        for row_index, row in enumerate(master["master"]["tasks"]):
            pointer = f"/task_join/master/master/tasks/{row_index}"
            if type(row) is not dict:
                invalid(codec.ReasonCode.INVALID_TYPE, "master", pointer,
                        "master Task object", type(row).__name__)
            task_id = checked(codec.validate_task_id, row.get("id"), "master", pointer + "/id")
            if task_id in tasks:
                invalid(codec.ReasonCode.MAPPING_MISMATCH, "master", pointer + "/id",
                        "unique master Task IDs", task_id)
            tasks[task_id] = row
        views = {}
        for name, rows in (("back", back), ("gameplay", gameplay)):
            if type(rows) is not list:
                invalid(codec.ReasonCode.INVALID_TYPE, name, "/task_join/" + name,
                        "business-view array", name)
            index = {}
            task_seen = set()
            for row_index, row in enumerate(rows):
                pointer = f"/task_join/{name}/{row_index}"
                if type(row) is not dict:
                    invalid(codec.ReasonCode.INVALID_TYPE, name, pointer,
                            "business Task object", type(row).__name__)
                business_id = checked(codec.validate_business_id, row.get("id"), name, pointer + "/id")
                task_id = checked(codec.validate_task_id, row.get("taskmaster_id"), name, pointer + "/taskmaster_id")
                if business_id in index or task_id in task_seen or task_id not in tasks:
                    invalid(codec.ReasonCode.MAPPING_MISMATCH, name, pointer,
                            "unique view/master join", [name, business_id, task_id])
                index[business_id] = task_id
                task_seen.add(task_id)
            views[name] = index
        return tasks, views


class _Bytes:
    def __init__(self, records: Mapping[str, bytes], root: Path | None):
        if not isinstance(records, Mapping):
            _fail(codec.ReasonCode.INVALID_TYPE, expected="path to original bytes mapping", actual=type(records).__name__)
        self.root = Path(root) if root is not None else None
        if self.root is not None and not self.root.is_dir():
            _fail(codec.ReasonCode.PATH_UNPROVABLE, expected="repository directory", actual="invalid root")
        self.candidates = {}
        self.original_paths = {}
        self.observed = {}
        self.aliases = {}
        self.addresses = {}
        self._contained_cache = {}
        self._lookup_cache = {}
        self._step_cache = {}
        self._root_resolved = None
        for path, data in records.items():
            key = self.lookup(path)
            if type(data) is not bytes:
                _fail(codec.ReasonCode.INVALID_TYPE, path=path, expected="original bytes", actual=type(data).__name__)
            if key in self.candidates:
                _fail(codec.ReasonCode.CONFLICT, path=path, expected="one candidate per path", actual=key)
            self._contained(path)
            self.candidates[key] = data
            self.original_paths[key] = path

    def _contained(self, path: str, *, _bypass_cache: bool = False) -> Path | None:
        if self.root is None:
            return None
        if not _bypass_cache and path in self._contained_cache:
            return self._contained_cache[path]
        try:
            if not _bypass_cache and self._root_resolved is not None:
                base, base_spellings = self._root_resolved
            else:
                base = self.root.resolve(strict=True)
                base_spellings = [base]
                spelling = str(base)
                alternate = None
                if base.drive:
                    if spelling.upper().startswith("\\\\?\\UNC\\"):
                        alternate = Path("\\\\" + spelling[8:])
                    elif spelling.startswith("\\\\?\\") and len(base.drive) == 6 and base.drive[-1] == ":":
                        alternate = Path(spelling[4:])
                    elif base.drive.startswith("\\\\") and not spelling.startswith("\\\\?\\"):
                        alternate = Path("\\\\?\\UNC\\" + spelling[2:])
                    elif len(base.drive) == 2 and base.drive[-1] == ":":
                        alternate = Path("\\\\?\\" + spelling)
                # Only the fully existing repository root gets another comparison
                # spelling, proven by object identity. Never rewrite a missing tail.
                if alternate is not None:
                    if not alternate.samefile(base):
                        _fail(codec.ReasonCode.PATH_UNPROVABLE, path=path, stage=codec.Stage.PATH,
                              expected="equivalent existing root spelling", actual=str(alternate))
                    base_spellings.append(alternate.resolve(strict=True))
                self._root_resolved = (base, base_spellings)
            active_links = set()
            steps = 0

            def link_kind(info) -> bool:
                tag = getattr(info, "st_reparse_tag", 0)
                attributes = getattr(info, "st_file_attributes", 0)
                known = tag in (getattr(stat, "IO_REPARSE_TAG_SYMLINK", -1),
                                getattr(stat, "IO_REPARSE_TAG_MOUNT_POINT", -2))
                if (tag or attributes & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)) and not known:
                    _fail(codec.ReasonCode.PATH_UNPROVABLE, path=path, stage=codec.Stage.PATH,
                          expected="supported symlink or junction tag", actual={"tag": tag, "attributes": attributes})
                return stat.S_ISLNK(info.st_mode) or known

            def walk(current: Path, parts: tuple[str, ...]) -> Path:
                nonlocal steps
                for part in parts:
                    steps += 1
                    if steps > 4096:
                        _fail(codec.ReasonCode.PATH_UNPROVABLE, path=path, stage=codec.Stage.PATH,
                              expected="at most 4096 path steps", actual="step limit exceeded")
                    if part in ("", "."):
                        continue
                    if part == "..":
                        current = current.parent
                    else:
                        if not _bypass_cache:
                            cached_step = self._step_cache.get((current, part))
                            if cached_step is not None:
                                current = cached_step
                                continue
                        try:
                            parent_info = current.lstat()
                        except FileNotFoundError:
                            parent_info = None
                        if parent_info is not None:
                            link_kind(parent_info)
                            if not stat.S_ISDIR(parent_info.st_mode):
                                _fail(codec.ReasonCode.PATH_UNPROVABLE, path=path, stage=codec.Stage.PATH,
                                      expected="directory prefix", actual=str(current))
                        candidate = current / part
                        try:
                            info = candidate.lstat()
                        except FileNotFoundError:
                            current = candidate
                            continue
                        if link_kind(info):
                            if candidate in active_links or len(active_links) >= 64:
                                _fail(codec.ReasonCode.PATH_UNPROVABLE, path=path, stage=codec.Stage.PATH,
                                      expected="acyclic link expansion within 64 active links", actual=str(candidate))
                            active_links.add(candidate)
                            try:
                                raw_target = os.readlink(candidate)
                                if raw_target.startswith("\\\\?\\"):
                                    try:
                                        if "/" in raw_target:
                                            raise ValueError("namespace-dependent separator")
                                        native = PureWindowsPath(raw_target)
                                        tail = raw_target[len(native.anchor):]
                                        for component in tail.split("\\"):
                                            if component:
                                                if component in (".", ".."):
                                                    raise ValueError("namespace-dependent component")
                                                codec.validate_reference_path(component)
                                    except (codec.CodecError, ValueError):
                                        _fail(codec.ReasonCode.PATH_UNPROVABLE, path=path, stage=codec.Stage.PATH,
                                              expected="portable extended link suffix", actual=raw_target)
                                target = Path(raw_target)
                                if target.anchor:
                                    if not target.is_absolute():
                                        if target.drive:
                                            _fail(codec.ReasonCode.PATH_UNPROVABLE, path=path, stage=codec.Stage.PATH,
                                                  expected="absolute or relative link target", actual=str(target))
                                        target = candidate.parent / target
                                    current = walk(Path(target.anchor), target.parts[1:])
                                else:
                                    current = walk(candidate.parent, target.parts)
                            finally:
                                active_links.remove(candidate)
                        else:
                            resolved_child = candidate.resolve(strict=True)
                            if not _bypass_cache:
                                self._step_cache[(current, part)] = resolved_child
                            current = resolved_child
                return current

            current = base
            for part in path.split("/"):
                current = walk(current, (part,))
                # Native Path equality retains Windows case rules without
                # enumerating every ancestor of a long missing suffix.
                matched = next((spelling for spelling in base_spellings
                                if len(current.parts) >= len(spelling.parts)
                                and Path(*current.parts[:len(spelling.parts)]) == spelling), None)
                if matched is None:
                    _fail(codec.ReasonCode.UNSAFE_PATH, path=path, stage=codec.Stage.PATH,
                          expected="root-contained public segment target", actual=str(current))
            result = base / current.relative_to(matched)
            self._contained_cache[path] = result
            return result
        except codec.CodecError:
            raise
        except (OSError, RuntimeError, ValueError, RecursionError) as error:
            _fail(codec.ReasonCode.PATH_UNPROVABLE, path=path, stage=codec.Stage.PATH,
                  expected="provable candidate path", actual=type(error).__name__)

    def read(self, path: str) -> bytes:
        key = self.lookup(path)
        self._contained(path)
        if key in self.candidates:
            return self.candidates[key]
        if key in self.observed:
            return self.observed[key]
        if self.root is None:
            _fail(codec.ReasonCode.UNRESOLVED_REFERENCE, path=path, expected="required original bytes", actual="missing candidate and root")
        data = codec.read_reference_bytes(self.root, path)
        self.observed[key] = data
        return data

    def lookup(self, path: str, *, _bypass_cache: bool = False) -> str:
        if not _bypass_cache and path in self._lookup_cache:
            return self._lookup_cache[path]
        original = _path(path)
        key = original
        resolved = self._contained(path, _bypass_cache=_bypass_cache)
        if resolved is not None:
            base = self._root_resolved[0] if self._root_resolved is not None else self.root.resolve(strict=True)
            key = resolved.relative_to(base).as_posix()
        # Path equality follows the native host's path comparison rules, even
        # when the candidate file does not exist. Keep the first spelling as the
        # address; entity IDs, managed logical paths and bytes retain their case.
        key = self.addresses.setdefault(Path(key), key)
        if key != original:
            self.aliases[path] = key
        self._lookup_cache[path] = key
        return key

    def stable(self) -> None:
        self._contained_cache.clear()
        self._lookup_cache.clear()
        self._step_cache.clear()
        self._root_resolved = None
        for spelling, key in list(self.aliases.items()):
            if self.lookup(spelling, _bypass_cache=True) != key:
                _fail(codec.ReasonCode.FILE_CHANGED, path=spelling, expected=key, actual="lookup target changed")
        for path, data in self.observed.items():
            if codec.read_reference_bytes(self.root, path) != data:
                _fail(codec.ReasonCode.FILE_CHANGED, path=path, expected="same observed original bytes", actual="changed bytes")

    def contracts(self) -> dict[str, bytes]:
        prefix = "Game.Core/Contracts/"
        physical_directory = Path(self.lookup(prefix.rstrip("/")))
        names = set()
        for address, original in self.original_paths.items():
            logical = _path(original)
            if logical.startswith(prefix) and logical.endswith(".cs"):
                names.add(logical)
            elif Path(address).is_relative_to(physical_directory) and address.endswith(".cs"):
                names.add(prefix + Path(address).relative_to(physical_directory).as_posix())
        if self.root is not None:
            directory = self.root / "Game.Core/Contracts"
            if directory.exists() or directory.is_symlink():
                seen = set()
                pending = ["Game.Core/Contracts"]
                while pending:
                    current = pending.pop()
                    actual = codec.resolve_reference_path(self.root, current)
                    if actual in seen:
                        continue
                    seen.add(actual)
                    for child in sorted(actual.iterdir()):
                        logical = current + "/" + child.name
                        target = codec.resolve_reference_path(self.root, logical)
                        if target.is_dir():
                            pending.append(logical)
                        elif child.suffix == ".cs":
                            names.add(logical)
        return {name: self.read(name) for name in sorted(names)}


def _walk(value: Any):
    if type(value) is dict:
        yield value
        for child in value.values():
            yield from _walk(child)
    elif type(value) is list:
        for child in value:
            yield from _walk(child)


class _Bundle:
    def __init__(self, records, root, catalog_path, baseline, task_join):
        self.bytes = _Bytes(records, root)
        self.catalog_path = self.bytes.lookup(catalog_path)
        self.records = {}
        self.references = {}
        self.baseline = baseline
        self.task_join = task_join
        self.owners = {}
        self.definitions = {}
        self.historical_targets_not_revalidated = []
        self.active = set()
        self.current_receipts = set()

    def load(self, path: str) -> dict:
        key = self.bytes.lookup(path)
        if key in self.records:
            return self.records[key]
        data = self.bytes.read(path)
        value = codec.strict_json_loads(data)
        preliminary = validate_record(value)
        if not preliminary.ok:
            raise codec.CodecError(preliminary.diagnostic)
        managed_path = _managed_path(value)
        # Physical addresses own the byte cache; logical managed paths own the
        # record contract, including when their parent is an internal junction.
        if self.bytes.lookup(managed_path) != key:
            _fail(codec.ReasonCode.INVALID_REFERENCE, path=path, expected=managed_path, actual="lookup does not address managed record")
        result = validate_record(data, path=managed_path)
        if not result.ok:
            raise codec.CodecError(result.diagnostic)
        self.records[key] = value
        return value

    def reference(self, value: dict) -> dict:
        ref = codec.TypedReference.from_value(value)
        target = self.load(ref.path)
        schema, entity_id, revision = codec._record_identity(target)
        for actual, expected, code in ((schema, ref.schema_version, codec.ReasonCode.SCHEMA_MISMATCH),
                                      (entity_id, ref.entity_id, codec.ReasonCode.UNKNOWN_ENTITY),
                                      (revision, ref.revision, codec.ReasonCode.REVISION_MISMATCH)):
            if actual != expected:
                _fail(code, path=ref.path, expected=expected, actual=actual, entity_id=entity_id)
        data = self.bytes.read(ref.path)
        digest = codec.raw_digest(data) if ref.verification_mode == "raw" else codec.canonical_digest(target)
        if digest != ref.digest:
            _fail(codec.ReasonCode.DIGEST_MISMATCH, path=ref.path, expected=ref.digest, actual=digest, entity_id=entity_id)
        self.references[_key(value)] = target
        return target

    def expand(self) -> None:
        expanded = set()
        while set(self.records) - expanded:
            for path in sorted(set(self.records) - expanded):
                value = self.records[path]
                expanded.add(path)
                for child in _walk(value):
                    if set(child) == {"path", "schema_version", "entity_id", "revision", "digest", "verification_mode", "codec_version"}:
                        self.reference(child)
                if value['schema_version'] == 'newrouge.b-route-commit.v1':
                    for pin in value['authority']:
                        name = _path(pin['path'])
                        if (not name.casefold().startswith((BASE + 'commits/').casefold())
                                or pin['after_digest'] is None):
                            continue
                        if pin['before_digest'] != pin['after_digest']:
                            _fail(codec.ReasonCode.CONFLICT, path=name,
                                  expected='unchanged original receipt authority', actual='different images')
                        data = self.bytes.read(name)
                        if codec.raw_digest(data) != pin['after_digest']:
                            _fail(codec.ReasonCode.DIGEST_MISMATCH, path=name,
                                  expected=pin['after_digest'], actual=codec.raw_digest(data))
                        receipt = self.load(name)
                        if receipt['schema_version'] != 'newrouge.b-route-commit.v1':
                            _fail(codec.ReasonCode.SCHEMA_MISMATCH, path=name,
                                  expected='original formal receipt', actual=receipt['schema_version'])

    def external(self, paths: set[str]) -> None:
        from _b_route_record_owners import resolve_owned_ref
        for path in sorted(paths):
            value = self.load(path)
            for child in _walk(value):
                if set(child) == {"owner", "ref", "files"}:
                    resolve_owned_ref(child, read_bytes=self.bytes.read, contract_sources=self.bytes.contracts,
                                      path_key=self.bytes.lookup)
            if value["schema_version"].endswith("plan.v1"):
                self.source(value, path)
                self.evidence(value, path)

    def refset(self, refs: list, path: str, pointer: str) -> dict:
        result = _unique(refs, path=path, pointer=pointer, key=_key)
        _unique(refs, path=path, pointer=pointer, key=lambda row: self.bytes.lookup(row["path"]))
        return result

    def definition_map(self, rows: list, path: str) -> dict:
        result = _unique(rows, path=path, pointer="/definition_owners", key=lambda row: (row["kind"], row["definition_id"]), code=codec.ReasonCode.DUPLICATE_OWNER)
        for (kind, definition_id), row in result.items():
            plan = self.reference(row["plan_ref"])
            definitions = plan["definitions"][{"flow": "flows", "command": "commands", "state": "states"}[kind]]
            if not any(definition["id"] == definition_id for definition in definitions):
                _fail(codec.ReasonCode.UNRESOLVED_REFERENCE, path=path, expected="owner plan declares definition", actual=[kind, definition_id])
        return result

    def closure(self, plan_refs: list, binding_refs: list, owners: dict, path: str) -> dict:
        seeds = list(plan_refs)
        seeds.extend(self.reference(ref)["plan_ref"] for ref in binding_refs)
        fields = {"kind", "definition_id", "owner_plan_id", "owner_revision"}
        pending = []
        for plan_ref in seeds:
            pending.extend(use for use in _walk(self.reference(plan_ref)) if set(use) == fields)
        visited = set()
        resolved = {}
        while pending:
            use = pending.pop()
            key = use["kind"], use["definition_id"]
            if key not in owners:
                _fail(codec.ReasonCode.UNRESOLVED_REFERENCE, path=path, expected="explicit definition owner", actual=list(key))
            owner = owners[key]
            ref = owner["plan_ref"]
            if ref["entity_id"] != use["owner_plan_id"] or ref["revision"] != use["owner_revision"]:
                _fail(codec.ReasonCode.REVISION_MISMATCH, path=path, expected=[use["owner_plan_id"], use["owner_revision"]], actual=[ref["entity_id"], ref["revision"]])
            resolved[key] = owner
            identity = key, _key(ref)
            if identity in visited:
                continue
            visited.add(identity)
            plan = self.reference(ref)
            plural = {"flow": "flows", "command": "commands", "state": "states"}[key[0]]
            definition = next((row for row in plan["definitions"][plural] if row["id"] == key[1]), None)
            if definition is None:
                _fail(codec.ReasonCode.UNRESOLVED_REFERENCE, path=path, expected="declared owner definition", actual=list(key))
            pending.extend(child for child in _walk(definition) if set(child) == fields)
            pending.extend(plan["logical_references"])
        return resolved

    def relationships(self, catalog: dict) -> None:
        path = self.catalog_path
        heads = _unique(catalog["scope_heads"], path=path, pointer="/scope_heads", key=lambda row: row["scope_id"])
        owners = self.definition_map(catalog["definition_owners"], path)
        current_plans, current_bindings = {}, {}
        active = {self.bytes.lookup(catalog["policy_ref"]["path"]), self.bytes.lookup(catalog["origins_ref"]["path"])}
        for head in heads.values():
            plans = self.refset(head["plan_refs"], path, "/scope_heads/plan_refs")
            bindings = self.refset(head["binding_refs"], path, "/scope_heads/binding_refs")
            receipt = self.reference(head["receipt_ref"])
            self.current_receipts.add(self.bytes.lookup(head["receipt_ref"]["path"]))
            receipt_plans = self.refset(receipt["plan_refs"], head["receipt_ref"]["path"], "/plan_refs")
            receipt_bindings = self.refset(receipt["binding_refs"], head["receipt_ref"]["path"], "/binding_refs")
            if head["scope_id"] not in receipt["scopes"] or head["scope_id"] not in receipt["result"]["scope_ids"]:
                _fail(codec.ReasonCode.MAPPING_MISMATCH, path=path, expected="scope in receipt scopes/result", actual=head["scope_id"])
            if not set(plans) <= set(receipt_plans) or not set(bindings) <= set(receipt_bindings):
                _fail(codec.ReasonCode.MAPPING_MISMATCH, path=path, expected="head selections belong to its receipt", actual=head["scope_id"])
            current_plans.update(plans)
            current_bindings.update(bindings)
            for binding_ref in bindings.values():
                binding = self.reference(binding_ref)
                current_plans[_key(binding["plan_ref"])] = binding["plan_ref"]
            related = self.closure(list(plans.values()), list(bindings.values()), owners, path)
            frozen = self.definition_map(receipt["resolved_definitions"], head["receipt_ref"]["path"])
            for key, owner in related.items():
                if key not in frozen or owner != frozen[key]:
                    _fail(codec.ReasonCode.MAPPING_MISMATCH, path=path, expected="current relevant owner matches frozen receipt", actual=list(key))
            active.update(self.bytes.lookup(row["plan_ref"]["path"]) for row in related.values())
        active.update(self.bytes.lookup(ref["path"]) for ref in current_plans.values())
        active.update(self.bytes.lookup(ref["path"]) for ref in current_bindings.values())
        self.active = active | {self.catalog_path} | self.current_receipts
        expected_owners = {}
        for plan_ref in current_plans.values():
            plan = self.reference(plan_ref)
            for kind, plural in (("flow", "flows"), ("command", "commands"), ("state", "states")):
                for definition in plan["definitions"][plural]:
                    key = kind, definition["id"]
                    owner = {"kind": kind, "definition_id": definition["id"], "plan_ref": plan_ref}
                    if key in expected_owners and expected_owners[key] != owner:
                        _fail(codec.ReasonCode.DUPLICATE_OWNER, path=path, expected="one current definition owner", actual=list(key))
                    expected_owners[key] = owner
        if owners != expected_owners:
            _fail(codec.ReasonCode.MAPPING_MISMATCH, path=path, pointer="/definition_owners", expected="exact current plan definition domain and references", actual="owner mismatch")
        for record_path, value in list(self.records.items()):
            if value["schema_version"].endswith("commit.v1"):
                frozen = self.definition_map(value["resolved_definitions"], record_path)
                actual = self.closure(value["plan_refs"], value["binding_refs"], frozen, record_path)
                if actual != frozen:
                    _fail(codec.ReasonCode.MAPPING_MISMATCH, path=record_path, pointer="/resolved_definitions", expected="exact recursive owner closure", actual="extra or missing owner")
                self.receipt(value, record_path, active)
        # Resolving frozen maps above can add historic records. Always finish the
        # immutable B-reference closure, while external source checks stay active.
        self.expand()
        self.external(active)
        for plan_ref in current_plans.values():
            self.routes(self.reference(plan_ref), plan_ref["path"], owners)
        self.tasks(catalog, current_bindings, owners)

    def routes(self, plan: dict, path: str, owners: dict) -> None:
        requirements = {row["requirement_id"]: row for row in plan["requirements"]}
        flows = {}
        for (kind, fid), owner in owners.items():
            if kind == "flow":
                owner_plan = self.reference(owner["plan_ref"])
                flows[fid] = next(row for row in owner_plan["definitions"]["flows"] if row["id"] == fid)
        pairs = set()
        for row in plan["requirement_route_memberships"]:
            rid, fid = row["requirement_id"], row["flow_id"]
            if rid not in requirements or fid not in flows or rid not in flows[fid]["requirement_ids"]:
                _fail(codec.ReasonCode.MAPPING_MISMATCH, path=path, expected="declared Requirement/Flow membership", actual=[rid, fid])
            pairs.add((rid, fid))
        for row in plan["requirement_verification"]:
            if row["disposition"] == "flow" and (row["requirement_id"], row["flow_id"]) not in pairs:
                _fail(codec.ReasonCode.MAPPING_MISMATCH, path=path, expected="Flow verification route membership", actual=row["requirement_id"])
        for row in plan["requirement_evidence"]:
            if not set(row["flow_ids"]) <= set(flows):
                _fail(codec.ReasonCode.UNRESOLVED_REFERENCE, path=path, expected="declared/catalog-resolved evidence Flow", actual=row["flow_ids"])

    def receipt(self, receipt: dict, path: str, active: set[str]) -> None:
        targets = _unique(receipt["targets"], path=path, pointer="/targets", key=lambda row: self.bytes.lookup(row["path"]))
        authority = _unique(receipt["authority"], path=path, pointer="/authority", key=lambda row: self.bytes.lookup(row["path"]))
        projection_targets = None
        result_paths = receipt["result"]["target_paths"]
        _unique(result_paths, path=path, pointer="/result/target_paths", key=self.bytes.lookup)
        for result_path in map(self.bytes.lookup, result_paths):
            if result_path in (path, self.catalog_path):
                _fail(codec.ReasonCode.DIGEST_CYCLE, path=path, expected="result excluding receipt/catalog", actual=result_path)
        if set(map(self.bytes.lookup, result_paths)) != set(targets) or set(receipt["scopes"]) != set(receipt["result"]["scope_ids"]):
            _fail(codec.ReasonCode.MAPPING_MISMATCH, path=path, expected="matching receipt result target paths/scopes", actual="different result")
        for target_path, target in targets.items():
            if target_path in (path, self.catalog_path):
                _fail(codec.ReasonCode.DIGEST_CYCLE, path=path, expected="target excluding receipt/catalog", actual=target_path)
            if target_path in authority and any(target[field] != authority[target_path][field] for field in ("before_digest", "after_digest")):
                _fail(codec.ReasonCode.MAPPING_MISMATCH, path=path, expected="same target/authority images", actual=target_path)
            if target["verification_mode"] == "task_definition_projection":
                if projection_targets is None:
                    projection_targets = {self.bytes.lookup(target) for target in (
                        ".taskmaster/tasks/tasks.json", ".taskmaster/tasks/tasks_back.json",
                        ".taskmaster/tasks/tasks_gameplay.json")}
                if (target_path not in projection_targets or target_path in self.records
                        or _managed_candidate(_path(target["path"]))
                        or any(Path(target_path) == Path(self.bytes.lookup(BASE + name))
                               for name in ("policy.v1.json", "task-origins.v1.json", "catalog.v1.json"))
                        or any(Path(target_path).is_relative_to(Path(self.bytes.lookup(BASE + name)))
                               for name in ("plans", "bindings", "commits"))):
                    _fail(codec.ReasonCode.INVALID_REFERENCE, path=path, pointer="/targets",
                          expected="Taskmaster or business-view triplet projection target",
                          actual=target["path"])
            if target["verification_mode"] == "immutable_bytes":
                if target["projection_digest"] != target["after_digest"]:
                    _fail(codec.ReasonCode.DIGEST_MISMATCH, path=path, expected=target["after_digest"], actual=target["projection_digest"])
                mutable_governance = target_path in (self.bytes.lookup(BASE + "policy.v1.json"), self.bytes.lookup(BASE + "task-origins.v1.json"))
                # An older receipt can share an unchanged head with a later
                # operation. A different receipt must actually bind the current
                # after-image before treating this target as historical.
                replaced = any(other_path != path and other_path in self.current_receipts
                    and other["schema_version"] == "newrouge.b-route-commit.v1"
                    and any(self.bytes.lookup(row["path"]) == target_path and row["after_digest"] == codec.raw_digest(self.bytes.read(target_path))
                            for row in other["targets"])
                    for other_path, other in self.records.items()) if mutable_governance else False
                if mutable_governance and replaced and codec.raw_digest(self.bytes.read(target_path)) != target["after_digest"]:
                    self.historical_targets_not_revalidated.append({"operation_id": receipt["operation_id"], "path": target["path"]})
                else:
                    digest = codec.raw_digest(self.bytes.read(target_path))
                    if digest != target["after_digest"]:
                        _fail(codec.ReasonCode.DIGEST_MISMATCH, path=target_path, expected=target["after_digest"], actual=digest)
        for authority_path, row in authority.items():
            if authority_path == path or (authority_path == self.catalog_path and row["after_digest"] is not None):
                _fail(codec.ReasonCode.DIGEST_CYCLE, path=path, expected="no receipt/catalog after-image", actual=authority_path)
        # A declared immutable target must agree with each given public identity;
        # canonical refs retain their separate canonical digest meaning.
        for ref in receipt["plan_refs"] + receipt["binding_refs"]:
            target = targets.get(self.bytes.lookup(ref["path"]))
            if target is not None:
                actual = codec.raw_digest(self.bytes.read(ref["path"]))
                if target["after_digest"] != actual:
                    _fail(codec.ReasonCode.DIGEST_MISMATCH, path=path, expected=target["after_digest"], actual=actual)

    def tasks(self, catalog: dict, current_bindings: dict, owners: dict) -> None:
        expected = {}
        task_maps = []
        for binding_ref in current_bindings.values():
            binding = self.reference(binding_ref)
            plan = self.reference(binding["plan_ref"])
            requirement_ids = {row["requirement_id"] for row in plan["requirements"]}
            flow_ids = {fid for kind, fid in owners if kind == "flow"}
            obligation_ids = {row["id"] for row in binding["obligations"]}
            mapped_ids = {row["task_id"] for row in binding["task_mappings"]}
            for obj in binding["implementation_objects"]:
                if not set(obj["responsible_task_ids"]) <= mapped_ids:
                    _fail(codec.ReasonCode.MAPPING_MISMATCH, path=binding_ref["path"], expected="mapped responsible Tasks", actual=obj["responsible_task_ids"])
            for row in binding["obligations"]:
                if not set(row["requirement_ids"]) <= requirement_ids or not set(row["flow_ids"]) <= flow_ids:
                    _fail(codec.ReasonCode.MAPPING_MISMATCH, path=binding_ref["path"], expected="known obligation Requirement/Flow", actual=row["id"])
            for row in binding["task_mappings"]:
                if (not set(row["requirement_ids"]) <= requirement_ids or not set(row["flow_ids"]) <= flow_ids
                        or not set(row["obligation_ids"]) <= obligation_ids):
                    _fail(codec.ReasonCode.MAPPING_MISMATCH, path=binding_ref["path"], expected="known Task mapping declarations", actual=row["task_id"])
                task_maps.append(row)
                task = expected.setdefault(row["task_id"], {"plan_refs": {}, "binding_refs": {}})
                task["plan_refs"][_key(binding["plan_ref"])] = binding["plan_ref"]
                task["binding_refs"][_key(binding_ref)] = binding_ref
        origins = self.reference(catalog["origins_ref"])
        for label, rows in (("origins.tasks", origins["tasks"]), ("catalog.task_index", catalog["task_index"])):
            index = _unique(rows, path=self.catalog_path, pointer="/" + label, key=lambda row: row["task_id"])
            if set(index) != set(expected):
                _fail(codec.ReasonCode.MAPPING_MISMATCH, path=self.catalog_path, expected="complete current Task domain", actual=label)
            for task_id, row in index.items():
                for field in ("plan_refs", "binding_refs"):
                    actual = self.refset(row[field], self.catalog_path, "/" + label + "/" + field)
                    if actual != expected[task_id][field]:
                        _fail(codec.ReasonCode.MAPPING_MISMATCH, path=self.catalog_path, expected="exact current binding reverse projection", actual=[label, task_id, field])
        for row in task_maps:
            _unique(row["view_refs"], path=self.catalog_path, pointer="/view_refs", key=lambda item: item["view"])
        self._task_joins(task_maps)

    def _task_joins(self, task_maps) -> None:
        if task_maps:
            if type(self.task_join) is not TaskJoinContext:
                _fail(codec.ReasonCode.UNRESOLVED_REFERENCE, expected="TaskJoinContext for nonempty mappings", actual="missing join context")
            master, views = self.task_join.indexes()
            for row in task_maps:
                if row["task_id"] not in master:
                    _fail(codec.ReasonCode.MAPPING_MISMATCH, expected="mapped master Task", actual=row["task_id"])
                for view in row["view_refs"]:
                    if views[view["view"]].get(view["business_id"]) != row["task_id"]:
                        _fail(codec.ReasonCode.MAPPING_MISMATCH, expected="exact master/view business join", actual=view)

    def source(self, plan: dict, path: str) -> None:
        source = plan["source_identity"]
        # These owner locators can select fragments; native source identities
        # themselves always come from the complete owning document.
        manifest_path = source["manifest_ref"]["ref"].partition("#")[0]
        ledger_path = source["ledger_ref"]["ref"].partition("#")[0]
        manifest = codec.strict_json_loads(self.bytes.read(manifest_path))
        ledger = codec.strict_json_loads(self.bytes.read(ledger_path))
        if type(manifest) is not dict or type(ledger) is not dict:
            _fail(codec.ReasonCode.INVALID_TYPE, path=path, expected="native source objects", actual="invalid source document")
        revision = source["source_revision"]
        digest = source["source_manifest_digest"]
        if manifest.get("source_revision") != revision or ledger.get("source_revision") != revision:
            _fail(codec.ReasonCode.REVISION_MISMATCH, path=path, expected=revision,
                  actual=[manifest.get("source_revision"), ledger.get("source_revision")])
        if manifest.get("manifest_sha256") != digest or ledger.get("source_manifest_sha256") != digest:
            _fail(codec.ReasonCode.DIGEST_MISMATCH, path=path, expected=digest,
                  actual=[manifest.get("manifest_sha256"), ledger.get("source_manifest_sha256")])
        blocks = ledger.get("blocks")
        if type(blocks) is not list or any(type(row) is not dict or type(row.get("block_id")) is not str for row in blocks):
            _fail(codec.ReasonCode.INVALID_TYPE, path=ledger_path, expected="native ledger.blocks", actual="invalid blocks")
        block_ids = _unique(blocks, path=ledger_path, pointer="/blocks", key=lambda row: row["block_id"])
        for requirement in plan["requirements"]:
            if not set(requirement["source_block_ids"]) <= set(block_ids):
                _fail(codec.ReasonCode.UNRESOLVED_REFERENCE, path=path, expected="ledger block IDs", actual=requirement["source_block_ids"])
        from _b_route_flow_graph import flow_source_predicate
        for flow in plan['definitions']['flows']:
            if 'graph' in flow:
                valid, identity, expected = flow_source_predicate(flow, block_ids)
                if not valid:
                    _fail(codec.ReasonCode.UNRESOLVED_REFERENCE, path=path,
                          expected=expected, actual={'flow_id': identity, 'source_block_ids': flow['source_block_ids']})

    def evidence(self, plan: dict, path: str) -> None:
        plan_evidence_checks(plan, path)
        for proof in plan["adoption_proof_refs"]:
            target = self.bytes.lookup(proof["ref"].partition("#")[0])
            commit_dir = self.bytes.lookup(BASE + "commits")
            if target.startswith(commit_dir + "/") or target == self.catalog_path:
                _fail(codec.ReasonCode.DIGEST_CYCLE, path=path, expected="independent planning proof", actual=target)

    def baseline_check(self) -> None:
        if self.baseline is None:
            return
        old = _Bytes(self.baseline, None)
        maximum = {}
        for path, data in old.candidates.items():
            if not path.startswith(BASE) or path.startswith(BASE + "schemas/") or not path.endswith(".json"):
                continue
            try:
                value = codec.strict_json_loads(data)
            except codec.CodecError:
                if _managed_candidate(path):
                    raise
                continue
            if not _managed_candidate(path) and (type(value) is not dict or value.get("schema_version") not in codec.SCHEMA_IDENTITY_REGISTRY):
                continue
            result = validate_record(data, path=path)
            if not result.ok:
                raise codec.CodecError(result.diagnostic)
            schema, entity, revision = codec._record_identity(value)
            maximum[(schema, entity)] = max(revision, maximum.get((schema, entity), 0))
            address = self.bytes.lookup(path)
            if address in self.records and self.bytes.read(path) != data and schema in (
                    "newrouge.b-route-plan.v1", "newrouge.b-route-binding.v1", "newrouge.b-route-commit.v1"):
                _fail(codec.ReasonCode.CONFLICT, path=path, expected="unchanged immutable baseline bytes", actual="changed bytes")
        for path, value in self.records.items():
            schema, entity, revision = codec._record_identity(value)
            previous = maximum.get((schema, entity))
            logical = _managed_path(value)
            changed = logical not in old.candidates or old.candidates[logical] != self.bytes.read(path)
            if path in self.active and previous is not None and changed and revision <= previous:
                _fail(codec.ReasonCode.REVISION_MISMATCH, path=path, expected={"greater_than": previous}, actual=revision)


def validate_bundle(records: Mapping[str, bytes], *, root: Path | None = None,
                    catalog_path: str = CATALOG_PATH, baseline: Mapping[str, bytes] | None = None,
                    task_join: TaskJoinContext | None = None) -> BundleValidation:
    try:
        bundle = _Bundle(records, root, catalog_path, baseline, task_join)
        # Validate every supplied B record before resolving the candidate closure.
        for path, data in bundle.bytes.candidates.items():
            managed = _managed_candidate(_path(bundle.bytes.original_paths[path]))
            is_record = False
            if path.endswith(".json"):
                try:
                    value = codec.strict_json_loads(data)
                    is_record = type(value) is dict and value.get("schema_version") in codec.SCHEMA_IDENTITY_REGISTRY
                except codec.CodecError:
                    if managed:
                        raise
            if managed or is_record:
                result = validate_record(data, path=bundle.bytes.original_paths[path])
                if not result.ok:
                    raise codec.CodecError(result.diagnostic)
                bundle.load(path)
        catalog = bundle.load(catalog_path)
        if catalog["schema_version"] != "newrouge.b-route-catalog.v1":
            _fail(codec.ReasonCode.SCHEMA_MISMATCH, path=catalog_path, expected="catalog", actual=catalog["schema_version"])
        bundle.expand()
        bundle.relationships(catalog)
        bundle.baseline_check()
        bundle.bytes.stable()
        return BundleValidation(True, codec.Diagnostic(codec.ReasonCode.OK, codec.Stage.BUNDLE),
                                True, True, baseline is not None,
                                historical_targets_not_revalidated=tuple(bundle.historical_targets_not_revalidated))
    except codec.CodecError as error:
        return bundle_failure(error.diagnostic)
    except (OSError, RuntimeError, ValueError, RecursionError) as error:
        return bundle_failure(codec.Diagnostic(codec.ReasonCode.INVALID_ARGUMENT, codec.Stage.BUNDLE,
            expected="readable supported candidate input", actual=type(error).__name__))


class _PublicationHistory(_Bundle):
    """Formal publication facts, without later external source or Task freshness."""
    def external(self, paths):
        # Formal identities, immutable targets and relationships are checked
        # by the unchanged bundle owner, not by current external locators.
        return

    def _task_joins(self, task_maps):
        # tasks() still validates formal mappings and reverse indexes.
        return


_PUB_HISTORY_CACHE: dict[tuple[str, str, str, str], tuple[tuple[str, str], ...]] = {}


def _publication_history(root, *, catalog_raw, receipt_ref, extra_candidates=None):
    """Validate actual formal evidence for a separately proven catalog lineage."""
    root_path = Path(root)
    valid_extra = extra_candidates is None or (
        type(extra_candidates) is dict
        and all(type(k) is str and type(v) is bytes for k, v in extra_candidates.items())
    )
    candidates = {CATALOG_PATH: catalog_raw}
    if extra_candidates:
        if isinstance(extra_candidates, Mapping):
            candidates.update(extra_candidates)
        else:
            candidates = extra_candidates
    cache_key = None
    if type(catalog_raw) is bytes and type(receipt_ref) is dict and valid_extra:
        try:
            extra_dg = codec.canonical_digest(
                {k: codec.raw_digest(v) for k, v in extra_candidates.items()}
            ) if extra_candidates else ""
            cache_key = (
                str(root_path.resolve()),
                codec.raw_digest(catalog_raw),
                codec.canonical_digest(receipt_ref),
                extra_dg,
            )
        except Exception:
            cache_key = None
    if cache_key is not None and cache_key in _PUB_HISTORY_CACHE:
        obs_digests = _PUB_HISTORY_CACHE[cache_key]
        probe = _Bytes(candidates, root_path)
        all_match = True
        try:
            for obs_path, expected_dg in obs_digests:
                if codec.raw_digest(probe.read(obs_path)) != expected_dg:
                    all_match = False
                    break
        except Exception:
            all_match = False
        if all_match:
            return
        _PUB_HISTORY_CACHE.pop(cache_key, None)
    bundle = _PublicationHistory(candidates, root_path, CATALOG_PATH, None, None)
    catalog = bundle.load(CATALOG_PATH)
    # A superseded operation must retain its own real immutable receipt and
    # target closure even when no current head selects that receipt anymore.
    bundle.reference(receipt_ref)
    bundle.expand()
    bundle.relationships(catalog)
    bundle.bytes.stable()
    if cache_key is not None and not bundle.bytes.aliases:
        if len(_PUB_HISTORY_CACHE) >= 128:
            _PUB_HISTORY_CACHE.clear()
        _PUB_HISTORY_CACHE[cache_key] = tuple(
            (obs_path, codec.raw_digest(obs_raw))
            for obs_path, obs_raw in sorted(bundle.bytes.observed.items())
        )


class _PublishedBundle(_Bundle):
    """Committed proof interpretation, separate from strict candidate admission.

    Only historical log locators sealed by an actual formal target/receipt may
    be consumed without those local logs. All formal typed references, actual
    targets and relevant non-log source/authority bytes remain mandatory.
    """
    def select(self, catalog, scope_ids):
        heads = _unique(catalog['scope_heads'], path=self.catalog_path,
                        pointer='/scope_heads', key=lambda row: row['scope_id'])
        selected = set(heads) if scope_ids is None else set(scope_ids)
        if not selected or not selected <= set(heads):
            _fail(codec.ReasonCode.UNPUBLISHED, expected='published requested scopes', actual=sorted(selected))
        owners = {(row['kind'], row['definition_id']): row for row in catalog['definition_owners']}
        while True:
            refs = [ref for key in selected for ref in heads[key]['plan_refs']]
            bindings = [ref for key in selected for ref in heads[key]['binding_refs']]
            refs += [self.reference(ref)['plan_ref'] for ref in bindings]
            related = self.closure(refs, bindings, owners, self.catalog_path)
            refs += [row['plan_ref'] for row in related.values()]
            ids = {row['entity_id'] for row in refs}
            task_rows = [row for row in catalog['task_index']
                         if ids & {ref['entity_id'] for ref in row['plan_refs']}]
            ids.update(ref['entity_id'] for row in task_rows for ref in row['plan_refs'])
            expanded = selected | {key for key, head in heads.items()
                if ids & {ref['entity_id'] for ref in head['plan_refs'] + head['binding_refs']}}
            if expanded == selected:
                break
            selected = expanded
        self.selected_scopes = sorted(selected)
        self.related_paths = {self.bytes.lookup(ref['path']) for ref in refs + bindings}
        self.related_paths.update(self.bytes.lookup(heads[key]['receipt_ref']['path']) for key in selected)
        self.related_paths.update(self.bytes.lookup(catalog[key]['path']) for key in ('policy_ref', 'origins_ref'))
        self.authority_observations = {}
        self.semantic_frame = {'heads': [heads[key] for key in sorted(selected)],
            'owners': [row for row in catalog['definition_owners'] if row['plan_ref']['entity_id'] in ids],
            'task_index': task_rows, 'policy_ref': catalog['policy_ref']}

    def external(self, paths):
        from _b_route_record_owners import resolve_owned_ref
        receipts = [(path, value) for path, value in self.records.items()
                    if value['schema_version'] == 'newrouge.b-route-commit.v1']
        for path in sorted(paths & self.related_paths):
            value = self.load(path)
            sealing = [receipt for _, receipt in receipts if any(
                self.bytes.lookup(row['path']) == path and row['verification_mode'] == 'immutable_bytes'
                and row['after_digest'] == codec.raw_digest(self.bytes.read(path))
                for row in receipt['targets'])]
            for child in _walk(value):
                if set(child) != {'owner', 'ref', 'files'}:
                    continue
                log_files = [row for row in child['files'] if _path(row['path']).startswith('logs/')]
                if not log_files:
                    resolve_owned_ref(child, read_bytes=self.bytes.read,
                                      contract_sources=self.bytes.contracts, path_key=self.bytes.lookup)
                    continue
                # The complete original locator and file set are already inside
                # the unchanged formal target. Every historical byte must also
                # be sealed in that target's receipt, never caller-attested.
                if not any(all(any(self.bytes.lookup(pin['path']) == self.bytes.lookup(row['path'])
                    and pin['after_digest'] == row['raw_digest'] for pin in receipt['authority'])
                    for row in child['files']) for receipt in sealing):
                    _fail(codec.ReasonCode.UNRESOLVED_REFERENCE, path=path,
                          expected='receipt-sealed historical locator closure', actual=child['ref'])
                for row in child['files']:
                    if not _path(row['path']).startswith('logs/'):
                        actual = codec.raw_digest(self.bytes.read(row['path']))
                        if actual != row['raw_digest']:
                            _fail(codec.ReasonCode.INPUT_STALE, path=row['path'],
                                  expected=row['raw_digest'], actual=actual)
            if value['schema_version'] == 'newrouge.b-route-plan.v1':
                source = value['source_identity']
                if not any(_path(row['path']).startswith('logs/') for key in ('manifest_ref', 'ledger_ref')
                           for row in source[key]['files']):
                    self.source(value, path)
                self.evidence(value, path)
        for path, receipt in receipts:
            if path not in self.related_paths:
                continue
            for pin in receipt['authority']:
                name = _path(pin['path'])
                if name == CATALOG_PATH or name.startswith('logs/') or pin['after_digest'] is None:
                    continue
                if any(self.bytes.lookup(row['path']) == self.bytes.lookup(name)
                       and row['verification_mode'] == 'task_definition_projection' for row in receipt['targets']):
                    # receipt() re-proves this declared existing projection;
                    # lawful Task status progress is not a raw authority edit.
                    continue
                actual = codec.raw_digest(self.bytes.read(name))
                if actual != pin['after_digest']:
                    target_key = self.bytes.lookup(name)
                    mutable_governance = target_key in (
                        self.bytes.lookup(BASE + 'policy.v1.json'),
                        self.bytes.lookup(BASE + 'task-origins.v1.json'),
                    )
                    superseded = mutable_governance and any(
                        other_path != path and other_path in self.current_receipts
                        and other['schema_version'] == 'newrouge.b-route-commit.v1'
                        and any(
                            self.bytes.lookup(other_row['path']) == target_key
                            and other_row['verification_mode'] == 'immutable_bytes'
                            and other_row['after_digest'] == actual
                            for other_row in other['targets']
                        )
                        for other_path, other in self.records.items()
                    )
                    if not superseded:
                        _fail(codec.ReasonCode.INPUT_STALE, path=name,
                              expected=pin['after_digest'], actual=actual)
                    continue
                self.authority_observations[name] = actual

    def _load_verified_op_target_payload(self, op_id, target_rel_path, expected_proj_digest):
        """Load and cryptographically verify an operation's frozen triplet after_payload if present."""
        from _b_route_commit_projection import serialized
        import _planning_apply_journal as journal
        op_rel = None
        for candidate in (journal._operation_ref(op_id), BASE + f"operations/{op_id}.json"):
            contained = self.bytes._contained(candidate)
            if self.bytes.lookup(candidate) in self.bytes.candidates or (contained is not None and contained.is_file()):
                op_rel = candidate
                break
        if op_rel is None:
            return None
        op_doc = codec.strict_json_loads(self.bytes.read(op_rel))
        if type(op_doc) is not dict:
            _fail(codec.ReasonCode.INPUT_STALE, path=op_rel,
                  expected='operation object', actual=type(op_doc).__name__)
        target_key = self.bytes.lookup(target_rel_path)
        frozen = op_doc.get('frozen')
        targets = frozen.get('targets', []) if type(frozen) is dict else []
        target = next(
            (item for item in targets
             if type(item) is dict and 'path' in item
             and self.bytes.lookup(item['path']) == target_key
             and item.get('verification_mode') == 'task_definition_projection'),
            None,
        )
        if target is None or 'after_payload' not in target:
            _fail(codec.ReasonCode.INPUT_STALE, path=target_rel_path,
                  expected='verified frozen after_payload for receipt target', actual=op_id)
        serialized_bytes = serialized(target['after_payload'])
        actual_proj = task_document_digest(target_rel_path, serialized_bytes)
        if actual_proj != expected_proj_digest:
            _fail(codec.ReasonCode.INPUT_STALE, path=target_rel_path,
                  expected=expected_proj_digest, actual=actual_proj)
        return target['after_payload']

    def _verify_superseded_task_projections(self, receipt, row, raw, *, path=None, actual=None):
        """Verify per-Task binding projections when a newer current receipt succeeded the triplet."""
        from _b_route_protection import task_definition_projection
        name = _path(row['path']).casefold()
        doc = codec.strict_json_loads(raw)
        if name == '.taskmaster/tasks/tasks.json':
            container = 'master'
            live_master = {item['id']: item for item in doc['master']['tasks']}
        elif name == '.taskmaster/tasks/tasks_back.json':
            container = 'back'
            live_view = {(item['id'], item['taskmaster_id']): item for item in doc}
        elif name == '.taskmaster/tasks/tasks_gameplay.json':
            container = 'gameplay'
            live_view = {(item['id'], item['taskmaster_id']): item for item in doc}
        else:
            _fail(codec.ReasonCode.INVALID_REFERENCE, path=row['path'],
                  expected='actual Task triplet path', actual=row['path'])
        bound_refs = [ref for ref in receipt['binding_refs']
                      if self.bytes.lookup(ref['path']) in self.active]
        if not bound_refs:
            return
        join_master = join_views = None
        if self.task_join is not None:
            join_master, join_views = self.task_join.indexes()
        target_path = self.bytes.lookup(row['path'])
        all_current_receipt_targets = [
            (other, other_row)
            for other_path, other in self.records.items()
            if other_path != path
            and other_path in self.current_receipts
            and other['schema_version'] == 'newrouge.b-route-commit.v1'
            for other_row in other['targets']
            if self.bytes.lookup(other_row['path']) == target_path
            and other_row['verification_mode'] == 'task_definition_projection'
            and other_row['codec_version'] == codec.PROJECTION_CODEC
        ]
        payload_cache = {}

        def _cached_payload(op_id, expected_digest):
            cache_key = (op_id, expected_digest)
            if cache_key not in payload_cache:
                payload_cache[cache_key] = self._load_verified_op_target_payload(op_id, row['path'], expected_digest)
            return payload_cache[cache_key]

        def _op_task_projection(payload, *, tid, key=None):
            if container == 'master':
                op_map = {item['id']: item for item in payload['master']['tasks']}
                if tid not in op_map:
                    _fail(codec.ReasonCode.MAPPING_MISMATCH, path=row['path'],
                          expected='bound master Task in verified operation after_payload', actual=tid)
                return codec.canonical_digest(task_definition_projection(op_map[tid]))
            op_map = {(item['id'], item['taskmaster_id']): item for item in payload}
            if key not in op_map:
                _fail(codec.ReasonCode.MAPPING_MISMATCH, path=row['path'],
                      expected='bound business-view Task in verified operation after_payload', actual=list(key))
            return codec.canonical_digest(task_definition_projection(op_map[key]))

        for ref in bound_refs:
            binding = self.reference(ref)
            for mapping in binding['task_mappings']:
                tid = mapping['task_id']
                other_active_binders = [
                    (other, other_row)
                    for other, other_row in all_current_receipt_targets
                    if any(
                        m['task_id'] == tid
                        for bref in other['binding_refs']
                        if self.bytes.lookup(bref['path']) in self.active
                        for m in self.reference(bref)['task_mappings']
                    )
                ]
                if container == 'master':
                    if tid not in live_master:
                        _fail(codec.ReasonCode.MAPPING_MISMATCH, path=row['path'],
                              expected='bound master Task retained after receipt succession', actual=tid)
                    live_proj = codec.canonical_digest(task_definition_projection(live_master[tid]))
                    if join_master is not None:
                        if tid not in join_master:
                            _fail(codec.ReasonCode.MAPPING_MISMATCH, path=row['path'],
                                  expected='joined master Task retained after receipt succession', actual=tid)
                        join_proj = codec.canonical_digest(task_definition_projection(join_master[tid]))
                        if live_proj != join_proj:
                            _fail(codec.ReasonCode.INPUT_STALE, path=row['path'],
                                  expected=join_proj, actual=live_proj)
                    if not other_active_binders:
                        own_payload = _cached_payload(receipt['operation_id'], row['projection_digest'])
                        if own_payload is not None:
                            own_proj = _op_task_projection(own_payload, tid=tid)
                            if live_proj != own_proj:
                                _fail(codec.ReasonCode.INPUT_STALE, path=row['path'],
                                      expected=own_proj, actual=live_proj)
                    else:
                        present_payloads = [
                            p for cand, cand_row in [(receipt, row), *other_active_binders]
                            for p in (_cached_payload(cand['operation_id'], cand_row['projection_digest']),)
                            if p is not None
                        ]
                        if present_payloads and not any(
                            live_proj == _op_task_projection(p, tid=tid) for p in present_payloads
                        ):
                            _fail(codec.ReasonCode.INPUT_STALE, path=row['path'],
                                  expected='projection matching an active binder receipt', actual=live_proj)
                else:
                    for vref in mapping['view_refs']:
                        if vref['view'] != container:
                            continue
                        key = (vref['business_id'], tid)
                        if key not in live_view:
                            _fail(codec.ReasonCode.MAPPING_MISMATCH, path=row['path'],
                                  expected='bound business-view Task retained after receipt succession', actual=list(key))
                        live_row = live_view[key]
                        if not (set(mapping['requirement_ids']) <= set(live_row.get('requirement_ids', []))):
                            _fail(codec.ReasonCode.MAPPING_MISMATCH, path=row['path'],
                                  expected=mapping['requirement_ids'], actual=live_row.get('requirement_ids', []))
                        if ref['path'] not in live_row.get('evidence_refs', []):
                            _fail(codec.ReasonCode.MAPPING_MISMATCH, path=row['path'],
                                  expected=ref['path'], actual=live_row.get('evidence_refs', []))
                        if binding['plan_ref']['path'] not in live_row.get('source_refs', []):
                            _fail(codec.ReasonCode.MAPPING_MISMATCH, path=row['path'],
                                  expected=binding['plan_ref']['path'], actual=live_row.get('source_refs', []))
                        live_proj = codec.canonical_digest(task_definition_projection(live_row))
                        if join_views is not None:
                            if join_views[container].get(vref['business_id']) != tid:
                                _fail(codec.ReasonCode.MAPPING_MISMATCH, path=row['path'],
                                      expected='joined business-view Task retained after receipt succession', actual=vref)
                            join_rows = self.task_join.back if container == 'back' else self.task_join.gameplay
                            matched = next((item for item in join_rows
                                            if item['id'] == vref['business_id'] and item['taskmaster_id'] == tid), None)
                            if matched is None:
                                _fail(codec.ReasonCode.MAPPING_MISMATCH, path=row['path'],
                                      expected='exact business-view row in TaskJoinContext', actual=vref)
                            join_proj = codec.canonical_digest(task_definition_projection(matched))
                            if live_proj != join_proj:
                                _fail(codec.ReasonCode.INPUT_STALE, path=row['path'],
                                      expected=join_proj, actual=live_proj)
                        if not other_active_binders:
                            own_payload = _cached_payload(receipt['operation_id'], row['projection_digest'])
                            if own_payload is not None:
                                own_proj = _op_task_projection(own_payload, tid=tid, key=key)
                                if live_proj != own_proj:
                                    _fail(codec.ReasonCode.INPUT_STALE, path=row['path'],
                                          expected=own_proj, actual=live_proj)
                        else:
                            present_payloads = [
                                p for cand, cand_row in [(receipt, row), *other_active_binders]
                                for p in (_cached_payload(cand['operation_id'], cand_row['projection_digest']),)
                                if p is not None
                            ]
                            if present_payloads and not any(
                                live_proj == _op_task_projection(p, tid=tid, key=key) for p in present_payloads
                            ):
                                _fail(codec.ReasonCode.INPUT_STALE, path=row['path'],
                                      expected='projection matching an active binder receipt', actual=live_proj)

    def receipt(self, receipt, path, active):
        super().receipt(receipt, path, active)
        for row in receipt['targets']:
            if row['verification_mode'] != 'task_definition_projection':
                continue
            if row['codec_version'] != codec.PROJECTION_CODEC:
                _fail(codec.ReasonCode.UNKNOWN_CODEC_VERSION, path=row['path'],
                      expected=codec.PROJECTION_CODEC, actual=row['codec_version'])
            raw = self.bytes.read(row['path'])
            actual = task_document_digest(row['path'], raw)
            if actual == row['projection_digest']:
                continue
            target_path = self.bytes.lookup(row['path'])
            replaced = any(
                other_path != path
                and other_path in self.current_receipts
                and other['schema_version'] == 'newrouge.b-route-commit.v1'
                and any(
                    self.bytes.lookup(other_row['path']) == target_path
                    and other_row['verification_mode'] == 'task_definition_projection'
                    and other_row['codec_version'] == codec.PROJECTION_CODEC
                    and other_row['projection_digest'] == actual
                    for other_row in other['targets']
                )
                for other_path, other in self.records.items()
            )
            if not replaced:
                _fail(codec.ReasonCode.INPUT_STALE, path=row['path'], expected=row['projection_digest'], actual=actual)
            self._verify_superseded_task_projections(receipt, row, raw, path=path, actual=actual)
            self.historical_targets_not_revalidated.append({"operation_id": receipt["operation_id"], "path": row["path"]})

    def protection_scopes(self):
        """Canonical selected business resources; catalog labels stay public.

        Shared catalog/origins/policy/receipt containers are not whole-file
        pending claims for every Task. Their full byte/reference validation is
        unchanged; protection follows the actual selected semantic closure.
        """
        from _b_route_operation_scope import resource_scopes
        plans = [value for path, value in self.records.items()
                 if path in self.related_paths and value['schema_version'] == 'newrouge.b-route-plan.v1']
        bindings = [value for path, value in self.records.items()
                    if path in self.related_paths and value['schema_version'] == 'newrouge.b-route-binding.v1']
        scopes = resource_scopes(
            target_paths=[_managed_path(value) for value in [*plans, *bindings]],
            plan_ids={value['plan_id'] for value in plans + bindings},
            requirement_ids={row['requirement_id'] for value in plans for row in value['requirements']},
            flow_ids={row['id'] for value in plans for row in value['definitions']['flows']},
            command_ids={row['id'] for value in plans for row in value['definitions']['commands']},
            state_ids={row['id'] for value in plans for row in value['definitions']['states']},
            task_ids={row['task_id'] for row in self.semantic_frame['task_index']}
                | {row['task_id'] for value in bindings for row in value['task_mappings']})
        return sorted(set(self.selected_scopes) | set(scopes))



def task_document_digest(path, raw):
    """Existing Task projection applied only to the three actual Task containers.

    No arbitrary nested status is ignored; root metadata, row order, definition
    fields and direct subtask fields retain their original owner semantics.
    """
    cache_key = None
    if type(path) is str and type(raw) is bytes:
        cache_key = (_path(path).casefold(), codec.raw_digest(raw))
        if cache_key in _TASK_DOC_DIGEST_CACHE:
            return _TASK_DOC_DIGEST_CACHE[cache_key]
    from copy import deepcopy
    from _b_route_protection import task_definition_projection
    value = deepcopy(codec.strict_json_loads(raw))
    name = _path(path).casefold()
    if name == '.taskmaster/tasks/tasks.json':
        if type(value) is not dict or type(value.get('master')) is not dict or type(value['master'].get('tasks')) is not list:
            _fail(codec.ReasonCode.INVALID_TYPE, path=path, expected='original master task container', actual='invalid container')
        value['master']['tasks'] = [task_definition_projection(row) for row in value['master']['tasks']]
    elif name in ('.taskmaster/tasks/tasks_back.json', '.taskmaster/tasks/tasks_gameplay.json'):
        if type(value) is not list:
            _fail(codec.ReasonCode.INVALID_TYPE, path=path, expected='original business Task array', actual='invalid container')
        value = [task_definition_projection(row) for row in value]
    else:
        _fail(codec.ReasonCode.INVALID_REFERENCE, path=path, expected='actual Task triplet path', actual=path)
    res = codec.canonical_digest(value)
    if cache_key is not None:
        if len(_TASK_DOC_DIGEST_CACHE) >= 128:
            _TASK_DOC_DIGEST_CACHE.clear()
        _TASK_DOC_DIGEST_CACHE[cache_key] = res
    return res


def validate_compensation_sources(frozen, *, candidates, root, task_join, verify_tasks=True):
    """Re-prove the selected existing semantics through typed formal sources.

    This supplements normal six-schema bundle validation. It never disables
    source/evidence checks or treats a caller's desired payload as authority.
    """
    from copy import deepcopy
    from _b_route_adoption_review import SHARED
    if root is None:
        _fail(codec.ReasonCode.UNRESOLVED_REFERENCE, expected='actual compensation source repository', actual=None)
    material = frozen['compensation']
    source_bundle = _Bundle({}, root, CATALOG_PATH, None, task_join)
    source = source_bundle.reference(material['source_plan_ref'])
    plans = [row['after_payload'] for row in frozen['targets'] if row['schema_version'] == codec.PLAN_SCHEMA]
    if len(plans) != 1:
        _fail(codec.ReasonCode.MAPPING_MISMATCH, expected='one existing-semantics plan revision', actual=len(plans))
    plan = plans[0]
    normalized = deepcopy(source)
    for child in _walk(normalized):
        if child.get('owner_plan_id') == plan['plan_id'] and 'owner_revision' in child:
            child['owner_revision'] = plan['revision']
    if (plan['plan_id'] != source['plan_id']
            or any(plan[field] != normalized[field] for field in SHARED)
            or plan['adoption_proof_refs'] != source['adoption_proof_refs']
            or plan.get('native_candidate_ref') != source.get('native_candidate_ref')):
        _fail(codec.ReasonCode.SEMANTIC_ERROR, expected='exact existing formal semantics with new revision references',
              actual=material['source_plan_ref']['path'])
    source_ref = material['source_binding_ref']
    bindings = [row['after_payload'] for row in frozen['targets']
                if row['schema_version'] == 'newrouge.b-route-binding.v1']
    if bool(bindings) != (source_ref is not None) or len(bindings) > 1:
        _fail(codec.ReasonCode.MAPPING_MISMATCH, expected='exact existing binding source', actual=source_ref)
    if bindings:
        binding_source = source_bundle.reference(source_ref)
        actual = bindings[0]
        if any(actual[field] != binding_source[field] for field in binding_source
               if field not in ('binding_revision', 'plan_ref')):
            _fail(codec.ReasonCode.SEMANTIC_ERROR, expected='preserved selected formal binding meaning', actual=source_ref['path'])
    for field in ('retained_plan_refs', 'retained_binding_refs'):
        for ref in material[field]:
            source_bundle.reference(ref)
    pins = {row['path']: row['raw_digest'] for row in frozen['authority_refs']}
    for ref in [material['source_plan_ref'], *([source_ref] if source_ref is not None else [])]:
        if pins.get(ref['path']) != codec.raw_digest(source_bundle.bytes.read(ref['path'])):
            _fail(codec.ReasonCode.DIGEST_MISMATCH, expected='reviewed exact semantic source byte pin', actual=ref['path'])
    if verify_tasks:
        for name, digest in material['task_document_digests'].items():
            if task_document_digest(name, source_bundle.bytes.read(name)) != digest:
                _fail(codec.ReasonCode.INPUT_STALE, expected=digest, actual=name)
    source_bundle.bytes.stable()


def published_bundle(root, *, catalog_raw=None, scope_ids=None, task_join=None, _protection=False, extra_candidates=None):
    """Validate committed records without treating local producer logs as authority.

    Caller owns protection/pending and catalog-before/after checks. This API
    grants no runtime/readiness or default-route activation. Candidate callers
    continue to use validate_bundle with its unchanged strict external checks.
    """
    candidates = {} if catalog_raw is None else {CATALOG_PATH: catalog_raw}
    if extra_candidates:
        for path, raw in extra_candidates.items():
            if path not in candidates:
                candidates[path] = raw
    bundle = _PublishedBundle(candidates, Path(root), CATALOG_PATH, None, task_join)
    catalog = bundle.load(CATALOG_PATH)
    bundle.select(catalog, scope_ids)
    bundle.expand()
    bundle.relationships(catalog)
    bundle.bytes.stable()
    origins = bundle.reference(catalog['origins_ref'])
    tasks = {row['task_id'] for row in bundle.semantic_frame['task_index']}
    bundle.semantic_frame['origins'] = [row for row in origins['tasks'] if row['task_id'] in tasks]
    bundle.semantic_frame['authority'] = bundle.authority_observations
    from _b_route_schema_resources import resources, FORMAL
    bundle.semantic_frame['rules'] = {'reader': 'newrouge.b-route-published-reader.v1',
        'codec': codec.CODEC_VERSION, 'schemas': {name: codec.raw_digest(data) for name, data in resources() if name in FORMAL}}
    if tasks:
        from _b_route_protection import task_definition_projection
        master, _ = task_join.indexes()
        bundle.semantic_frame['task_definitions'] = {str(key): {
            'master': task_definition_projection(master[key]),
            'back': [task_definition_projection(row) for row in task_join.back if row['taskmaster_id'] == key],
            'gameplay': [task_definition_projection(row) for row in task_join.gameplay if row['taskmaster_id'] == key]}
            for key in sorted(tasks)}
    result = {'scope_ids': bundle.selected_scopes,
            'input_set_digest': codec.canonical_digest(bundle.semantic_frame),
            'catalog_raw_digest': codec.raw_digest(bundle.bytes.read(CATALOG_PATH)),
            'formal_paths': sorted(bundle.records),
            'historical_targets_not_revalidated': bundle.historical_targets_not_revalidated}
    if _protection:
        result['_protection_scope_ids'] = bundle.protection_scopes()
    return result
