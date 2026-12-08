"""Qualified prompt decoder."""

from __future__ import annotations

def _read_prompt(_owner, prompt, *, work, json_views):
    w=_owner.compact._work(work)
    size=_owner.compact._encoded_preflight(prompt,w)
    w.spend(len(prompt),phase='qualified.cold.frame')
    split=prompt.find('\n')
    _owner.need(split>0,'explicit qualified header and full body')
    marker=prompt[:split].split(' ',1)[0]
    if json_views:
        _owner.need(marker==_owner.SEGMENT_DELIVERY,'explicit segment input marker; no old delivery alias')
        profile=_owner.profiles.PUBLISHED
    else:profile=_owner.profiles.select('delivery',marker)
    expected=_owner._header(profile,json_views)
    w.spend(len(expected)+len(prompt),phase='qualified.cold.header')
    _owner.need(prompt[:split]==expected,'exact new delivery/claim/decoder; no legacy fallback')
    body=prompt[split+1:]
    retained=_owner.accounting._live(w,'qualified.cold.input',buffers=(2*size,))
    packet,schema=_owner.compact._decode_complete(body,w,retained=retained)
    _owner.need(schema==_owner.compact.RESIDUAL_SCHEMA,'explicit unchanged compact-v4 body grammar')
    metric=_owner.compact._json_preflight(packet,w)
    held=_owner.accounting._live(w,'qualified.cold.canonical',(metric,),
                          (2*size,_owner.compact.MAX_ENCODED_BYTES))
    previous=getattr(w,'_residual_retained',None);w._residual_retained=held
    try:canonical=_owner.compact._ATOMIC_PRODUCER(packet,schema=schema,work=w)
    finally:w._residual_retained=previous
    w.spend(len(canonical)+len(body),phase='qualified.cold.canonical.compare')
    _owner.need(canonical==body,'complete genuine canonical E(D(body)) equality')
    if json_views:
        envelope=packet
        packet=_owner._restore_json_views(envelope,w,buffers=(2*size,size))
        pm=_owner.compact._json_preflight(packet,w)
        expected=_owner._json_views(packet,w,(metric,pm),(2*size,size))
        xm=_owner.compact._json_preflight(expected,w)
        left,lm=_owner.accounting._ordered(envelope,w,(metric,pm,xm),(2*size,size),
                                    'segment.cold.envelope')
        right,_=_owner.accounting._ordered(expected,w,(metric,pm,xm,lm),(2*size,size,lm[5]),
                                     'segment.cold.canonical_views')
        w.spend(len(left)+len(right),phase='segment.cold.canonical_views.compare')
        _owner.need(left==right,'complete deterministic JSON2 view selection; no alternate segment representation')
        del envelope,expected,left,right
        metric=_owner.compact._json_preflight(packet,w)
    _owner.need(_owner.profiles.packet(packet) is profile,'same explicit delivery and packet profile')
    _owner.accounting._live(w,'qualified.cold.validation',(metric,),
                     (2*size,_owner.compact.MAX_ENCODED_BYTES,2*metric[5]))
    return _owner.validate(packet,work=w)
