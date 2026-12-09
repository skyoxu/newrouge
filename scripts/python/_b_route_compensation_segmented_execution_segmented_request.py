"""Segmented request."""

from __future__ import annotations

def _request(_owner, subject, packet, plan, node, base, completed):
    prefix=_owner._prefix(completed)
    parents=[{'node_id':r['node_id'],'result_digest':r['result_digest'],'verdict':r['verdict']}
             for r in completed if r['node_id'] in node['dependencies']]
    context = _owner._node_context(plan, node, prefix, parents)
    prompt=base+'\n\nCLI NODE CONTEXT (data):\n'+_owner.review.text(context)
    schema=_owner._schema(subject,packet,plan,node,prefix)
    # Match the shared segmented renderer: admission binds the full logical
    # RPC container, including escaping and the outer output_schema field.
    request=_owner.review.text({'prompt':_owner._frame(prompt,schema),'output_schema':schema})
    report=_owner.request_measurement(request,max_bytes=_owner.MAX_REQUEST_BYTES,max_input_tokens=_owner.CONTEXT_TOKEN_LIMIT,reserved_tokens=_owner.RESERVE)
    try:_owner._measurement(report,request,_owner.RESERVE)
    except ValueError as error:
        _owner.review.require(False,'each complete node input<=70000 and input+reserve<=96000',
            {'node_id':node['node_id'],'reason':str(error),'measurement':report},_owner.codec.ReasonCode.INVALID_ARGUMENT)
    return prompt,schema,request,report
