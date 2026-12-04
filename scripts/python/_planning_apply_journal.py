"""Durable roll-forward for a reviewed multi-file planning apply."""
import base64
import copy
import hashlib
import json
import os
from pathlib import Path
import threading
from typing import Any, Callable

from _planning_skill_common import atomic_json, atomic_json_win32_paths_fit, canonical_sha, file_sha, load_json, normalized_file_sha, relative, repo_path, text_sha


def create_journal(root: Path, path: Path, targets: dict[Path, Any], authority: dict[str, Any],
                   result: dict[str, Any], *, mutable_json_keys: dict[Path, list[str]] | None = None) -> dict[str, Any]:
    entries = []
    for target, payload in targets.items():
        raw = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
        before_bytes = target.read_bytes() if target.is_file() else None
        entries.append({"path": relative(root, target),
            "before_sha256": "sha256:" + hashlib.sha256(before_bytes).hexdigest() if before_bytes is not None else None,
            "before_base64": base64.b64encode(before_bytes).decode() if before_bytes is not None else None,
            "after_sha256": text_sha(raw), "payload": payload})
        entries[-1]["mutable_json_keys_after_complete"] = (mutable_json_keys or {}).get(target, [])
    journal = {"schema_version": "newrouge.planning-apply-journal.v1", "status": "pending",
        "authority_inputs": authority, "entries": entries, "result": result}
    atomic_json(path, journal)
    return journal


def resume_journal(root: Path, path: Path, writer: Callable) -> dict[str, Any]:
    journal = load_json(path, {})
    if not isinstance(journal, dict) or journal.get("schema_version") != "newrouge.planning-apply-journal.v1":
        raise ValueError("invalid planning apply journal")
    if journal.get("status") not in ("pending", "complete"):
        raise ValueError("invalid planning journal status")
    if not isinstance(journal.get("result"), dict) or not isinstance(journal.get("authority_inputs"), dict):
        raise ValueError("invalid planning journal envelope")
    if not isinstance(journal.get("entries"), list):
        raise ValueError("invalid planning journal entries")
    entries = journal["entries"]
    identities = set()
    for row in entries:
        if not isinstance(row, dict) or not isinstance(row.get("path"), str) or not row["path"]:
            raise ValueError("invalid planning journal target")
        identity = os.path.normcase(str(repo_path(root, row["path"])))
        if identity in identities:
            raise ValueError("duplicate planning journal target")
        identities.add(identity)
        if "before_sha256" not in row or "before_base64" not in row:
            raise ValueError("missing planning journal before image")
        before, encoded = row["before_sha256"], row["before_base64"]
        if before is None:
            if encoded is not None:
                raise ValueError("invalid planning journal before image")
        else:
            if not isinstance(before, str) or not isinstance(encoded, str):
                raise ValueError("invalid planning journal before image")
            try:
                original = base64.b64decode(encoded, validate=True)
            except ValueError as error:
                raise ValueError("invalid planning journal before image") from error
            if "sha256:" + hashlib.sha256(original).hexdigest() != before:
                raise ValueError("planning journal before image identity changed")
        mutable = row.get("mutable_json_keys_after_complete", [])
        if not isinstance(mutable, list) or any(not isinstance(key, str) for key in mutable):
            raise ValueError("invalid planning journal mutable keys")
    # Validate the entire transaction before replacing any file. Subsequent user
    # changes are never treated as writes made by this transaction.
    for rel, expected in journal["authority_inputs"].items():
        if os.path.normcase(str(repo_path(root, rel))) in identities:
            continue
        target = repo_path(root, rel)
        actual = normalized_file_sha(target) if target.is_file() else None
        raw_actual = file_sha(target) if target.is_file() else None
        if actual != expected and raw_actual != expected:
            raise ValueError(f"planning recovery input drift:{rel}")
    for row in entries:
        if "payload" not in row or not isinstance(row.get("after_sha256"), str):
            raise ValueError("invalid planning journal entry payload")
        if text_sha(json.dumps(row["payload"], ensure_ascii=False, indent=2) + "\n") != row["after_sha256"]:
            raise ValueError("planning journal payload identity changed")
        target = repo_path(root, row["path"])
        actual = file_sha(target) if target.is_file() else None
        allowed = {row["after_sha256"]} if journal["status"] == "complete" else {row["before_sha256"], row["after_sha256"]}
        mutable = row.get("mutable_json_keys_after_complete", [])
        if actual not in allowed and journal["status"] == "complete" and mutable and target.is_file():
            try:
                import _b_route_codec as codec
                current = codec.strict_json_loads(target.read_bytes())
            except (OSError, ValueError, codec.CodecError):
                current = None
            if isinstance(current, dict) and isinstance(row["payload"], dict):
                expected = dict(row["payload"])
                for key in mutable:
                    current.pop(key, None)
                    expected.pop(key, None)
                if canonical_sha(current) == canonical_sha(expected):
                    continue
        if actual not in allowed:
            raise ValueError(f"planning recovery target drift:{row['path']}")
    if journal["status"] == "complete":
        return journal["result"]
    for row in entries:
        target = repo_path(root, row["path"])
        if not target.is_file() or file_sha(target) != row["after_sha256"]:
            writer(target, row["payload"])
    journal["status"] = "complete"
    atomic_json(path, journal)
    return journal["result"]


# Auxiliary operation storage is intentionally separate from v1 target replay.
# Its caller owns eligibility, semantic review, allocation and common leases.
OPERATION_SCHEMA = "newrouge.b-route-adoption-operation.v1"
ADOPTION_V2_SCHEMA = "newrouge.b-route-adoption-operation.v2"
ADOPTION_V2_REQUEST = "newrouge.b-route-adoption-request.v2"
COMPENSATION_SCHEMA = "newrouge.b-route-compensation-operation.v2"
COMPENSATION_REQUEST = "newrouge.b-route-compensation-request.v2"
TASK_COMPILATION_SCHEMA = "newrouge.b-route-task-compilation-operation.v1"
TASK_COMPILATION_REQUEST = "newrouge.b-route-task-compilation-request.v1"
CHAPTER4_BINDING_SCHEMA = "newrouge.b-route-chapter4-binding-operation.v1"
CHAPTER4_BINDING_REQUEST = "newrouge.b-route-chapter4-binding-request.v1"
STAGE5_OBLIGATIONS_SCHEMA = "newrouge.b-route-stage5-obligations-operation.v1"
STAGE5_OBLIGATIONS_REQUEST = "newrouge.b-route-stage5-obligations-request.v1"
POLICY_SWITCH_SCHEMA = "newrouge.b-route-policy-switch-operation.v1"
POLICY_SWITCH_REQUEST = "newrouge.b-route-policy-switch-request.v1"
A_REVOCATION_SCHEMA = "newrouge.b-route-a-revocation-operation.v1"
A_REVOCATION_REQUEST = "newrouge.b-route-a-revocation-request.v1"
EXTRA_OPERATION_SCHEMAS = ("policy-switch-operation", "a-revocation-operation")
PENDING_SCHEMA = "newrouge.b-route-adoption-pending.v1"
OPERATION_STORE = "logs/ci/b-route-operations"
_VALIDATED_OP_BY_DIGEST: dict[str, dict] = {}
# Guards every module-level cache in this module (thread-safe under executors).
_JOURNAL_CACHE_LOCK = threading.RLock()


