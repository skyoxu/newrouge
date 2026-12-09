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


def read_prompt(_owner, prompt, *, work):
    try:return _owner._read_prompt(prompt,work=work)
    except _owner.codec.CodecError:raise
    except (ValueError,TypeError,KeyError,IndexError,UnicodeError,RecursionError) as error:
        _owner.need(False,'complete canonical qualified cold read within unchanged codec limits',type(error).__name__)
