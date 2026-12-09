"""Deterministic semantic materials and owner-derived evidence roles.

The full host subject is never rewritten. Historical protocol/rendered carriers
remain mandatory host evidence; historical semantics travel once in this DAG.
This module allocates nothing, reads no filesystem and grants no approval.
"""
import base64
from copy import deepcopy

import _b_route_codec as codec
import _b_route_compensation_review_materials_execution_validation as _execution_validation
import _b_route_compensation_review_materials_multiview_metering_and_views as _multiview_metering_and_views
import _b_route_compensation_review_materials_multiview_produce as _multiview_produce
import _b_route_compensation_review_materials_multiview_public as _multiview_public
import _b_route_compensation_review_materials_multiview_restore as _multiview_restore
import _b_route_compensation_review_materials_multiview_shape as _multiview_shape
import _b_route_compensation_review_materials_semantic_derivation as _semantic_derivation
import _b_route_compensation_review_materials_semantic_packet_validation as _semantic_packet_validation
import _b_route_compensation_review_materials_transport_metering as _transport_metering
import _b_route_compensation_review_materials_transport_ordered_json as _transport_ordered_json
import _b_route_compensation_review_materials_transport_packet_views as _transport_packet_views
import _b_route_compensation_review_materials_transport_produce as _transport_produce
import _b_route_compensation_review_materials_transport_public as _transport_public
import _b_route_compensation_review_materials_transport_restore as _transport_restore
import _b_route_compensation_review_materials_transport_shape as _transport_shape
import _b_route_compensation_review_materials_transport_source_relations as _transport_source_relations
from functools import partial as _bind_child
from _plan_mvg_runtime import _LiveModuleProxy

_OWNER = _LiveModuleProxy()
_OWNER.bind(globals())
import _b_route_records as records
from _b_route_record_owners import OWNERS, resolve_owned_ref
import _planning_apply_journal as journal

MATERIALS = 'newrouge.b-route-compensation-review-materials.v1'
ROLES = 'newrouge.b-route-compensation-review-roles.v1'
PRESENTATION = 'newrouge.b-route-compensation-review-presentation.v1'
PACKET = 'newrouge.b-route-compensation-review-packet.v1'
CLAIM = 'complete_semantic_materials_with_owner_verified_host_evidence'
COMP_SUBJECT = 'newrouge.b-route-compensation-review-subject.v2'
OLD_SUBJECT = 'newrouge.b-route-adoption-review-subject.v1'
HOST_ROLES = frozenset({'host:subject', 'host:prompt', 'host:request', 'host:schema',
    'host:execution', 'host:output', 'host:proof', 'host:materials', 'host:roles', 'host:presentation'})
SEMANTIC_ROLES = frozenset({'semantic:formal_record', 'semantic:catalog_graph', 'semantic:task_join',
    'semantic:original_operation', 'semantic:original_target', 'semantic:declared_source',
    'semantic:manifest_source', 'semantic:retained_source'})
TASKS = ('.taskmaster/tasks/tasks.json', '.taskmaster/tasks/tasks_back.json',
         '.taskmaster/tasks/tasks_gameplay.json')


def require(condition, expected, actual, code=codec.ReasonCode.IDENTITY_UNPROVABLE):
    return _execution_validation.require(_OWNER, condition, expected, actual, code)


def shape(value, fields, label):
    return _execution_validation.shape(_OWNER, value, fields, label)


def derive(subject, *, verify_review, checks):
    """Build from complete subjects and a mandatory original-owner verifier.

    verify_review(original_operation) returns that owner's checked subject,
    exact support byte map and roles. A path spelling alone never creates a
    host-only role. Callers cannot supply role overrides.
    """
    return _semantic_derivation.derive(_OWNER, subject, verify_review=verify_review, checks=checks)


def validate(packet):
    """Closed auxiliary packet; caller also compares to owner derivation."""
    return _semantic_packet_validation.validate(_OWNER, packet)


LEGACY_DELIVERY = 'newrouge.b-route-compensation-review-delivery.v1'
DELIVERY = 'newrouge.b-route-compensation-review-delivery.v2'



