"""Multiview public."""

from __future__ import annotations

def render_multi_view(_owner, instruction, packet, *, work):
    """One fixed owner envelope and original account for the complete round trip."""
    import _b_route_compact_literal as compact
    work = compact._work(work)
    try:
        _owner.require(type(instruction) is str, 'one-line owner instruction', type(instruction).__name__)
        work.spend(4 * len(instruction))
        _owner.require(instruction and instruction == instruction.strip() and '\n' not in instruction and '\r' not in instruction,
                'nonempty canonical one-line owner instruction', 'invalid instruction')
        fixed = (_owner.MULTIVIEW_DELIVERY, ' ', ' ', _owner.MULTIVIEW_INSTRUCTION, ' ', compact.instruction(compact.RESIDUAL_SCHEMA))
        work.spend(len(fixed) + sum(len(part) for part in fixed), phase='transport.header.fixed')
        header_bytes = sum(len(part) for part in fixed) + compact._utf8_size(instruction, work)
        if header_bytes > compact.MAX_ENCODED_BYTES:
            raise ValueError('Compact encoded bytes exceed ' + compact.RESOURCE_POLICY)
        body, restored, original_metric = _owner._mv_produce_transport_roundtrip(packet, work=work, buffers=(2 * header_bytes,))
        # Original Packet1 validation, immutable snapshot equality and current
        # input exact checks completed inside the private genuine E+D adapter.
        del restored
        _owner._live(work, 'transport.render.frame', (original_metric,),
              (2 * header_bytes, 2 * compact.MAX_ENCODED_BYTES))
        header = compact._join([_owner.MULTIVIEW_DELIVERY, ' ', instruction, ' ', _owner.MULTIVIEW_INSTRUCTION, ' ',
                               compact.instruction(compact.RESIDUAL_SCHEMA)], work)
        rendered = compact._join([header, '\n', body], work)
        compact._encoded_preflight(rendered, work)
        return rendered
    except _owner.codec.CodecError:
        raise
    except (ValueError, SyntaxError, RecursionError, UnicodeError) as error:
        _owner.require(False, 'complete materials within unchanged codec resource limits', str(error), _owner.codec.ReasonCode.INVALID_ARGUMENT)


def read_prompt_multi_view(_owner, prompt, *, work):
    """Explicit new delivery only. Never reinterpret any old header/body."""
    import _b_route_compact_literal as compact
    work = compact._work(work)
    try:
        _owner.require(type(prompt) is str, 'complete multiview delivery text', type(prompt).__name__)
        prompt_bytes = compact._encoded_preflight(prompt, work)
        work.spend(len(prompt), phase='compensation.delivery.frame_scan')
        boundary = prompt.find('\n')
        _owner.require(boundary > 0, 'one multiview header and complete body', 'missing boundary')
        _owner._live(work, 'transport.frame.copy', buffers=(2 * prompt_bytes,))
        work.spend(len(prompt), phase='compensation.delivery.frame_copy')
        header, body = prompt[:boundary], prompt[boundary + 1:]
        start = compact._join([_owner.MULTIVIEW_DELIVERY, ' '], work)
        end = compact._join([' ', _owner.MULTIVIEW_INSTRUCTION, ' ', compact.instruction(compact.RESIDUAL_SCHEMA)], work)
        work.spend(len(start) + len(end))
        _owner.require(header.startswith(start) and header.endswith(end), 'exact explicit multiview header', 'mixed version')
        work.spend(len(header))
        instruction = header[len(start):-len(end)]
        work.spend(3 * len(instruction))
        _owner.require(instruction and instruction == instruction.strip() and '\r' not in instruction,
                'canonical one-line owner instruction', 'invalid instruction')
        prefix = compact._join(['{', compact._repr('schema_version', work), ':',
                                compact._repr(compact.RESIDUAL_SCHEMA, work), ','], work)
        work.spend(len(prefix))
        _owner.require(body.startswith(prefix), 'exact unchanged compact-v4 body grammar', 'mixed literal version')
        return _owner._mv_cold_transport(body, work, (2 * prompt_bytes,))
    except _owner.codec.CodecError:
        raise
    except (ValueError, SyntaxError, RecursionError, UnicodeError) as error:
        _owner.require(False, 'complete multiview materials within unchanged resource limits', str(error),
                _owner.codec.ReasonCode.INVALID_ARGUMENT)
