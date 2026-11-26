"""Audit of a session: which tools it used and whether any tool call touched a path outside its folder.

A valid session reads only its own folder and writes at most its answer file there. The audit lists every path that
appears in a tool call and lies outside the session folder, so that a session which read anything else can be discarded.
"""
import os
import re
from collections import Counter

from .agent import events

# absolute paths, home-relative paths and paths that climb out of the working directory
_PATH = re.compile(r'(?<![\w.:/~-])(?:~|\.\.)?/(?:[\w.@+~-]+/)*[\w.@+~-]*')
_HARMLESS = ('/dev/null',)
WEB_TOOLS = ('WebSearch', 'WebFetch')


def tool_calls(log_path):
    """(tool name, input) of every tool call in an event stream or a Claude Code transcript."""
    for e in events(log_path):
        message = e.get('message')
        content = message.get('content') if isinstance(message, dict) else None
        if isinstance(content, list) and message.get('role') == 'assistant':
            for block in content:
                if isinstance(block, dict) and block.get('type') == 'tool_use':
                    yield block.get('name'), block.get('input', {})


def _strings(value):
    """Every string inside the input of a tool call."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from _strings(v)
    elif isinstance(value, (list, tuple)):
        for v in value:
            yield from _strings(v)


def audit_log(log_path, allowed):
    """Audit one event stream. `allowed` lists the folders the session may touch.

    Returns dict(tools=counts per tool, web=number of web tool calls, outside=sorted paths outside `allowed`)."""
    allowed = [os.path.abspath(a).rstrip('/') for a in allowed]
    tools, outside = Counter(), set()
    for tool, args in tool_calls(log_path):
        tools[tool] += 1
        for text in _strings(args):
            for path in _PATH.findall(text):
                path = path.rstrip('/.')
                if not path or path in _HARMLESS:
                    continue
                if path.startswith(('~', '..')) or not any(path == a or path.startswith(a + '/') for a in allowed):
                    outside.add(path)
    return dict(tools=dict(tools), web=sum(tools[t] for t in WEB_TOOLS), outside=sorted(outside))


def audit(work, name):
    """Audit a session run with `zesta run`: only its own folder is allowed."""
    return audit_log(work.log_path(name), [work.session(name)])