TRANSPORT = 'newrouge.b-route-compensation-review-transport.v1'
PLACEHOLDER = 'newrouge.b-route-compensation-json2-placeholder.v1'
VIEW_KIND = 'original-operation-json2-lf.v1'
V2_DELIVERY = DELIVERY
DELIVERY = 'newrouge.b-route-compensation-review-delivery.v3'
TRANSPORT_INSTRUCTION = (
    'The compact body restores schema_version ' + TRANSPORT + '. '
    'packet_core contains the complete original Packet1 except at most one explicit placeholder. '
    'Each original-operation-json2-lf.v1 view names an internal source path and destination path. '
    'The COMPLETE source operation object is printed in packet_core. Restore its original JSON '
    'keys, types, insertion order and every value first. Serialize that complete object as JSON '
    'with ensure_ascii=False, indent=2, default separators, allow_nan=False and exactly one final LF; '
    'replace only the declared placeholder text with that exact string. No source, audit field '
    'or semantic obligation is omitted. Use ALL reconstructed Packet1 materials and history. '
    'The original_packet_ordered_digest is host-checked integrity metadata, not hidden source; '
    'do not compute hashes or reproduce the transport in your answer.'
)


def _live(work, phase, metrics=(), buffers=()):
    """Reserve actual owner-held graphs/raw buffers before the next allocation."""
    return _transport_metering._live(_OWNER, work, phase, metrics, buffers)


def _ordered(value, work, metrics=(), buffers=(), phase='transport.ordered'):
    return _transport_metering._ordered(_OWNER, value, work, metrics, buffers, phase)


def _ordered_digest(text, bound, work, metrics=(), buffers=()):
    return _transport_metering._ordered_digest(_OWNER, text, bound, work, metrics, buffers)


def _json2(source, work, metrics=(), buffers=()):
    """Bound the real source graph before formatting or allocating UTF-8."""
    return _transport_ordered_json._json2(_OWNER, source, work, metrics, buffers)


def _json2_equals(source, target, work, metrics=(), buffers=()):
    return _transport_ordered_json._json2_equals(_OWNER, source, target, work, metrics, buffers)
_source_relations = _bind_child(_transport_source_relations._source_relations, _OWNER)
_view_row = _bind_child(_transport_source_relations._view_row, _OWNER)


def _select_view(packet, work, metrics=(), buffers=()):
    return _transport_source_relations._select_view(_OWNER, packet, work, metrics, buffers)
_shell = _bind_child(_transport_packet_views._shell, _OWNER)


def _core_with_text(packet, document_index, text, work, metrics=(), buffers=()):
    return _transport_packet_views._core_with_text(
        _OWNER, packet, document_index, text, work, metrics, buffers,
    )


def _transport_envelope(packet, digest, work, metrics=(), buffers=()):
    return _transport_packet_views._transport_envelope(_OWNER, packet, digest, work, metrics, buffers)
_transport_shape = _bind_child(_transport_shape._transport_shape, _OWNER)


def _restore_transport_data(envelope, work, metrics=(), buffers=()):
    """Restore/validate Packet1; both callers separately prove its ordered identity."""
    return _transport_restore._restore_transport_data(_OWNER, envelope, work, metrics, buffers)


def _read_transport(envelope, work, buffers=()):
    return _transport_restore._read_transport(_OWNER, envelope, work, buffers)


def _produce_transport_roundtrip(packet, work, buffers=()):
    """One real private snapshot, installed E, full D and all exact comparisons."""
    return _transport_produce._produce_transport_roundtrip(_OWNER, packet, work, buffers)


def _cold_transport(body, work, buffers=()):
    """The original full compact D and canonical E, with owner live credits."""
    return _transport_produce._cold_transport(_OWNER, body, work, buffers)


def read_prompt(prompt, *, work=None):
    """Read explicit v1/v3, v2/v4 or v3/transport.v1/v4; never fall back."""
    return _transport_public.read_prompt(_OWNER, prompt, work=work)


def render(instruction, packet, *, work=None):
    """One fixed owner envelope and original account for the complete round trip."""
    return _transport_public.render(_OWNER, instruction, packet, work=work)


