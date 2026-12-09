"""Versioned qualified compensation owner. Old proofs remain old verifiers.

No native/model production here. Existing actual v2 is authenticated by its
explicit historical owner, and new qualified ancestors replay their new exact
saved buffers/runtime under their own same installed policy. No ticket upgrade.
"""
from contextlib import contextmanager
from contextvars import ContextVar
from copy import deepcopy
from pathlib import Path
import base64
import json
import _b_route_codec as codec
import _b_route_qualified_compensation_review_v2_review_family_paths as _review_family_paths
import _b_route_qualified_compensation_review_v2_review_history_and_owner as _review_history_and_owner
import _b_route_qualified_compensation_review_v2_review_legacy_history as _review_legacy_history
import _b_route_qualified_compensation_review_v2_review_local_protocol as _review_local_protocol
import _b_route_qualified_compensation_review_v2_review_output_contract as _review_output_contract
import _b_route_qualified_compensation_review_v2_review_packet_and_bindings as _review_packet_and_bindings
import _b_route_qualified_compensation_review_v2_review_primitives as _review_primitives
import _b_route_qualified_compensation_review_v2_review_private_capture as _review_private_capture
import _b_route_qualified_compensation_review_v2_review_saved_evidence as _review_saved_evidence
import _b_route_qualified_compensation_review_v2_review_semantic_authentication as _review_semantic_authentication
from functools import partial as _bind_child
from _plan_mvg_runtime import _LiveModuleProxy

_OWNER = _LiveModuleProxy()
_OWNER.bind(globals())
import _planning_apply_journal as journal
import _b_route_adoption_review as review
import _b_route_qualified_compensation_materials_v2 as materials
import _b_route_qualified_history_router as original_host
import _b_route_compensation_review_profiles as profiles
import _b_route_published_history as published
import _b_route_qualified_compensation_review as previous_owner

SUBJECT=materials.SUBJECT
PROOF=materials.PREFIX+'proof.v2'
VERDICT=materials.PREFIX+'verdict.v2'
MODE='qualified_public_private.v2'
DELIVERY=materials.DELIVERY
CLAIM=materials.CLAIM
OUTPUT_RESERVE_TOKENS=2000
_ACTION=ContextVar('qualified_review_action',default=None)
_MINT=object()


def need(ok, expected, actual='qualified review mismatch'):
    return _review_primitives.need(_OWNER, ok, expected, actual)


def raw(value):
    return _review_primitives.raw(_OWNER, value)


def same(a,b):
    return _review_primitives.same(_OWNER, a, b)


@contextmanager
def action():
    yield from _review_primitives.action(_OWNER)


def selected(original):
    return _review_family_paths.selected(_OWNER, original)


def support_names():
    return _review_family_paths.support_names(_OWNER)


def labels():
    return _review_family_paths.labels(_OWNER)


class _SavedInputs:
    """Only actual same-read proof/support/schema/runtime may mint this scope.

    This grants access to ORIGINAL captured business bytes for reconstruction;
    it is not a historical/native approval and cannot be supplied as a dictionary.
    Final proof validation still rederives all real historical auth and materials.
    """
    __slots__=('root','subject','buffers','proof','refs','evidence','work')
    def __init__(self,key,root,subject,buffers,proof,refs,evidence,work):
        need(key is _MINT,'actual saved qualified input verifier')
        self.root,self.subject,self.buffers,self.proof,self.refs,self.evidence,self.work=root,subject,buffers,proof,refs,evidence,work


