"""Validate operation schemas."""

from pathlib import Path


def operation_validator(m, schema_id, directory):
    import _b_route_codec as codec
    import _b_route_schema_resources as schemas
    base_dir = Path(directory or schemas.DIRECTORY)
    contents = schemas.resources(base_dir, auxiliary=True)
    for extra_name in m.EXTRA_OPERATION_SCHEMAS:
        extra_path = base_dir / (extra_name + ".schema.json")
        if extra_path.is_file():
            try:
                contents = contents + ((extra_name, extra_path.read_bytes()),)
            except OSError as error:
                schemas.fail(codec.ReasonCode.SCHEMA_RESOURCE_ERROR, "local offline schema resources", str(error))
        elif schema_id == m.POLICY_SWITCH_SCHEMA and extra_name == "policy-switch-operation":
            schemas.fail(codec.ReasonCode.SCHEMA_RESOURCE_ERROR, "local offline schema resources", str(extra_path))
        elif schema_id == m.A_REVOCATION_SCHEMA and extra_name == "a-revocation-operation":
            schemas.fail(codec.ReasonCode.SCHEMA_RESOURCE_ERROR, "local offline schema resources", str(extra_path))
    try:
        import jsonschema  # noqa: F401
        import referencing  # noqa: F401
    except ImportError:
        schemas.fail(codec.ReasonCode.DEPENDENCY_UNAVAILABLE, "jsonschema==4.26.0 and referencing==0.37.0", "dependency unavailable")
    return schemas._validator(schema_id, contents, True)


def _operation_fail(m, code, expected, actual, *, operation_id, resume_ref):
    import _b_route_codec as codec
    raise codec.CodecError(codec.Diagnostic(code, codec.Stage.CONTENT,
        entity_id=operation_id, expected=expected, actual=actual, resume_ref=resume_ref))


def _operation_schema(m, value, definition, *, schema_id):
    import _b_route_codec as codec
    import _b_route_schema_resources as schemas
    codec.validate_json_value(value)
    if schema_id is None:
        # Frozen has no outer version: its complete request selects its owner.
        subject = value.get('request') if definition == 'Frozen' and type(value) is dict else value
        version = subject.get('schema_version') if type(subject) is dict else None
        if version in (m.COMPENSATION_SCHEMA, m.COMPENSATION_REQUEST):
            schema_id = m.COMPENSATION_SCHEMA
        elif version in (m.TASK_COMPILATION_SCHEMA, m.TASK_COMPILATION_REQUEST):
            schema_id = m.TASK_COMPILATION_SCHEMA
        elif version in (m.CHAPTER4_BINDING_SCHEMA, m.CHAPTER4_BINDING_REQUEST):
            schema_id = m.CHAPTER4_BINDING_SCHEMA
        elif version in (m.STAGE5_OBLIGATIONS_SCHEMA, m.STAGE5_OBLIGATIONS_REQUEST):
            schema_id = m.STAGE5_OBLIGATIONS_SCHEMA
        elif version in (m.POLICY_SWITCH_SCHEMA, m.POLICY_SWITCH_REQUEST):
            schema_id = m.POLICY_SWITCH_SCHEMA
        elif version in (m.A_REVOCATION_SCHEMA, m.A_REVOCATION_REQUEST):
            schema_id = m.A_REVOCATION_SCHEMA
        elif (definition == 'Target' and type(value) is dict
              and value.get('verification_mode') == 'task_definition_projection'
              and 'before_projection_digest' in value):
            schema_id = m.TASK_COMPILATION_SCHEMA
        elif version in (m.ADOPTION_V2_SCHEMA, m.ADOPTION_V2_REQUEST):
            schema_id = m.ADOPTION_V2_SCHEMA
        else:
            schema_id = m.OPERATION_SCHEMA  # Its strict schema rejects unknown versions.
    validator = m.operation_validator(schema_id)
    if definition is not None:
        validator = validator.evolve(schema={"$ref": schema_id + "#/$defs/" + definition})
    error = next(validator.iter_errors(value), None)
    if error is not None:
        pointer = "/" + "/".join(str(p).replace("~", "~0").replace("/", "~1") for p in error.absolute_path)
        m._operation_fail(codec.ReasonCode.SCHEMA_VALIDATION_FAILED,
                        {"json_pointer": pointer, "rule": error.validator}, error.message)