# Explicit new delivery: existing delivery/transport/compact writers above are
# unchanged. These helpers are private to this new producer/consumer lane.
MULTIVIEW_DELIVERY = 'newrouge.b-route-compensation-review-delivery.v4'
MULTIVIEW_TRANSPORT = 'newrouge.b-route-compensation-review-transport.v2'
MULTIVIEW_PLACEHOLDER = 'newrouge.b-route-compensation-json2-placeholder.v2'
MULTIVIEW_INSTRUCTION = (
    'The compact body restores schema_version ' + MULTIVIEW_TRANSPORT + '. '
    'packet_core contains the complete original Packet1 with explicit versioned text placeholders. '
    'Every original-operation-json2-lf.v1 view names one complete printed internal operation source '
    'and one document-text destination; view ordinals bind distinct destinations. Restore ALL '
    'complete source objects, original JSON keys, types, insertion order and every value first. '
    'Serialize each whole source as JSON with ensure_ascii=False, indent=2, default separators, '
    'allow_nan=False and exactly one final LF. Replace only that view ordinal\'s declared '
    'placeholder with the exact resulting text. Sources are inside frames, destinations inside '
    'documents; no view reads another view\'s destination. All raw byte counts/digests, roles, '
    'owners, files, every historical frame and semantic obligation remain present. Use ALL '
    'reconstructed Packet1 materials and history, not summaries. original_packet_ordered_digest '
    'is host-checked integrity metadata, not hidden source. Do not compute hashes or reproduce '
    'the transport in your answer.'
)


def _mv_metadata(work, count, metrics=(), buffers=(), phase='multiview.metadata'):
    """Pre-reserve bounded new refs/maps/rows/COW metadata, not a heap claim."""
    return _multiview_metering_and_views._mv_metadata(_OWNER, work, count, metrics, buffers, phase)


def _mv_relation_reservation(packet, work, metrics=(), buffers=(), phase='multiview.relations.live'):
    """Reserve the full relation index BEFORE the original helper allocates.

    D/F/E are actual current array lengths, never eligible-pair counts or wire
    witnesses. Existing owner metrics already retain the full referenced graph;
    this bound covers new dict/set/list/tuple/int/path and UTF8 metadata only.
    """
    return _multiview_metering_and_views._mv_relation_reservation(
        _OWNER, packet, work, metrics, buffers, phase,
    )


def _mv_select_views(packet, work, metrics=(), buffers=()):
    return _multiview_metering_and_views._mv_select_views(_OWNER, packet, work, metrics, buffers)


def _mv_core_with_texts(packet, replacements, work, metrics=(), buffers=()):
    """One ordered COW batch. Retained new text/marker allocations are prepaid."""
    return _multiview_metering_and_views._mv_core_with_texts(
        _OWNER, packet, replacements, work, metrics, buffers,
    )


def _mv_transport_envelope(packet, digest, work, metrics=(), buffers=()):
    return _multiview_metering_and_views._mv_transport_envelope(
        _OWNER, packet, digest, work, metrics, buffers,
    )


def _mv_transport_shape(envelope, work, metrics=(), buffers=()):
    return _multiview_shape._mv_transport_shape(_OWNER, envelope, work, metrics, buffers)


def _mv_restore_transport_data(envelope, work, metrics=(), buffers=()):
    return _multiview_restore._mv_restore_transport_data(_OWNER, envelope, work, metrics, buffers)


def _mv_read_transport(envelope, work, buffers=()):
    return _multiview_restore._mv_read_transport(_OWNER, envelope, work, buffers)


def _mv_produce_transport_roundtrip(packet, work, buffers=()):
    """One real private snapshot, installed E, full D and all exact comparisons."""
    return _multiview_produce._mv_produce_transport_roundtrip(_OWNER, packet, work, buffers)


def _mv_cold_transport(body, work, buffers=()):
    """The original full compact D and canonical E, with owner live credits."""
    return _multiview_produce._mv_cold_transport(_OWNER, body, work, buffers)


def render_multi_view(instruction, packet, *, work=None):
    """One fixed owner envelope and original account for the complete round trip."""
    return _multiview_public.render_multi_view(_OWNER, instruction, packet, work=work)


def read_prompt_multi_view(prompt, *, work=None):
    """Explicit new delivery only. Never reinterpret any old header/body."""
    return _multiview_public.read_prompt_multi_view(_OWNER, prompt, work=work)
