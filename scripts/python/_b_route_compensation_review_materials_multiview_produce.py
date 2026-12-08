"""Multiview produce."""

from __future__ import annotations

def _mv_produce_transport_roundtrip(_owner, packet, work, buffers):
    """One real private snapshot, installed E, full D and all exact comparisons."""
    import _b_route_compact_literal as compact
    original, measured = _owner._ordered(packet, work, buffers=buffers, phase='transport.snapshot.ordered')
    digest = _owner._ordered_digest(original, measured[5], work, (measured,), (*buffers, measured[5]))
    # Reserve original input, private complete Packet1 and its immutable JSON
    # witness before cloning. No caller len/witness/approved flag is accepted.
    _owner._live(work, 'transport.snapshot.copy', (measured, measured), (*buffers, measured[5]))
    compact._syntax_preflight(original, work, json_only=True)
    work.spend(measured[0] + measured[1], phase='transport.snapshot.copy')
    snapshot = _owner.codec.strict_json_loads(original)
    _owner.validate(snapshot)
    held = (measured, measured)
    witness_buffers = (*buffers, measured[5])
    envelope = _owner._mv_transport_envelope(snapshot, digest, work, held, witness_buffers)
    envelope_json, envelope_metric = _owner._ordered(envelope, work, held, witness_buffers, 'transport.envelope.ordered')
    # Envelope is made only from this call's private snapshot/COW shells. Its
    # immutable witness and current private graph must both survive E unchanged.
    retained = _owner._live(work, 'transport.atomic.retained', (*held, envelope_metric),
        (*witness_buffers, envelope_metric[5], 2 * compact.MAX_ENCODED_BYTES))
    work.spend(20, phase='transport.atomic.retained_context')
    previous_retained = getattr(work, '_residual_retained', None)
    # Only this real owner's measured live graphs/raw buffers enter the context.
    # No wire length, caller approval or supplied witness authorizes a discount.
    work._residual_retained = retained
    try:
        body = compact._ATOMIC_PRODUCER(envelope, schema=compact.RESIDUAL_SCHEMA, work=work)
    finally:
        work._residual_retained = previous_retained  # Prepaid on every exit.
    _owner.require(type(body) is str, 'genuine producer completed a literal', type(body).__name__)
    restored, schema = compact._decode_complete(body, work, retained=retained)
    _owner.require(schema == compact.RESIDUAL_SCHEMA, compact.RESIDUAL_SCHEMA, schema)
    actual_buffers = (*witness_buffers, envelope_metric[5], 2 * compact.MAX_ENCODED_BYTES)
    checked_metrics = []
    work.spend(16, phase='transport.atomic.exact_metadata')
    for value in (restored, envelope):
        text, checked = _owner._ordered(value, work, (*held, envelope_metric, *checked_metrics), actual_buffers, 'transport.atomic.exact')
        if not checked_metrics:
            checked_metrics.append(checked)
        work.spend(len(text) + len(envelope_json), phase='transport.atomic.compare')
        _owner.require(text == envelope_json, 'complete envelope snapshot/current-input ordered equality', 'changed envelope')
        del text
    # Producer owns this canonical plan and D returned the identical envelope;
    # cold untrusted reads independently rederive it in _read_transport.
    retained_graphs = (*held, envelope_metric, checked_metrics[0])
    output, _ = _owner._mv_restore_transport_data(restored, work, retained_graphs, actual_buffers)
    text, output_metric = _owner._ordered(output, work, retained_graphs, actual_buffers, 'transport.packet.exact')
    work.spend(len(text) + len(original), phase='transport.packet.compare')
    _owner.require(text == original, 'complete original Packet1 ordered type-exact equality', 'changed packet')
    del text
    text, _ = _owner._ordered(packet, work, (*retained_graphs, output_metric), actual_buffers, 'transport.packet.current')
    work.spend(len(text) + len(original), phase='transport.packet.compare')
    _owner.require(text == original, 'complete original Packet1 current-input exact equality', 'changed packet')
    # The owned envelope's digest is frozen from original, D returned that exact
    # envelope, and output's complete ordered text equals original. This proves
    # its ordered digest as well, without a redundant second full packet hash.
    return body, output, measured


def _mv_cold_transport(_owner, body, work, buffers):
    """The original full compact D and canonical E, with owner live credits."""
    import _b_route_compact_literal as compact
    retained = _owner._live(work, 'transport.cold.retained', buffers=buffers)
    envelope, schema = compact._decode_complete(body, work, retained=retained)
    _owner.require(schema == compact.RESIDUAL_SCHEMA, compact.RESIDUAL_SCHEMA, schema)
    measured = compact._json_preflight(envelope, work)
    canonical_retained = _owner._live(work, 'transport.cold.canonical',
        (measured,), (*buffers, compact.MAX_ENCODED_BYTES))
    work.spend(20, phase='transport.cold.retained_context')
    previous_retained = getattr(work, '_residual_retained', None)
    work._residual_retained = canonical_retained
    try:
        canonical = compact._ATOMIC_PRODUCER(envelope, schema=compact.RESIDUAL_SCHEMA, work=work)
    finally:
        work._residual_retained = previous_retained  # Prepaid on every exit.
    _owner.require(type(canonical) is str, 'genuine canonical encoder completed text', type(canonical).__name__)
    work.spend(len(canonical) + len(body), phase='transport.cold.canonical_compare')
    _owner.require(canonical == body, 'full canonical compact-v4 transport body', 'noncanonical body')
    return _owner._mv_read_transport(envelope, work, (*buffers, compact.MAX_ENCODED_BYTES))