def operation_validator(schema_id, directory=None):
    import _b_route_codec as codec
    import _b_route_schema_resources as schemas
    base_dir = Path(directory or schemas.DIRECTORY)
    contents = schemas.resources(base_dir, auxiliary=True)
    for extra_name in EXTRA_OPERATION_SCHEMAS:
        extra_path = base_dir / (extra_name + ".schema.json")
        if extra_path.is_file():
            try:
                contents = contents + ((extra_name, extra_path.read_bytes()),)
            except OSError as error:
                schemas.fail(codec.ReasonCode.SCHEMA_RESOURCE_ERROR, "local offline schema resources", str(error))
        elif schema_id == POLICY_SWITCH_SCHEMA and extra_name == "policy-switch-operation":
            schemas.fail(codec.ReasonCode.SCHEMA_RESOURCE_ERROR, "local offline schema resources", str(extra_path))
        elif schema_id == A_REVOCATION_SCHEMA and extra_name == "a-revocation-operation":
            schemas.fail(codec.ReasonCode.SCHEMA_RESOURCE_ERROR, "local offline schema resources", str(extra_path))
    try:
        import jsonschema  # noqa: F401
        import referencing  # noqa: F401
    except ImportError:
        schemas.fail(codec.ReasonCode.DEPENDENCY_UNAVAILABLE, "jsonschema==4.26.0 and referencing==0.37.0", "dependency unavailable")
    return schemas._validator(schema_id, contents, True)


def _operation_fail(code, expected, actual, *, operation_id=None, resume_ref=None):
    import _b_route_codec as codec
    raise codec.CodecError(codec.Diagnostic(code, codec.Stage.CONTENT,
        entity_id=operation_id, expected=expected, actual=actual, resume_ref=resume_ref))


def _operation_schema(value, definition=None, *, schema_id=None):
    import _b_route_codec as codec
    import _b_route_schema_resources as schemas
    codec.validate_json_value(value)
    if schema_id is None:
        # Frozen has no outer version: its complete request selects its owner.
        subject = value.get('request') if definition == 'Frozen' and type(value) is dict else value
        version = subject.get('schema_version') if type(subject) is dict else None
        if version in (COMPENSATION_SCHEMA, COMPENSATION_REQUEST):
            schema_id = COMPENSATION_SCHEMA
        elif version in (TASK_COMPILATION_SCHEMA, TASK_COMPILATION_REQUEST):
            schema_id = TASK_COMPILATION_SCHEMA
        elif version in (CHAPTER4_BINDING_SCHEMA, CHAPTER4_BINDING_REQUEST):
            schema_id = CHAPTER4_BINDING_SCHEMA
        elif version in (STAGE5_OBLIGATIONS_SCHEMA, STAGE5_OBLIGATIONS_REQUEST):
            schema_id = STAGE5_OBLIGATIONS_SCHEMA
        elif version in (POLICY_SWITCH_SCHEMA, POLICY_SWITCH_REQUEST):
            schema_id = POLICY_SWITCH_SCHEMA
        elif version in (A_REVOCATION_SCHEMA, A_REVOCATION_REQUEST):
            schema_id = A_REVOCATION_SCHEMA
        elif (definition == 'Target' and type(value) is dict
              and value.get('verification_mode') == 'task_definition_projection'
              and 'before_projection_digest' in value):
            schema_id = TASK_COMPILATION_SCHEMA
        elif version in (ADOPTION_V2_SCHEMA, ADOPTION_V2_REQUEST):
            schema_id = ADOPTION_V2_SCHEMA
        else:
            schema_id = OPERATION_SCHEMA  # Its strict schema rejects unknown versions.
    validator = operation_validator(schema_id)
    if definition is not None:
        validator = validator.evolve(schema={"$ref": schema_id + "#/$defs/" + definition})
    error = next(validator.iter_errors(value), None)
    if error is not None:
        pointer = "/" + "/".join(str(p).replace("~", "~0").replace("/", "~1") for p in error.absolute_path)
        _operation_fail(codec.ReasonCode.SCHEMA_VALIDATION_FAILED,
                        {"json_pointer": pointer, "rule": error.validator}, error.message)


def _operation_no_reparse(path):
    import stat
    import _b_route_codec as codec
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    except OSError as error:
        _operation_fail(codec.ReasonCode.PATH_UNPROVABLE, "readable operation topology", type(error).__name__)
    if (stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400
            or getattr(info, "st_reparse_tag", 0)):
        _operation_fail(codec.ReasonCode.UNSAFE_PATH, "plain contained operation path", "reparse path")
    return info


_WIN_DEVICE_STEMS = frozenset({
    "con", "prn", "aux", "nul",
    *(f"com{i}" for i in range(1, 10)),
    *(f"lpt{i}" for i in range(1, 10)),
})
_SENTINEL = object()