class SavedHistory:
    __slots__=('_root','_operation','_operation_raw','_inputs','_derived','_binding')
    def __init__(self,key,root,operation,operation_raw,inputs,derived):
        need(key is _MINT,'actual completely verified saved qualified owner only')
        self._root,self._operation,self._operation_raw=root,operation,operation_raw
        self._inputs,self._derived=inputs,derived
        self._binding={'schema_version':profiles.subject(inputs.subject).name('saved-history-auth'),
            'claim':'exact_new_qualified_saved_proof_and_private_captures',
            'operation_id':operation['operation_id'],'operation_raw_digest':codec.raw_digest(operation_raw),
            'frozen_digest':operation['frozen_digest'],'subject_digest':codec.canonical_digest(inputs.subject),
            'policy_identity':inputs.subject['policy_identity'],'proof_raw_digest':
                operation['frozen']['request']['host_review_ref']['raw_digest'],
            'materials_digest':inputs.proof['materials_digest'],'roles_digest':inputs.proof['roles_digest'],
            'presentation_digest':inputs.proof['presentation_digest'],
            'historical_auth_digest':inputs.proof['historical_auth_digest'],
            **({'segmented_requests_digest':inputs.proof['requests_digest']} if 'requests_digest' in inputs.proof
               else {'request_raw_digest':inputs.proof['request_raw_digest']}),'original_runtime':inputs.evidence,
            'files':deepcopy(inputs.refs)}
    def identity(self):return self._binding['subject_digest']
    def binding(self):return deepcopy(self._binding)
    def subject(self):return deepcopy(self._inputs.subject)
    def saved_inputs(self):return self._inputs
    def operation(self):return deepcopy(self._operation)
    def operation_raw(self):return self._operation_raw
    def files(self):
        home=review.location(self._operation['operation_id'])
        values={home+'/'+k:v for k,v in self._inputs.buffers.items()}
        from _b_route_compensation_segmented_execution import REPAIR_PROOF
        if self._inputs.proof['schema_version']==REPAIR_PROOF:
            for ref in self._inputs.refs:
                if ref['path'] not in values:
                    data=review.path(self._root,ref['path']).read_bytes()
                    need(codec.raw_digest(data)==ref['raw_digest'],'exact streamed repair historical support')
                    values[ref['path']]=data
        values[home+'/review.json']=raw(self._inputs.proof)
        return values
    def roles(self):
        home=review.location(self._operation['operation_id'])
        if 'requests_digest' in self._inputs.proof:
            from _b_route_compensation_segmented_execution import labels as segmented_labels
            names={k:b'' for k in self._inputs.buffers}
            from _b_route_compensation_segmented_execution import REPAIR_PROOF
            if self._inputs.proof['schema_version']==REPAIR_PROOF:
                for ref in self._inputs.refs:
                    need(ref['path'].startswith(home+'/'),'owned repair historical support path')
                    names[ref['path'][len(home)+1:]]=b''
            return {home+'/'+k:v for k,v in segmented_labels(names).items()}|{home+'/review.json':'host:proof'}
        return {home+'/'+k:v for k,v in labels().items()}
    def operation_view(self):
        s=self._inputs.subject
        # Complete new owner's public business semantics; exact full old raw
        # operation/frozen/request remain separately authenticated host evidence.
        return {'schema_version':profiles.subject(s).name('public-operation'),'claim':profiles.subject(s).claim,
            'operation_id':s['operation_id'],'operation_schema':self._operation['schema_version'],
            'operation_raw_digest':codec.raw_digest(self._operation_raw),'frozen_digest':self._operation['frozen_digest'],
            'request_raw_digest':self._operation['request_raw_digest'],'subject_digest':codec.canonical_digest(s),
            'request':deepcopy(s['request']),'allocations':deepcopy(s['preview']['allocations']),
            'scope_ids':deepcopy(s['preview']['scope_ids']),'targets':deepcopy(s['preview']['targets'])}
    def recheck(self):
        need(review.policy_identity()==self._inputs.subject['policy_identity'],'unchanged qualified saved owner policy')
        for ref in self._inputs.refs:
            need(codec.raw_digest(review.path(self._root,ref['path']).read_bytes())==ref['raw_digest'],
                 'unchanged exact saved qualified support',ref['path'])
        need(review.path(self._root,journal._operation_ref(self._operation['operation_id'])).read_bytes()==self._operation_raw,
             'same actual original operation raw')
        self._derived.recheck()
    def retained_graphs(self):
        return [self._inputs.subject,self._inputs.proof,self._derived.packet,self._binding]
    def retained_buffers(self):
        return list(self._inputs.buffers.values())+[self._operation_raw,self._derived.freeze_auth()]


def captured_source(root,subject,name,context=None):
    return _review_history_and_owner.captured_source(_OWNER, root, subject, name, context)


def history(root,original, *, profile=profiles.ORIGINAL, context=None):
    return _review_history_and_owner.history(_OWNER, root, original, profile=profile, context=context)


def original_review(snapshot,original, *, profile=profiles.ORIGINAL):
    return _review_history_and_owner.original_review(_OWNER, snapshot, original, profile=profile)


def read_subject(root,operation_id):
    return _review_packet_and_bindings.read_subject(_OWNER, root, operation_id)


def model_packet(root,subject, *, context=None):
    return _review_packet_and_bindings.model_packet(_OWNER, root, subject, context=context)


def bindings(subject,derived):
    return _review_packet_and_bindings.bindings(_OWNER, subject, derived)
_bindings_from_packet = _bind_child(_review_packet_and_bindings._bindings_from_packet, _OWNER)


def schema_from_bindings(subject,b):
    return _review_packet_and_bindings.schema_from_bindings(_OWNER, subject, b)


def verdict_schema(subject, *, root=None, packet=None):
    return _review_output_contract.verdict_schema(_OWNER, subject, root=root, packet=packet)


def check_verdict(subject,value, *, schema):
    return _review_output_contract.check_verdict(_OWNER, subject, value, schema=schema)


def prompt(subject, *, root=None, packet=None, delivery=None):
    return _review_output_contract.prompt(_OWNER, subject, root=root, packet=packet, delivery=delivery)


def artifacts(root,subject, *, packet=None,delivery=None):
    return _review_output_contract.artifacts(_OWNER, root, subject, packet=packet, delivery=delivery)
_protocol = _bind_child(_review_local_protocol._protocol, _OWNER)


