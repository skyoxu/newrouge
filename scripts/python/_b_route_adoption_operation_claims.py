"""Adoption operation claims."""

from __future__ import annotations

import _b_route_adoption_adoption_operation_claims as _adoption_operation_claims
import _b_route_adoption_binding_operation_claims as _binding_operation_claims
import _b_route_adoption_task_operation_claims as _task_operation_claims


def validate_operations(_owner, operations):
    """Unknown business claims cannot silently influence new allocation or scope."""
    import _b_route_records as records
    import _b_route_schema_resources as schemas
    from _b_route_operation_scope import resource_scopes
    digest_validator = schemas.validator(_owner.PLAN).evolve(schema={'$ref': 'newrouge.b-route-common.v1#/$defs/Digest'})
    for operation in operations:
        frozen = operation['frozen']
        if operation['schema_version'] == _owner.journal.TASK_COMPILATION_SCHEMA:
            _task_operation_claims._validate_compilation_operation_claims(_owner,
                operation, frozen, records, resource_scopes, digest_validator,
            )
            continue
        if operation['schema_version'] == _owner.journal.CHAPTER4_BINDING_SCHEMA:
            _binding_operation_claims._validate_chapter4_operation_claims(_owner, operation, frozen, records, resource_scopes, digest_validator)
            continue
        if operation['schema_version'] == _owner.journal.STAGE5_OBLIGATIONS_SCHEMA:
            _binding_operation_claims._validate_stage5_operation_claims(_owner, operation, frozen, records, resource_scopes, digest_validator)
            continue
        if operation['schema_version'] == _owner.journal.COMPENSATION_SCHEMA:
            import _b_route_compensation as compensation
            _owner.journal._operation_schema(frozen, 'Frozen')
            if any(row['operation_id'] == frozen['request']['compensates']['operation_id'] for row in operations):
                compensation.validate_relation(frozen, operations)
        _adoption_operation_claims._validate_adoption_operation_claims(_owner, operation, frozen, records, resource_scopes)
