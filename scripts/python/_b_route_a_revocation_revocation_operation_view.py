"""Revocation operation view."""

from __future__ import annotations

from typing import Any


def _op_result(_owner, envelope: dict[str, Any]) -> dict[str, Any]:
    meta = envelope["frozen"]["revocation_meta"]
    return {
        "producer": _owner.PRODUCER,
        "operation_id": envelope["operation_id"],
        "state": envelope["state"],
        "action": meta["action"],
        "target_scope": meta["target_scope"],
        "contract_version": meta["contract_version"],
        "scope_ids": envelope["frozen"]["scope_ids"],
        "applicable_lease_scopes": meta["applicable_lease_scopes"],
        "request_digest": envelope["request_digest"],
        "frozen_digest": envelope["frozen_digest"],
        "policy_revision": envelope["frozen"]["allocations"]["policy_revision"],
        "gate_authority_digest": meta["gate_authority_digest"],
        "resume_ref": _owner.journal._operation_ref(envelope["operation_id"]),
        "formal_adoption": False,
        "journal_deletes_source_code": False,
        "automatic_source_code_restoration": False,
        "diagnostics": [],
        **_owner.FLAGS,
    }


def _public(_owner, function):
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
            _owner._fail(
                _owner.codec.ReasonCode.IDENTITY_UNPROVABLE,
                "complete governed a_revocation evidence",
                f"{type(error).__name__}: {error}",
                entity_id=operation_id if type(operation_id) is str else None,
            )

    return checked
