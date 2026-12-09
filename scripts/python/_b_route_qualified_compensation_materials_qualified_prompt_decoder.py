"""Qualified prompt decoder."""

from __future__ import annotations

def _read_prompt(_owner, prompt, *, work):
    w=_owner.compact._work(work)
    size=_owner.compact._encoded_preflight(prompt,w)
    w.spend(len(prompt),phase='qualified.cold.frame')
    split=prompt.find('\n')
    _owner.need(split>0,'explicit qualified header and full body')
    expected=_owner.DELIVERY+' '+_owner.INSTRUCTION+' '+_owner.compact.instruction(_owner.compact.RESIDUAL_SCHEMA)
    w.spend(len(expected)+len(prompt),phase='qualified.cold.header')
    _owner.need(prompt[:split]==expected,'exact new delivery/claim/decoder; no legacy fallback')
    body=prompt[split+1:]
    retained=_owner.accounting._live(w,'qualified.cold.input',buffers=(2*size,))
    packet,schema=_owner.compact._decode_complete(body,w,retained=retained)
    _owner.need(schema==_owner.compact.RESIDUAL_SCHEMA,'explicit unchanged compact-v4 body grammar')
    metric=_owner.compact._json_preflight(packet,w)
    held=_owner.accounting._live(w,'qualified.cold.canonical',(metric,),(2*size,_owner.compact.MAX_ENCODED_BYTES))
    previous=getattr(w,'_residual_retained',None);w._residual_retained=held
    try:canonical=_owner.compact._ATOMIC_PRODUCER(packet,schema=schema,work=w)
    finally:w._residual_retained=previous
    w.spend(len(canonical)+len(body),phase='qualified.cold.canonical.compare')
    _owner.need(canonical==body,'complete genuine canonical E(D(body)) equality')
    _owner.accounting._live(w,'qualified.cold.validation',(metric,),(2*size,_owner.compact.MAX_ENCODED_BYTES,2*metric[5]))
    return _owner.validate(packet,work=w)
