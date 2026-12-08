"""Qualified json views."""

from __future__ import annotations

def _json_views(_owner, snapshot, w, metrics, buffers):
    """Transform complete byte-exact JSON2 objects using the existing COW owner."""
    original, metric = _owner.accounting._ordered(snapshot,w,metrics,buffers,'segment.views.original')
    documents=snapshot['materials']['documents']
    meta=_owner.accounting._mv_metadata(w,len(documents),(*metrics,metric),(*buffers,metric[5]),
                                'segment.views.metadata')
    views,replacements,parsed_metrics=[],[],[]
    for index,node in enumerate(documents):
        w.spend(32,phase='segment.views.select')
        text=node['text']
        if not text.startswith(('{\n','{}\n')):continue
        size=_owner.compact._utf8_size(text,w)
        try:nodes=_owner.compact._syntax_preflight(text,w,json_only=True)
        except ValueError as error:
            # Only malformed source syntax is literal prose. Resource/work
            # refusals must propagate rather than become an optional view miss.
            if str(error).startswith(('Unsupported ','Unbalanced ','Unterminated ')):continue
            raise
        bound=_owner.compact._metric(6*size+32*nodes+2,nodes,_owner.compact.MAX_DEPTH,
                              phase='segment.views.parse.bound')
        held=(*metrics,metric,meta,*parsed_metrics)
        _owner.accounting._live(w,'segment.views.parse',(*held,bound),(*buffers,metric[5],size))
        w.spend(size+nodes,phase='segment.views.parse')
        try:value=_owner.codec.strict_json_loads(text.encode('utf-8'))
        except (_owner.codec.CodecError,_owner.codec.CodecError):continue
        if type(value) is not dict:
            del value
            continue
        vm=_owner.compact._json_preflight(value,w)
        if not _owner.accounting._json2_equals(value,text,w,(*held,vm),(*buffers,metric[5])):
            del value
            continue
        parsed_metrics.append(vm)
        replacements.append((index,{'json2_view':len(views)}))
        views.append({'document':index,'value':value})
        del value
    core=_owner.accounting._mv_core_with_texts(snapshot,replacements,w,
        (*metrics,metric,meta,*parsed_metrics),(*buffers,metric[5])) if views else snapshot
    digest=_owner.accounting._ordered_digest(original,metric[5],w,(*metrics,metric,meta,*parsed_metrics),buffers)
    return {'schema_version':_owner.JSON_VIEWS,'ordered_packet_digest':digest,
            'packet_core':core,'views':views}


def _restore_json_views(_owner, envelope, w, metrics, buffers):
    _owner.shape(envelope,('schema_version','ordered_packet_digest','packet_core','views'),'explicit complete JSON2 views')
    _owner.need(envelope['schema_version']==_owner.JSON_VIEWS and type(envelope['views']) is list,'exact JSON2 view version/list')
    packet=envelope['packet_core'];documents=packet['materials']['documents']
    em=_owner.compact._json_preflight(envelope,w)
    _owner.need(len(envelope['views'])<=len(documents),'bounded complete view count')
    meta=_owner.accounting._mv_metadata(w,len(envelope['views']),(*metrics,em),buffers,'segment.views.restore.metadata')
    replacements,retained_text_bound=[],0
    previous=-1
    for ordinal,row in enumerate(envelope['views']):
        w.spend(128,phase='segment.views.restore.row')
        _owner.shape(row,('document','value'),'exact JSON2 view row')
        index=row['document']
        _owner.need(type(index) is int and previous<index<len(documents),'unique ordered existing JSON2 document index')
        previous=index;node=documents[index];placeholder=node['text']
        _owner.need(type(placeholder) is dict and set(placeholder)=={'json2_view'}
             and type(placeholder['json2_view']) is int and placeholder['json2_view']==ordinal
             and type(row['value']) is dict,'exact placeholder and complete JSON object')
        _owner.need(type(node['raw_bytes']) is int and 0<=node['raw_bytes']<=_owner.compact.MAX_ENCODED_BYTES,'bounded original document size')
        text,data,bound=_owner.accounting._json2(row['value'],w,(*metrics,em,meta),(*buffers,retained_text_bound))
        w.spend(len(data)+32,phase='segment.views.restore.raw_digest')
        _owner.need(len(data)==node['raw_bytes'] and _owner.codec.raw_digest(data)==node['raw_digest'],'byte-exact original JSON2 document')
        _owner.accounting._live(w,'segment.views.restore.text_cache',(*metrics,em,meta),
                         (*buffers,retained_text_bound,6*bound+2,len(data)))
        retained_text_bound+=6*bound+2
        replacements.append((index,text))
        del text,data
    restored=_owner.accounting._mv_core_with_texts(packet,replacements,w,(*metrics,em,meta),
        (*buffers,retained_text_bound)) if replacements else packet
    text,rm=_owner.accounting._ordered(restored,w,(*metrics,em,meta),(*buffers,retained_text_bound),
                               'segment.views.restored.digest')
    digest=_owner.accounting._ordered_digest(text,rm[5],w,(*metrics,em,meta,rm),(*buffers,retained_text_bound))
    _owner.need(digest==envelope['ordered_packet_digest'],'complete original ordered packet digest')
    return restored
