"""Transport public."""

from __future__ import annotations

def read_prompt(_owner, prompt, *, work):
    """Read explicit v1/v3, v2/v4 or v3/transport.v1/v4; never fall back."""
    import _b_route_compact_literal as compact
    work = compact._work(work)
    try:
        _owner.require(type(prompt) is str, 'complete versioned delivery text', type(prompt).__name__)
        prompt_bytes = compact._encoded_preflight(prompt, work)
        work.spend(len(prompt), phase='compensation.delivery.frame_scan')
        boundary = prompt.find('\n')
        _owner.require(boundary > 0, 'one delivery header and complete literal body', 'missing boundary')
        _owner._live(work, 'transport.frame.copy', buffers=(2 * prompt_bytes,))
        work.spend(len(prompt), phase='compensation.delivery.frame_copy')
        header, body = prompt[:boundary], prompt[boundary + 1:]
        current = compact._join([_owner.DELIVERY, ' '], work)
        previous = compact._join([_owner.V2_DELIVERY, ' '], work)
        legacy = compact._join([_owner.LEGACY_DELIVERY, ' '], work)
        work.spend(len(current) + len(previous) + len(legacy) + 8)
        transport = False
        if header.startswith(current):
            start, schema, transport = current, compact.RESIDUAL_SCHEMA, True
            end = compact._join([' ', _owner.TRANSPORT_INSTRUCTION, ' ', compact.instruction(schema)], work)
        elif header.startswith(previous):
            start, schema = previous, compact.RESIDUAL_SCHEMA
            end = compact._join([' ', compact.instruction(schema)], work)
        elif header.startswith(legacy):
            start, schema = legacy, compact.ATOM_SCHEMA
            end = compact._join([' ', compact.instruction(schema)], work)
        else:
            _owner.require(False, 'explicit known delivery version', 'unknown marker')
        work.spend(len(start) + len(end))
        _owner.require(header.startswith(start) and header.endswith(end), 'matched delivery and complete versioned decoder', 'mixed header')
        work.spend(len(header))
        instruction = header[len(start):-len(end)]
        work.spend(3 * len(instruction))
        _owner.require(instruction and instruction == instruction.strip() and '\r' not in instruction,
                'nonempty canonical one-line owner instruction', 'invalid instruction')
        prefix = compact._join(['{', compact._repr('schema_version', work), ':', compact._repr(schema, work), ','], work)
        work.spend(len(prefix))
        _owner.require(body.startswith(prefix), 'exact delivery-selected canonical body', 'unknown or mixed literal version')
        if transport:
            # Header/body together partition the copied prompt. Their combined
            # raw-buffer bound is at most two complete prompt UTF-8 lengths.
            return _owner._cold_transport(body, work, (2 * prompt_bytes,))
        return _owner.validate(compact.loads(body, work=work))
    except _owner.codec.CodecError:
        raise
    except (ValueError, SyntaxError, RecursionError, UnicodeError) as error:
        _owner.require(False, 'complete direct delivery within unchanged codec limits', str(error), _owner.codec.ReasonCode.INVALID_ARGUMENT)


def render(_owner, instruction, packet, *, work):
    """One fixed owner envelope and original account for the complete round trip."""
    import _b_route_compact_literal as compact
    work = compact._work(work)
    try:
        _owner.require(type(instruction) is str, 'one-line owner instruction', type(instruction).__name__)
        work.spend(4 * len(instruction))
        _owner.require(instruction and instruction == instruction.strip() and '\n' not in instruction and '\r' not in instruction,
                'nonempty canonical one-line owner instruction', 'invalid instruction')
        fixed = (_owner.DELIVERY, ' ', ' ', _owner.TRANSPORT_INSTRUCTION, ' ', compact.instruction(compact.RESIDUAL_SCHEMA))
        work.spend(len(fixed) + sum(len(part) for part in fixed), phase='transport.header.fixed')
        header_bytes = sum(len(part) for part in fixed) + compact._utf8_size(instruction, work)
        if header_bytes > compact.MAX_ENCODED_BYTES:
            raise ValueError('Compact encoded bytes exceed ' + compact.RESOURCE_POLICY)
        body, restored, original_metric = _owner._produce_transport_roundtrip(packet, work=work, buffers=(2 * header_bytes,))
        # Original Packet1 validation, immutable snapshot equality and current
        # input exact checks completed inside the private genuine E+D adapter.
        del restored
        _owner._live(work, 'transport.render.frame', (original_metric,),
              (2 * header_bytes, 2 * compact.MAX_ENCODED_BYTES))
        header = compact._join([_owner.DELIVERY, ' ', instruction, ' ', _owner.TRANSPORT_INSTRUCTION, ' ',
                               compact.instruction(compact.RESIDUAL_SCHEMA)], work)
        rendered = compact._join([header, '\n', body], work)
        compact._encoded_preflight(rendered, work)
        return rendered
    except _owner.codec.CodecError:
        raise
    except (ValueError, SyntaxError, RecursionError, UnicodeError) as error:
        _owner.require(False, 'complete materials within unchanged codec resource limits', str(error), _owner.codec.ReasonCode.INVALID_ARGUMENT)
