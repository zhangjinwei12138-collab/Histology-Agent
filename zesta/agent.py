"""Run sessions with the Claude Code command line in headless mode, and collect their answers.

Each session is one fresh run of `claude -p` whose working directory is the session folder. The run can use only the
file tools (and a shell for listing and printing files), has no web tools and no MCP servers, and cannot read or write
outside the session folder. The full event stream (every tool call) is saved for the audit.

In the paper's runs the sessions were sub-agents started from an interactive Claude Code session with the same one-line
prompt (`prompts.LAUNCH`); `claude -p` is the scripted equivalent.
"""
import json
import os
import shutil
import subprocess
import uuid

import pandas as pd

from . import expression, prompts, regions, retrieval

DEFAULT_MODEL = 'claude-opus-5-5'
DEFAULT_TOOLS = 'Read,Write,Glob,Grep,Bash'
ANSWER_FILE = 'answer.csv'


def command(folder, model=DEFAULT_MODEL, tools=DEFAULT_TOOLS, claude='claude', extra=()):
    """The command line of one session."""
    return [claude, '-p', prompts.LAUNCH.format(folder=folder),
            '--model', model,
            '--tools', tools,                       # no web search, no web fetch, no sub-agents
            '--restricted',                         # file tools confined to the working directory; user settings ignored
            '--strict-mcp-config',                  # no MCP servers
            '--permission-mode', 'acceptEdits',     # may write its answer file inside the session folder
            '--permission-prompts', 'none',         # anything else that needs a permission is denied
            '--output-format', 'stream-json', '--verbose',
            '--session-id', str(uuid.uuid4()),
            *extra]


def events(log_path):
    """Events of a saved stream (also reads Claude Code transcripts, which have the same message format)."""
    with open(log_path) as f:
        for line in f:
            try:
                yield json.loads(line)
            except ValueError:
                continue


def final_result(log_path):
    """The `result` event that ends a headless run, or None."""
    last = None
    for e in events(log_path):
        if e.get('type') == 'result':
            last = e
    return last


def run(work, name, model=DEFAULT_MODEL, tools=DEFAULT_TOOLS, claude='claude', extra=(), timeout=None):
    """Run one session and save its event stream. Returns a short summary (turns, tokens, cost) of the run."""
    folder = work.session(name)
    if not os.path.exists(os.path.join(folder, 'TASK.md')):
        raise FileNotFoundError(f'no TASK.md in {folder}')
    if shutil.which(claude) is None:
        raise FileNotFoundError(f'{claude!r} not found: install Claude Code (https://claude.com/claude-code) and sign in, or pass --claude')
    stale = os.path.join(folder, ANSWER_FILE)
    if os.path.exists(stale):
        raise FileExistsError(f'{stale} exists: collect it or remove it before running the session again')
    log = work.log_path(name)
    with open(log, 'w') as out, open(log + '.stderr', 'w') as err:
        proc = subprocess.run(command(folder, model, tools, claude, extra), cwd=folder, stdout=out, stderr=err,
                              stdin=subprocess.DEVNULL, timeout=timeout)
    result = final_result(log) or {}
    usage = result.get('usage', {})
    summary = dict(session=name, model=model, exit_code=proc.returncode, is_error=result.get('is_error'),
                   turns=result.get('num_turns'), minutes=round(result.get('duration_ms', 0) / 60000, 1),
                   input_tokens=usage.get('input_tokens'), cache_write_tokens=usage.get('cache_creation_input_tokens'),
                   cache_read_tokens=usage.get('cache_read_input_tokens'), output_tokens=usage.get('output_tokens'),
                   cost_usd=result.get('total_cost_usd'), final_message=result.get('result'))
    with open(work.result_path(name), 'w') as f:
        json.dump(summary, f, indent=1)
    return summary


def _final_json(work, name):
    """The JSON object of the final message (or of the last message that holds one)."""
    candidates = []
    saved = work.result_path(name)
    if os.path.exists(saved):
        candidates.append(json.load(open(saved)).get('final_message') or '')
    said = []
    if os.path.exists(work.log_path(name)):
        for e in events(work.log_path(name)):
            message = e.get('message')
            content = message.get('content') if isinstance(message, dict) else None
            if isinstance(content, list) and message.get('role') == 'assistant':
                said += [c.get('text', '') for c in content if isinstance(c, dict) and c.get('type') == 'text']
    for text in candidates + said[::-1]:           # the final message first, then earlier messages from the last one back
        if '"genes"' in text and '{' in text:
            try:
                return json.loads(text[text.find('{'):text.rfind('}') + 1])
            except ValueError:
                continue
    return None


def collect(work, name, answer_text=None):
    """Check the answer of a finished session and store it under `<work>/answers/`.

    Returns (ok, messages). `answer_text` gives the final message directly (for sessions run outside `zesta run`)."""
    meta = work.meta(name)
    key = work.key(name)
    kind = meta['kind']
    if kind == 'expression':
        answer = json.loads(answer_text[answer_text.find('{'):answer_text.rfind('}') + 1]) if answer_text else _final_json(work, name)
        if answer is None:
            return False, ['no JSON answer found in the final message']
        problems = expression.check_first(answer, list(key.spot_id), meta['genes'])
        fatal = [p for p in problems if 'missing' in p or 'duplicated' in p or 'no "' in p]
        if fatal:
            return False, problems
        with open(work.answer_path(name, 'json'), 'w') as f:
            json.dump(answer, f)
        return True, problems

    raw = os.path.join(work.session(name), ANSWER_FILE)
    if not os.path.exists(raw):
        return False, [f'the session did not write {raw}']
    table = pd.read_csv(raw, dtype=str, keep_default_na=False, skipinitialspace=True)
    notes = []
    if kind == 'extension':
        clean, problems = expression.check_part(table, list(key.spot_id), meta['regions'])
    elif kind == 'regions':
        clean, problems, notes = regions.check(table, list(key.spot_id), [c['name'] for c in meta['scheme']['categories']])
    elif kind == 'retrieval':
        clean, problems = retrieval.check(table, list(key.spot_id), meta['genes'])
    else:
        raise ValueError(f'unknown session kind {kind}')
    if clean is None:
        return False, problems
    clean.to_csv(work.answer_path(name, 'csv'), index=False)
    shutil.move(raw, work.answer_path(name, 'raw.csv'))        # the session folder holds inputs only again
    return True, notes
