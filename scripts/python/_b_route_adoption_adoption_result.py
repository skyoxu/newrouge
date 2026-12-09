"""Adoption adoption result."""

from __future__ import annotations


def _result(_owner, envelope):
    return {'operation_id': envelope['operation_id'], 'state': envelope['state'],
        'scope_ids': envelope['frozen']['scope_ids'], 'request_digest': envelope['request_digest'],
        'frozen_digest': envelope['frozen_digest'], 'allocations': envelope['frozen']['allocations'],
        'resume_ref': _owner.operation_ref(envelope['operation_id']), 'diagnostics': [], **_owner.FLAGS}


def public(_owner, function):
    @_owner.wraps(function)
    def checked(root, *, operation_id, **kwargs):
        try:
            return function(root, operation_id=operation_id, **kwargs)
        except _owner.codec.CodecError as error:
            diagnostic = error.diagnostic
            if diagnostic.entity_id is None and type(operation_id) is str:
                diagnostic = _owner.replace(diagnostic, entity_id=operation_id)
            raise _owner.codec.CodecError(diagnostic) from error
        except (OSError, KeyError, TypeError, ValueError, RuntimeError) as error:
            details = getattr(error, 'reader_diagnostic', None)
            if type(details) is not dict or details.get('schema_version') != 'newrouge.b-route-reader-failure.v1':
                details = type(error).__name__
            _owner.fail(_owner.codec.ReasonCode.IDENTITY_UNPROVABLE, 'complete current adoption evidence',
                 details, operation_id)
    return checked