def _inputs(root,subject, *, proof=None):
    return _review_local_protocol._inputs(_OWNER, root, subject, proof=proof)
_complete = _bind_child(_review_local_protocol._complete, _OWNER)


def produce_proof(root,operation_id):
    return _review_local_protocol.produce_proof(_OWNER, root, operation_id)
_verify_saved = _bind_child(_review_saved_evidence._verify_saved, _OWNER)


def verify_saved(root,request):
    return _review_saved_evidence.verify_saved(_OWNER, root, request)


def seal(root,operation_id,value):
    return _review_saved_evidence.seal(_OWNER, root, operation_id, value)


def bind_action(snapshot):
    return _review_saved_evidence.bind_action(_OWNER, snapshot)


def verify_semantic(root,subject, *, packet=None,buffers=None):
    return _review_semantic_authentication.verify_semantic(
        _OWNER, root, subject, packet=packet, buffers=buffers,
    )
_proof_shape = _bind_child(_review_semantic_authentication._proof_shape, _OWNER)
_auth_raw = _bind_child(_review_semantic_authentication._auth_raw, _OWNER)


class LegacyHistory:
    __slots__=('_root','_op','_raw','_subject','_files','_roles','_refs','_binding')
    def __init__(self,key,root,op,saved,refs):
        need(key is _MINT,'actual unchanged legacy verifier result')
        self._root,self._op=root,deepcopy(op)
        self._raw=review.path(root,journal._operation_ref(op['operation_id'])).read_bytes()
        self._subject,self._files,self._roles=saved['subject'],saved['files'],saved['roles']
        self._refs=refs
        proof=codec.strict_json_loads(self._files[op['frozen']['request']['host_review_ref']['path']])
        self._binding={'schema_version':materials.PREFIX+'legacy-history-auth.v1',
            'claim':'original_legacy_ticket_replayed_unchanged_by_its_original_verifier',
            'operation_id':op['operation_id'],'subject_digest':codec.canonical_digest(self._subject),
            'policy_identity':self._subject['policy_identity'],'operation_raw_digest':codec.raw_digest(self._raw),
            'frozen_digest':op['frozen_digest'],'original_proof':deepcopy(op['frozen']['request']['host_review_ref']),
            'original_runtime':deepcopy(proof['evidence']),'files':deepcopy(refs)}
    def identity(self):return self._binding['subject_digest']
    def binding(self):return deepcopy(self._binding)
    def subject(self):return deepcopy(self._subject)
    def operation(self):return deepcopy(self._op)
    def operation_raw(self):return self._raw
    def operation_view(self):return deepcopy(self._op)
    def files(self):return dict(self._files)
    def roles(self):return dict(self._roles)
    def saved_inputs(self):return self
    def recheck(self):
        need(self._subject['policy_identity']==review.policy_identity(),'unchanged strict legacy owner policy')
        for ref in self._refs:
            need(codec.raw_digest(review.path(self._root,ref['path']).read_bytes())==ref['raw_digest'],
                 'same actual legacy saved support',ref['path'])
        need(review.path(self._root,journal._operation_ref(self._op['operation_id'])).read_bytes()==self._raw,
             'same actual legacy original operation raw')
    def retained_graphs(self):return [self._subject,self._op,self._roles,self._binding]
    def retained_buffers(self):return list(self._files.values())+[self._raw]
_legacy_history = _bind_child(_review_legacy_history._legacy_history, _OWNER)


def qualified_capture_hint(subject):
    return _review_legacy_history.qualified_capture_hint(_OWNER, subject)


def family_for_snapshot(snapshot, *, profile=profiles.ORIGINAL):
    return _review_legacy_history.family_for_snapshot(_OWNER, snapshot, profile=profile)


def consider_legacy_authorities(snapshot,subject, *, profile=profiles.ORIGINAL):
    return _review_legacy_history.consider_legacy_authorities(_OWNER, snapshot, subject, profile=profile)
    # family_for_snapshot includes every actually captured qualified carrier's
    # native/review independence IDs; no private identifiers enter model view.


def _private_meta(handle,kind,role,data, *, profile=profiles.ORIGINAL):
    return _review_private_capture._private_meta(_OWNER, handle, kind, role, data, profile=profile)


def capture_files(snapshot, *, original, profile=profiles.ORIGINAL):
    """New subject only: complete inline semantics + exact private file refs.

    Old actual bytes are neither rewritten nor recursively base64 copied. This
    is not a compression witness: each referenced original is resolved through
    its real opaque owner again when consumed. Old v2 subjects remain unchanged.
    """
    return _review_private_capture.capture_files(_OWNER, snapshot, original=original, profile=profile)


def resolve_private_file(root,name,meta, *, context=None):
    return _review_private_capture.resolve_private_file(_OWNER, root, name, meta, context=context)


def restore_captured_files(root,subject, *, context=None):
    """Audit-only lossless logical capture reconstruction, no writes/approval."""
    return _review_private_capture.restore_captured_files(_OWNER, root, subject, context=context)
