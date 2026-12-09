"""Qualified public entrypoints."""

from __future__ import annotations

def validate(_owner, packet, *, work):
    try:return _owner._validate(packet,work=work)
    except _owner.codec.CodecError:raise
    except (ValueError,TypeError,KeyError,IndexError,UnicodeError,RecursionError) as error:
        _owner.need(False,'complete closed qualified public/private packet',type(error).__name__)


def render(_owner, derived):
    try:return _owner._render(derived)
    except _owner.codec.CodecError:raise
    except (ValueError,TypeError,KeyError,IndexError,UnicodeError,RecursionError) as error:
        _owner.need(False,'complete qualified material action within unchanged codec limits',type(error).__name__)


def render_segment_input(_owner, derived):
    """Offline explicit segment transport; no single-request proof consumer."""
    return _owner._render(derived,json_views=True)


def read_segment_input(_owner, prompt, *, work):
    return _owner._read_prompt(prompt,work=work,json_views=True)


def read_prompt(_owner, prompt, *, work):
    try:return _owner._read_prompt(prompt,work=work)
    except _owner.codec.CodecError:raise
    except (ValueError,TypeError,KeyError,IndexError,UnicodeError,RecursionError) as error:
        _owner.need(False,'complete canonical qualified cold read within unchanged codec limits',type(error).__name__)