def _operation_path(root, reference):
    """Validate even absent targets without following an existing reparse point."""
    import _b_route_codec as codec
    import _b_route_commit as commit
    pc = commit._PASS_CACHE.get()
    base = Path(root).absolute()
    if pc is not None and type(reference) is str:
        op_cache = pc.setdefault('op_path', {})
        ckey = (base, reference)
        if ckey in op_cache:
            return op_cache[ckey]
    codec.validate_reference_path(reference)
    parts = reference.split("/")
    if any(part in ("", ".", "..") for part in parts):
        _operation_fail(codec.ReasonCode.UNSAFE_PATH, "unambiguous relative POSIX path", reference)
    if pc is None:
        for path in reversed((base, *base.parents)):
            _operation_no_reparse(path)
        if not base.is_dir():
            _operation_fail(codec.ReasonCode.PATH_UNPROVABLE, "existing repository directory", "missing root")
        result = base
        for part in parts:
            result = result / part
            _operation_no_reparse(result)
        if not result.resolve().is_relative_to(base.resolve()):
            _operation_fail(codec.ReasonCode.UNSAFE_PATH, "contained operation path", reference)
        return result

    op_base = pc.setdefault('op_base', {})
    base_resolved = op_base.get(base)
    if base_resolved is None:
        for path in reversed((base, *base.parents)):
            _operation_no_reparse(path)
        if not base.is_dir():
            _operation_fail(codec.ReasonCode.PATH_UNPROVABLE, "existing repository directory", "missing root")
        base_resolved = base.resolve()
        op_base[base] = base_resolved

    seg_nr = pc.setdefault('op_seg_nr', {})
    result = base
    for part in parts:
        result = result / part
        if seg_nr.get(result, _SENTINEL) is _SENTINEL:
            seg_nr[result] = _operation_no_reparse(result)

    parent_dir = result.parent
    parent_rel = pc.setdefault('op_parent_rel', {})
    pkey = (parent_dir, base_resolved)
    parent_ok = True if parent_dir == base else parent_rel.get(pkey)
    if parent_ok is None:
        parent_ok = parent_dir.resolve().is_relative_to(base_resolved)
        parent_rel[pkey] = parent_ok
    if not parent_ok:
        _operation_fail(codec.ReasonCode.UNSAFE_PATH, "contained operation path", reference)

    leaf_stem = parts[-1].split(".")[0].casefold()
    if leaf_stem in _WIN_DEVICE_STEMS or parts[-1].endswith((" ", ".")):
        if not result.resolve().is_relative_to(base_resolved):
            _operation_fail(codec.ReasonCode.UNSAFE_PATH, "contained operation path", reference)

    if type(reference) is str:
        pc.setdefault('op_path', {})[(base, reference)] = result
    return result


def _operation_key(operation_id):
    import _b_route_codec as codec
    codec.validate_business_id(operation_id)
    try:
        return hashlib.sha256(operation_id.encode("utf-8")).hexdigest()
    except UnicodeError:
        _operation_fail(codec.ReasonCode.INVALID_UTF8, "UTF-8 operation ID", "unpaired surrogate")


def _operation_ref(operation_id):
    return OPERATION_STORE + "/operations/" + _operation_key(operation_id) + "/operation.json"


def _operation_read(root, path):
    import stat
    import _b_route_codec as codec
    info = _operation_no_reparse(path)
    if info is None:
        _operation_fail(codec.ReasonCode.FILE_NOT_FOUND, "existing operation record", "missing record",
                        resume_ref=path.relative_to(Path(root).absolute()).as_posix())
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        _operation_fail(codec.ReasonCode.UNSAFE_PATH, "single plain operation file", "nonregular or aliased file")
    return codec.strict_json_loads(codec.read_reference_bytes(root, path.relative_to(Path(root).absolute()).as_posix()))


def _operation_references(root, references):
    import _b_route_codec as codec
    seen = set()
    for reference in references:
        path = _operation_path(root, reference["path"])
        key = os.path.normcase(str(path))
        if key in seen:
            _operation_fail(codec.ReasonCode.CONFLICT, "unique authority paths", "duplicate authority reference")
        seen.add(key)


def validate_operation_request(value):
    """Validate the single auxiliary request schema without stripping its content."""
    import _b_route_codec as codec
    if type(value) in (bytes, str):
        value = codec.strict_json_loads(value)
    _operation_schema(value, "Request")
    codec.validate_business_id(value["operation_id"])
    # Business alignment/template interpretation belongs to the adoption owner.
    return value


def _operation_validate(root, value):
    import stat
    import _b_route_codec as codec
    _operation_schema(value)
    codec.validate_business_id(value["operation_id"])
    if value["codec_version"] != codec.CODEC_VERSION:
        _operation_fail(codec.ReasonCode.UNKNOWN_CODEC_VERSION, codec.CODEC_VERSION, value["codec_version"])
    try:
        raw = base64.b64decode(value["request_raw_base64"], validate=True)
    except (ValueError, UnicodeError) as error:
        _operation_fail(codec.ReasonCode.INVALID_JSON, "intact base64 request bytes", type(error).__name__)
    request = validate_operation_request(raw)
    if request["operation_id"] != value["operation_id"]:
        _operation_fail(codec.ReasonCode.CONFLICT, "same operation ID", "request/envelope ID mismatch")
    expected_schema = (COMPENSATION_SCHEMA if request['schema_version'] == COMPENSATION_REQUEST else
                       TASK_COMPILATION_SCHEMA if request['schema_version'] == TASK_COMPILATION_REQUEST else
                       CHAPTER4_BINDING_SCHEMA if request['schema_version'] == CHAPTER4_BINDING_REQUEST else
                       STAGE5_OBLIGATIONS_SCHEMA if request['schema_version'] == STAGE5_OBLIGATIONS_REQUEST else
                       POLICY_SWITCH_SCHEMA if request['schema_version'] == POLICY_SWITCH_REQUEST else
                       A_REVOCATION_SCHEMA if request['schema_version'] == A_REVOCATION_REQUEST else
                       ADOPTION_V2_SCHEMA if request['schema_version'] == ADOPTION_V2_REQUEST else OPERATION_SCHEMA)
    if value['schema_version'] != expected_schema:
        _operation_fail(codec.ReasonCode.SCHEMA_MISMATCH, 'same request/envelope version', value['schema_version'])
    frozen = value["frozen"]
    if (codec.raw_digest(raw) != value["request_raw_digest"]
            or codec.canonical_digest(request) != value["request_digest"]
            or codec.canonical_digest(frozen["request"]) != value["request_digest"]
            or codec.canonical_digest(frozen) != value["frozen_digest"]):
        _operation_fail(codec.ReasonCode.DIGEST_MISMATCH, "complete original request/frozen identities", "digest mismatch")
    scopes = frozen["scope_ids"]
    if scopes != sorted(set(scopes)) or any(not scope.strip() or scope != scope.strip() for scope in scopes):
        _operation_fail(codec.ReasonCode.CONFLICT, "sorted distinct unpadded scopes", scopes)
    _operation_references(root, frozen["authority_refs"])
    if request['schema_version'] == COMPENSATION_REQUEST:
        if value['schema_version'] != COMPENSATION_SCHEMA or frozen['producer'] != 'compensation':
            _operation_fail(codec.ReasonCode.CONFLICT, 'exact compensation producer dispatch', value['schema_version'])
        references = [request['selection']['plan_ref']]
        if request['selection']['binding_ref'] is not None:
            references.append(request['selection']['binding_ref'])
        if 'host_review_ref' in request:
            references.append(request['host_review_ref'])
        if frozen['compensation']['relation'] != request['compensates']:
            _operation_fail(codec.ReasonCode.CONFLICT, 'same exact reviewed compensation relation', value['operation_id'])
    elif request['schema_version'] == TASK_COMPILATION_REQUEST:
        if value['schema_version'] != TASK_COMPILATION_SCHEMA or frozen['producer'] != 'task_compilation':
            _operation_fail(codec.ReasonCode.CONFLICT, 'exact task compilation producer dispatch', value['schema_version'])
        references = [request['audit_ref'], request['preview_ref']]
        for optional_key in ('protection_ref', 'manifest_ref', 'change_intents_ref'):
            if request.get(optional_key) is not None:
                references.append(request[optional_key])
    elif request['schema_version'] == CHAPTER4_BINDING_REQUEST:
        if value['schema_version'] != CHAPTER4_BINDING_SCHEMA or frozen['producer'] != 'chapter4_binding':
            _operation_fail(codec.ReasonCode.CONFLICT, 'exact chapter4 binding producer dispatch', value['schema_version'])
        references = []
        for entry in frozen['refinement']['public_sync_entries']:
            _operation_path(root, entry['path'])
    elif request['schema_version'] == STAGE5_OBLIGATIONS_REQUEST:
        if value['schema_version'] != STAGE5_OBLIGATIONS_SCHEMA or frozen['producer'] != 'stage5_obligations':
            _operation_fail(codec.ReasonCode.CONFLICT, 'exact stage5 obligations producer dispatch', value['schema_version'])
        references = []
        for entry in frozen['binding_meta']['public_sync_entries']:
            _operation_path(root, entry['path'])
    elif request['schema_version'] == POLICY_SWITCH_REQUEST:
        if value['schema_version'] != POLICY_SWITCH_SCHEMA or frozen['producer'] != 'policy_switch':
            _operation_fail(codec.ReasonCode.CONFLICT, 'exact policy switch producer dispatch', value['schema_version'])
        references = []
        prereq_ev = request['prerequisites'].get('reward_dual_path_evidence_path')
        if prereq_ev is not None:
            _operation_path(root, prereq_ev)
        reh_ref = request['prerequisites'].get('rehearsal_receipt_ref')
        if reh_ref is not None:
            _operation_path(root, reh_ref)
    elif request['schema_version'] == A_REVOCATION_REQUEST:
        if value['schema_version'] != A_REVOCATION_SCHEMA or frozen['producer'] != 'a_revocation':
            _operation_fail(codec.ReasonCode.CONFLICT, 'exact a_revocation producer dispatch', value['schema_version'])
        references = []
        action = request.get('action')
        cand_pol = request.get('candidate_policy')
        cand_sb = cand_pol.get('switch_boundary') if type(cand_pol) is dict else {}
        gate_binding = request.get('gate_binding') or {}
        comp = request.get('compensates')
        rev_meta = frozen.get('revocation_meta') or {}
        prior_ref = gate_binding.get('prior_eligibility_ref')
        prior_dg = gate_binding.get('prior_eligibility_digest')
        if (prior_ref is None) != (prior_dg is None):
            _operation_fail(codec.ReasonCode.CONFLICT, 'paired prior_eligibility_ref and prior_eligibility_digest', value['operation_id'])
        if prior_ref is not None:
            _operation_path(root, prior_ref)
        if len(frozen['targets']) != 1 or rev_meta.get('action') != action:
            _operation_fail(codec.ReasonCode.CONFLICT, 'single governed policy target matching action', value['operation_id'])
        for target in frozen['targets']:
            if target.get('path') != 'docs/planning/b-route/policy.v1.json':
                _operation_fail(codec.ReasonCode.UNSAFE_PATH, 'governed policy target only; journal never deletes source files', target.get('path'))
            if target.get('after_payload') != cand_pol:
                _operation_fail(codec.ReasonCode.CONFLICT, 'target after_payload matches candidate_policy', value['operation_id'])
        if action == 'revoke_a_write_compatibility':
            if (
                cand_sb.get('a_write_allowed') is not False
                or list(cand_sb.get('allowed_a_operations') or []) != ['resume-task', 'chapter6-route']
                or comp is not None
                or gate_binding.get('eligibility_status') != 'allowed'
            ):
                _operation_fail(codec.ReasonCode.CONFLICT, 'consistent revoke_a_write_compatibility payload', value['operation_id'])
        elif action == 'compensate_a_revocation':
            if (
                cand_sb.get('a_write_allowed') is not True
                or list(cand_sb.get('allowed_a_operations') or []) != ['resume-task', 'chapter6-route', 'run-single-task-chapter6']
                or type(comp) is not dict
                or type(comp.get('operation_id')) is not str
                or not comp['operation_id']
                or comp['operation_id'] == value['operation_id']
                or gate_binding.get('eligibility_status') != 'compensation_reviewed'
            ):
                _operation_fail(codec.ReasonCode.CONFLICT, 'consistent compensate_a_revocation payload', value['operation_id'])
            comp_receipt_rel = 'docs/planning/b-route/commits/' + comp['operation_id'] + '.json'
            _operation_no_reparse(_operation_path(root, comp_receipt_rel))
        else:
            _operation_fail(codec.ReasonCode.CONFLICT, 'known a_revocation action', action)
    else:
        if value['schema_version'] not in (OPERATION_SCHEMA, ADOPTION_V2_SCHEMA):
            _operation_fail(codec.ReasonCode.CONFLICT, 'exact adoption producer dispatch', value['schema_version'])
        material = request['material']
        references = [request['review_ref'], *([request['host_review_ref']] if 'host_review_ref' in request else []),
                      material['handoff_ref'], material['protection_ref'],
                      *material['authority_refs'], *material['lineage_refs']]
    for reference in references:
        _operation_path(root, reference["path"])
    targets = set()
    for target in frozen["targets"]:
        path = _operation_path(root, target["path"])
        info = _operation_no_reparse(path)
        if info is not None and (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1):
            _operation_fail(codec.ReasonCode.UNSAFE_PATH, "plain unaliased formal target", target["path"])
        key = os.path.normcase(str(path))
        if key in targets:
            _operation_fail(codec.ReasonCode.CONFLICT, "unique target paths", "duplicate target")
        targets.add(key)
        raw_after = (json.dumps(target["after_payload"], ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        if codec.raw_digest(raw_after) != target["after_raw_digest"]:
            _operation_fail(codec.ReasonCode.DIGEST_MISMATCH, "original complete after bytes", target["path"])
        if target["verification_mode"] == "task_definition_projection" and "after_projection_digest" in target:
            import _b_route_records as records
            if records.task_document_digest(target["path"], raw_after) != target["after_projection_digest"]:
                _operation_fail(codec.ReasonCode.DIGEST_MISMATCH, "original projected triplet digest", target["path"])
    return value


_OP_PATH_SUMMARY_BY_DIGEST = {}


def _extract_operation_path_summary(value: dict) -> tuple[tuple[str, ...], tuple[str, ...]]:
    frozen = value["frozen"]
    request = frozen["request"]
    ref_list: list[str] = [r["path"] for r in frozen["authority_refs"]]
    if request['schema_version'] == COMPENSATION_REQUEST:
        ref_list.append(request['selection']['plan_ref']['path'])
        if request['selection']['binding_ref'] is not None:
            ref_list.append(request['selection']['binding_ref']['path'])
        if 'host_review_ref' in request:
            ref_list.append(request['host_review_ref']['path'])
    elif request['schema_version'] == TASK_COMPILATION_REQUEST:
        ref_list.append(request['audit_ref']['path'])
        ref_list.append(request['preview_ref']['path'])
        for optional_key in ('protection_ref', 'manifest_ref', 'change_intents_ref'):
            if request.get(optional_key) is not None:
                ref_list.append(request[optional_key]['path'])
    elif request['schema_version'] == CHAPTER4_BINDING_REQUEST:
        for entry in frozen['refinement']['public_sync_entries']:
            ref_list.append(entry['path'])
    elif request['schema_version'] == STAGE5_OBLIGATIONS_REQUEST:
        for entry in frozen['binding_meta']['public_sync_entries']:
            ref_list.append(entry['path'])
    elif request['schema_version'] == POLICY_SWITCH_REQUEST:
        prereq_ev = request['prerequisites'].get('reward_dual_path_evidence_path')
        if prereq_ev is not None:
            ref_list.append(prereq_ev)
        reh_ref = request['prerequisites'].get('rehearsal_receipt_ref')
        if reh_ref is not None:
            ref_list.append(reh_ref)
    elif request['schema_version'] == A_REVOCATION_REQUEST:
        prior_ref = request['gate_binding'].get('prior_eligibility_ref')
        if prior_ref is not None:
            ref_list.append(prior_ref)
        comp = request.get('compensates')
        if type(comp) is dict and type(comp.get('operation_id')) is str and comp['operation_id']:
            ref_list.append('docs/planning/b-route/commits/' + comp['operation_id'] + '.json')
    else:
        material = request['material']
        for ref_obj in [
            request['review_ref'],
            *([request['host_review_ref']] if 'host_review_ref' in request else []),
            material['handoff_ref'],
            material['protection_ref'],
            *material['authority_refs'],
            *material['lineage_refs'],
        ]:
            ref_list.append(ref_obj['path'])
    target_list = [t['path'] for t in frozen['targets']]
    return tuple(dict.fromkeys(ref_list)), tuple(target_list)


def _recheck_operation_paths(root, value, *, _path_summary=None):
    import stat
    import _b_route_codec as codec
    import _b_route_commit as commit
    pc = commit._PASS_CACHE.get()
    base = Path(root).absolute()
    recheck_key = (base, value.get("frozen_digest"))
    if pc is not None and recheck_key[1] is not None:
        rechecked = pc.setdefault('op_rechecked_digests', set())
        if recheck_key in rechecked:
            return
    if pc is not None and _path_summary is not None:
        ref_paths, target_paths = _path_summary
        checked_refs = pc.setdefault('op_checked_ref_strs', set())
        for ref_str in ref_paths:
            rkey = (base, ref_str)
            if rkey not in checked_refs:
                _operation_path(root, ref_str)
                checked_refs.add(rkey)
        seg_nr = pc.get('op_seg_nr')
        checked_targets = pc.setdefault('op_checked_target_strs', set())
        for t_str in target_paths:
            tkey = (base, t_str)
            if tkey in checked_targets:
                continue
            path = _operation_path(root, t_str)
            info = seg_nr.get(path, _SENTINEL) if seg_nr is not None else _SENTINEL
            if info is _SENTINEL:
                info = _operation_no_reparse(path)
            if info is not None and (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1):
                _operation_fail(codec.ReasonCode.UNSAFE_PATH, "plain unaliased formal target", t_str)
            checked_targets.add(tkey)
        if recheck_key[1] is not None:
            pc.setdefault('op_rechecked_digests', set()).add(recheck_key)
        return
    frozen = value["frozen"]
    request = frozen["request"]
    _operation_references(root, frozen["authority_refs"])
    if request['schema_version'] == COMPENSATION_REQUEST:
        references = [request['selection']['plan_ref']]
        if request['selection']['binding_ref'] is not None:
            references.append(request['selection']['binding_ref'])
        if 'host_review_ref' in request:
            references.append(request['host_review_ref'])
    elif request['schema_version'] == TASK_COMPILATION_REQUEST:
        references = [request['audit_ref'], request['preview_ref']]
        for optional_key in ('protection_ref', 'manifest_ref', 'change_intents_ref'):
            if request.get(optional_key) is not None:
                references.append(request[optional_key])
    elif request['schema_version'] == CHAPTER4_BINDING_REQUEST:
        references = []
        for entry in frozen['refinement']['public_sync_entries']:
            _operation_path(root, entry['path'])
    elif request['schema_version'] == STAGE5_OBLIGATIONS_REQUEST:
        references = []
        for entry in frozen['binding_meta']['public_sync_entries']:
            _operation_path(root, entry['path'])
    elif request['schema_version'] == POLICY_SWITCH_REQUEST:
        references = []
        prereq_ev = request['prerequisites'].get('reward_dual_path_evidence_path')
        if prereq_ev is not None:
            _operation_path(root, prereq_ev)
        reh_ref = request['prerequisites'].get('rehearsal_receipt_ref')
        if reh_ref is not None:
            _operation_path(root, reh_ref)
    elif request['schema_version'] == A_REVOCATION_REQUEST:
        references = []
        prior_ref = request['gate_binding'].get('prior_eligibility_ref')
        if prior_ref is not None:
            _operation_path(root, prior_ref)
        comp = request.get('compensates')
        if type(comp) is dict and type(comp.get('operation_id')) is str and comp['operation_id']:
            _operation_path(root, 'docs/planning/b-route/commits/' + comp['operation_id'] + '.json')
    else:
        material = request['material']
        references = [request['review_ref'], *([request['host_review_ref']] if 'host_review_ref' in request else []),
                      material['handoff_ref'], material['protection_ref'],
                      *material['authority_refs'], *material['lineage_refs']]
    for reference in references:
        _operation_path(root, reference["path"])
    seg_nr = pc.get('op_seg_nr') if pc is not None else None
    targets = set()
    for target in frozen["targets"]:
        path = _operation_path(root, target["path"])
        info = seg_nr.get(path, _SENTINEL) if seg_nr is not None else _SENTINEL
        if info is _SENTINEL:
            info = _operation_no_reparse(path)
        if info is not None and (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1):
            _operation_fail(codec.ReasonCode.UNSAFE_PATH, "plain unaliased formal target", target["path"])
        key = os.path.normcase(str(path))
        if key in targets:
            _operation_fail(codec.ReasonCode.CONFLICT, "unique target paths", "duplicate target")
        targets.add(key)
    if pc is not None and recheck_key[1] is not None:
        pc.setdefault('op_rechecked_digests', set()).add(recheck_key)


def _operation_index_row(value):
    return {"operation_id": value["operation_id"], "directory_key": _operation_key(value["operation_id"]),
            "scope_ids": value["frozen"]["scope_ids"], "frozen_digest": value["frozen_digest"], "state": value["state"]}




def operation_inventory(root, *, _skip_local_commit=False):
    """Read the complete store/index pair; never repair an orphan or missing index."""
    import re
    import stat
    import _b_route_codec as codec
    root = Path(root).absolute()
    try:
        home = _operation_path(root, OPERATION_STORE)
        if not home.exists():
            return []
        if not home.is_dir():
            _operation_fail(codec.ReasonCode.IDENTITY_UNPROVABLE, "operation store directory", "not a directory")
        for entry in home.iterdir():
            _operation_no_reparse(entry)
            if entry.name not in {"operations", "pending.json", "locks"}:
                _operation_fail(codec.ReasonCode.IDENTITY_UNPROVABLE, "known complete store entries", entry.name)
            if entry.name in {"operations", "locks"} and not entry.is_dir():
                _operation_fail(codec.ReasonCode.IDENTITY_UNPROVABLE, "plain store directory", entry.name)
        directory = _operation_path(root, OPERATION_STORE + "/operations")
        values = []
        if directory.exists():
            for child in sorted(directory.iterdir()):
                info = _operation_no_reparse(child)
                if info is None or not stat.S_ISDIR(info.st_mode) or not re.fullmatch("[0-9a-f]{64}", child.name):
                    _operation_fail(codec.ReasonCode.IDENTITY_UNPROVABLE, "known operation directory key", child.name)
                contents = list(child.iterdir())
                names = {item.name for item in contents}
                allowed_base = {'operation.json', 'commit.json', 'commit.pending.json'}
                allowed_ch4 = allowed_base | {'public-sync-journal.json', 'public-sync.pending.json'}
                if 'operation.json' not in names or not names <= allowed_ch4:
                    _operation_fail(codec.ReasonCode.IDENTITY_UNPROVABLE, "complete single operation file", child.name,
                        resume_ref=child.relative_to(root).as_posix())
                op_file = child / 'operation.json'
                op_info = _operation_no_reparse(op_file)
                if op_info is None:
                    _operation_fail(codec.ReasonCode.FILE_NOT_FOUND, "existing operation record", "missing record",
                                    resume_ref=op_file.relative_to(root).as_posix())
                if not stat.S_ISREG(op_info.st_mode) or op_info.st_nlink != 1:
                    _operation_fail(codec.ReasonCode.UNSAFE_PATH, "single plain operation file", "nonregular or aliased file")
                op_raw = codec.read_reference_bytes(root, op_file.relative_to(root).as_posix())
                op_dg = codec.raw_digest(op_raw)
                with _JOURNAL_CACHE_LOCK:
                    cached_op = _VALIDATED_OP_BY_DIGEST.get(op_dg)
                    psummary = _OP_PATH_SUMMARY_BY_DIGEST.get(op_dg)
                if cached_op is not None:
                    # Shallow sharing only for the private read-only graph owner;
                    # every public result is an independent deep copy.
                    value = dict(cached_op) if _skip_local_commit else copy.deepcopy(cached_op)
                    if psummary is None:
                        psummary = _extract_operation_path_summary(cached_op)
                        with _JOURNAL_CACHE_LOCK:
                            _OP_PATH_SUMMARY_BY_DIGEST[op_dg] = psummary
                    _recheck_operation_paths(root, cached_op, _path_summary=psummary)
                else:
                    value = _operation_validate(root, codec.strict_json_loads(op_raw))
                    stored_op = copy.deepcopy(value)
                    stored_summary = _extract_operation_path_summary(value)
                    with _JOURNAL_CACHE_LOCK:
                        if len(_VALIDATED_OP_BY_DIGEST) >= 128:
                            _VALIDATED_OP_BY_DIGEST.clear()
                            _OP_PATH_SUMMARY_BY_DIGEST.clear()
                        _VALIDATED_OP_BY_DIGEST[op_dg] = stored_op
                        _OP_PATH_SUMMARY_BY_DIGEST[op_dg] = stored_summary
                if value['schema_version'] not in (CHAPTER4_BINDING_SCHEMA, STAGE5_OBLIGATIONS_SCHEMA) and not names <= allowed_base:
                    _operation_fail(codec.ReasonCode.IDENTITY_UNPROVABLE, "complete single operation file", child.name,
                        resume_ref=child.relative_to(root).as_posix())
                if _operation_key(value["operation_id"]) != child.name:
                    _operation_fail(codec.ReasonCode.CONFLICT, "directory bound to original operation ID", child.name)
                values.append(value)
                if not _skip_local_commit and (names & {'commit.json', 'commit.pending.json'}):
                    import _b_route_commit as commit
                    commit.validate_local(root, value)
                if names & {'public-sync-journal.json', 'public-sync.pending.json'}:
                    if value['schema_version'] == CHAPTER4_BINDING_SCHEMA:
                        import _b_route_chapter4_binding as chapter4_binding
                        chapter4_binding.validate_public_sync_local(root, value)
                    else:
                        import _b_route_stage5_obligations as stage5_obligations
                        stage5_obligations.validate_public_sync_local(root, value)
        values.sort(key=lambda value: value["operation_id"])
        if len({value["operation_id"] for value in values}) != len(values):
            _operation_fail(codec.ReasonCode.CONFLICT, "unique operation IDs", "duplicate operation ID")
        index_path = _operation_path(root, OPERATION_STORE + "/pending.json")
        if not index_path.exists() and not values:
            return []
        index = _operation_read(root, index_path)
        _operation_schema(index, "Pending")
        expected = {"schema_version": PENDING_SCHEMA, "operations": [_operation_index_row(value) for value in values]}
        if codec.canonical_digest(index) != codec.canonical_digest(expected):
            _operation_fail(codec.ReasonCode.CONFLICT, "complete exact operation/index pair", "index mismatch",
                            resume_ref=OPERATION_STORE + "/pending.json")
        return values
    except codec.CodecError:
        raise
    except (OSError, ValueError, RuntimeError) as error:
        _operation_fail(codec.ReasonCode.READ_ERROR, "complete readable operation inventory", type(error).__name__,
                        resume_ref=OPERATION_STORE)


def read_operation(root, *, operation_id):
    """Inspect an intact operation without changing any file or allocation."""
    import _b_route_codec as codec
    _operation_key(operation_id)
    for value in operation_inventory(root):
        if value["operation_id"] == operation_id:
            return value
    _operation_fail(codec.ReasonCode.FILE_NOT_FOUND, "existing operation ID", operation_id,
                    operation_id=operation_id, resume_ref=_operation_ref(operation_id))


def _operation_write(root, value, inventory, *, verify=True):
    import _b_route_codec as codec
    path = _operation_path(root, _operation_ref(value["operation_id"]))
    index_path = _operation_path(root, OPERATION_STORE + "/pending.json")
    # Shared actual-final/fixed-temp UTF-16/NUL preflight, before any mkdir.
    if os.name == "nt" and any(not atomic_json_win32_paths_fit(item) for item in (path, index_path)):
        _operation_fail(codec.ReasonCode.UNSAFE_PATH, "Win32 atomic-write path capacity", "operation root too long",
                        operation_id=value["operation_id"], resume_ref=_operation_ref(value["operation_id"]))
    rows = [item for item in inventory if item["operation_id"] != value["operation_id"]] + [value]
    rows.sort(key=lambda item: item["operation_id"])
    try:
        # Ordered separate writes intentionally retain an observable partial state.
        atomic_json(path, value)
        with path.open("r+b") as stream:
            os.fsync(stream.fileno())
        atomic_json(index_path, {"schema_version": PENDING_SCHEMA,
                                "operations": [_operation_index_row(item) for item in rows]})
        with index_path.open("r+b") as stream:
            os.fsync(stream.fileno())
    except OSError as error:
        _operation_fail(codec.ReasonCode.CONFLICT, "complete durable operation/index write", type(error).__name__,
                        operation_id=value["operation_id"], resume_ref=_operation_ref(value["operation_id"]))
    if not verify:
        return value
    verified = next((item for item in operation_inventory(root) if item["operation_id"] == value["operation_id"]), None)
    if verified is None or codec.canonical_digest(verified) != codec.canonical_digest(value):
        _operation_fail(codec.ReasonCode.CONFLICT, "unchanged persisted operation", "post-write drift",
                        operation_id=value["operation_id"], resume_ref=_operation_ref(value["operation_id"]))
    return verified


def draft_operation(root, *, request_raw, frozen, state='prepared'):
    """Validate an auxiliary draft before the caller's short write boundary."""
    import _b_route_codec as codec
    request = validate_operation_request(request_raw)
    version = (COMPENSATION_SCHEMA if request['schema_version'] == COMPENSATION_REQUEST else
               TASK_COMPILATION_SCHEMA if request['schema_version'] == TASK_COMPILATION_REQUEST else
               CHAPTER4_BINDING_SCHEMA if request['schema_version'] == CHAPTER4_BINDING_REQUEST else
               STAGE5_OBLIGATIONS_SCHEMA if request['schema_version'] == STAGE5_OBLIGATIONS_REQUEST else
               POLICY_SWITCH_SCHEMA if request['schema_version'] == POLICY_SWITCH_REQUEST else
               A_REVOCATION_SCHEMA if request['schema_version'] == A_REVOCATION_REQUEST else
               ADOPTION_V2_SCHEMA if request['schema_version'] == ADOPTION_V2_REQUEST else OPERATION_SCHEMA)
    value = {'schema_version': version, 'codec_version': codec.CODEC_VERSION,
        'operation_id': request['operation_id'], 'state': state,
        'request_raw_base64': base64.b64encode(request_raw).decode('ascii'),
        'request_raw_digest': codec.raw_digest(request_raw), 'request_digest': codec.canonical_digest(request),
        'frozen': frozen, 'frozen_digest': codec.canonical_digest(frozen)}
    return _operation_validate(root, value)


def prepare_operation(root, *, operation_id, request_raw, frozen):
    """Persist already-reviewed frozen content; never allocate or apply a target."""
    import _b_route_codec as codec
    _operation_key(operation_id)
    if type(request_raw) is not bytes:
        _operation_fail(codec.ReasonCode.INVALID_TYPE, "complete request bytes", type(request_raw).__name__)
    request = validate_operation_request(request_raw)
    if request["operation_id"] != operation_id:
        _operation_fail(codec.ReasonCode.CONFLICT, "request bound to original operation ID", "operation ID mismatch")
    inventory = operation_inventory(root)
    for value in inventory:
        if value["operation_id"] == operation_id:
            if codec.canonical_digest(request) != value["request_digest"]:
                _operation_fail(codec.ReasonCode.CONFLICT, "same complete request for original operation ID", "different content",
                                operation_id=operation_id, resume_ref=_operation_ref(operation_id))
            return value
    codec.validate_json_value(frozen)
    frozen = codec.strict_json_loads(json.dumps(frozen, ensure_ascii=False))
    frozen_digest = codec.canonical_digest(frozen)
    version = (COMPENSATION_SCHEMA if request['schema_version'] == COMPENSATION_REQUEST else
               TASK_COMPILATION_SCHEMA if request['schema_version'] == TASK_COMPILATION_REQUEST else
               CHAPTER4_BINDING_SCHEMA if request['schema_version'] == CHAPTER4_BINDING_REQUEST else
               STAGE5_OBLIGATIONS_SCHEMA if request['schema_version'] == STAGE5_OBLIGATIONS_REQUEST else
               POLICY_SWITCH_SCHEMA if request['schema_version'] == POLICY_SWITCH_REQUEST else
               A_REVOCATION_SCHEMA if request['schema_version'] == A_REVOCATION_REQUEST else
               ADOPTION_V2_SCHEMA if request['schema_version'] == ADOPTION_V2_REQUEST else OPERATION_SCHEMA)
    value = {"schema_version": version, "codec_version": codec.CODEC_VERSION,
        "operation_id": operation_id, "state": "prepared",
        "request_raw_base64": base64.b64encode(request_raw).decode("ascii"),
        "request_raw_digest": codec.raw_digest(request_raw), "request_digest": codec.canonical_digest(request),
        "frozen": frozen, "frozen_digest": frozen_digest}
    _operation_validate(root, value)
    return _operation_write(root, value, inventory)


def reserve_operation(root, *, operation_id):
    """Advance only the lifecycle state under the caller's common lease."""
    import _b_route_codec as codec
    _operation_key(operation_id)
    inventory = operation_inventory(root)
    for value in inventory:
        if value["operation_id"] == operation_id:
            if value["state"] == "reserved":
                return value
            value = {**value, "state": "reserved"}
            return _operation_write(root, value, inventory)
    _operation_fail(codec.ReasonCode.FILE_NOT_FOUND, "existing prepared operation", operation_id,
                    operation_id=operation_id, resume_ref=_operation_ref(operation_id))


def classify_frozen_target(root, target, *, expected_before_raw_digest=None, expected_after_raw_digest=None):
    """Read an exact frozen image without writing, creating or repairing anything.

    This is not apply authorization or a TOCTOU-proof write reservation. The
    commit owner must hold shared leases and call again immediately before any
    replacement. Unknown bytes are preserved and reported as a conflict.
    """
    import stat
    import _b_route_codec as codec
    _operation_schema(target, "Target")
    path = _operation_path(root, target["path"])
    raw_after = (json.dumps(target["after_payload"], ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    if codec.raw_digest(raw_after) != target["after_raw_digest"]:
        _operation_fail(codec.ReasonCode.DIGEST_MISMATCH, target["after_raw_digest"],
                        "changed frozen payload", resume_ref=target["path"])
    info = _operation_no_reparse(path)
    if info is None:
        raw_bytes = None
        actual = None
    else:
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            _operation_fail(codec.ReasonCode.UNSAFE_PATH, "single plain target file", target["path"],
                            resume_ref=target["path"])
        raw_bytes = codec.read_reference_bytes(root, target["path"])
        actual = codec.raw_digest(raw_bytes)
    if expected_before_raw_digest is not None or expected_after_raw_digest is not None:
        before_expected = expected_before_raw_digest
        after_expected = expected_after_raw_digest if expected_after_raw_digest is not None else target["after_raw_digest"]
        if actual == after_expected:
            state = "after"
        elif actual == before_expected:
            state = "before"
        else:
            _operation_fail(codec.ReasonCode.CONFLICT,
                            {"before": before_expected, "after": after_expected},
                            actual, resume_ref=target["path"])
        return {"path": target["path"], "state": state, "actual_raw_digest": actual}
    if target["verification_mode"] == "task_definition_projection" and "before_projection_digest" in target:
        if raw_bytes is None:
            _operation_fail(codec.ReasonCode.CONFLICT,
                            {"before_projection": target["before_projection_digest"],
                             "after_projection": target["after_projection_digest"]},
                            None, resume_ref=target["path"])
        import _b_route_records as records
        actual_proj = records.task_document_digest(target["path"], raw_bytes)
        if actual_proj == target["after_projection_digest"]:
            state = "after"
        elif actual_proj == target["before_projection_digest"]:
            state = "before"
        else:
            _operation_fail(codec.ReasonCode.CONFLICT,
                            {"before_projection": target["before_projection_digest"],
                             "after_projection": target["after_projection_digest"]},
                            actual_proj, resume_ref=target["path"])
        return {"path": target["path"], "state": state, "actual_raw_digest": actual,
                "actual_projection_digest": actual_proj}
    if actual == target["after_raw_digest"]:
        state = "after"
    elif actual == target["before_raw_digest"]:
        state = "before"
    else:
        _operation_fail(codec.ReasonCode.CONFLICT,
                        {"before": target["before_raw_digest"], "after": target["after_raw_digest"]},
                        actual, resume_ref=target["path"])
    return {"path": target["path"], "state": state, "actual_raw_digest": actual}


def active_operation_inventory(root):
    """Keep all original history; release only certified explicit terminals.

    The original exact operation/index pair stays unchanged. Absence of a
    marker, a receipt or a catalog alone never completes an operation.
    Public callers always receive independent deep copies.
    """
    graph = _operation_state_graph_shared(root)
    return copy.deepcopy([value for value in graph['operations'] if value['operation_id'] not in graph['terminals']
            and value['operation_id'] not in graph['resolved_by']])


def operation_state_graph(root):
    """Public graph view: an independent deep copy never sharing cached objects."""
    return copy.deepcopy(_operation_state_graph_shared(root))


def _operation_state_graph_shared(root):
    """Derive resolution from one immutable inventory and actual terminal proofs.

    Never mutate an old operation, index row, marker, budget or native journal.
    Terminal proof does not call active inventory, so cycles cannot recurse.
    Internal only: the result may share read-only cached objects.
    """
    import stat
    import _b_route_codec as codec
    import _b_route_commit as commit
    import _b_route_compensation as compensation
    def _safe_local_bytes(name):
        path = _operation_path(root, name)
        info = _operation_no_reparse(path)
        if info is None:
            return None
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            _operation_fail(codec.ReasonCode.UNSAFE_PATH, "single plain local operation file", name, resume_ref=name)
        return codec.read_reference_bytes(root, name)
    with commit.pass_cache_scope():
        operations = operation_inventory(root, _skip_local_commit=True)
        names = {OPERATION_STORE + '/pending.json', 'docs/planning/b-route/catalog.v1.json'}
        for row in operations:
            op_home = _operation_ref(row['operation_id']).rsplit('/', 1)[0]
            names.update((_operation_ref(row['operation_id']), *commit._paths(row['operation_id']),
                          'docs/planning/b-route/commits/' + row['operation_id'] + '.json'))
            if row['schema_version'] in (CHAPTER4_BINDING_SCHEMA, STAGE5_OBLIGATIONS_SCHEMA):
                names.update((op_home + '/public-sync-journal.json', op_home + '/public-sync.pending.json'))
        local_bytes = {name: _safe_local_bytes(name) for name in names}
        intents = {row['operation_id']: commit.validate_local(root, row, _readonly=True) for row in operations}
        graph = {'operations': operations, 'intents': intents, 'terminals': set(), 'resolved_by': {},
                 'local_bytes': local_bytes, 'catalog_raw': local_bytes['docs/planning/b-route/catalog.v1.json']}
        claims = {}
        by_id = {row['operation_id']: row for row in operations}
        for row in operations:
            if row['schema_version'] != COMPENSATION_SCHEMA:
                continue
            compensation.validate_relation(row['frozen'], operations)
            previous = row['frozen']['request']['compensates']['operation_id']
            if previous in claims:
                _operation_fail(codec.ReasonCode.CONFLICT, 'one compensation per original claim', previous)
            claims[previous] = row['operation_id']
        for origin in claims:
            seen, current = set(), origin
            while current in claims:
                if current in seen:
                    _operation_fail(codec.ReasonCode.CONFLICT, 'acyclic compensation graph', origin)
                seen.add(current)
                current = claims[current]
        for row in operations:
            if commit.terminal_valid(root, row, intents[row['operation_id']], graph=graph):
                graph['terminals'].add(row['operation_id'])
        for previous, successor in claims.items():
            if successor in graph['terminals']:
                compensation.prove_resolution(root, by_id[successor], by_id[previous], graph)
                graph['resolved_by'][previous] = successor
    with commit.pass_cache_scope(fresh=True):
        for name, expected in local_bytes.items():
            if _safe_local_bytes(name) != expected:
                _operation_fail(codec.ReasonCode.INPUT_STALE, 'same complete local operation/intent/publication graph', name)
    return graph
