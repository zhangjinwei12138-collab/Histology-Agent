"""Layout of a work folder.

    <work>/sessions/<name>/     everything one agent session may read (TASK.md, images, tables) and its answer file
    <work>/keys/<name>.csv      spot id -> barcode; never shown to the agent
    <work>/keys/<name>.json     how the session was built (kind, seed, flips, inputs)
    <work>/answers/<name>.*     checked answer of the session (.json or .csv)
    <work>/logs/<name>.jsonl    event stream of the session (every tool call), used by the audit

Session names are visible to the agent through the folder path, so they must not name the sample: use neutral codes.
"""
import json
import os
import re

import pandas as pd


class Work:
    def __init__(self, root):
        self.root = os.path.abspath(root)

    def _dir(self, sub):
        path = os.path.join(self.root, sub)
        os.makedirs(path, exist_ok=True)
        return path

    def session(self, name):
        return os.path.join(self._dir('sessions'), name)

    def key_path(self, name):
        return os.path.join(self._dir('keys'), f'{name}.csv')

    def meta_path(self, name):
        return os.path.join(self._dir('keys'), f'{name}.json')

    def answer_path(self, name, ext):
        return os.path.join(self._dir('answers'), f'{name}.{ext}')

    def log_path(self, name):
        return os.path.join(self._dir('logs'), f'{name}.jsonl')

    def result_path(self, name):
        return os.path.join(self._dir('logs'), f'{name}.result.json')

    # ---- reading and writing
    def new_session(self, name, hide=()):
        """Create the folder of a new session. `hide` lists strings (e.g. the slide name) that must not occur in its path."""
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', name):
            raise ValueError(f'session name {name!r}: use letters, digits, "_", "-" and "." only')
        path = self.session(name)
        for word in hide:                                   # the word as a whole token of the path, in any case
            if word and re.search(rf'(?<![A-Za-z0-9]){re.escape(word)}(?![A-Za-z0-9])', path, re.IGNORECASE):
                raise ValueError(f'the session folder {path} contains {word!r}; the agent would see it. Choose a neutral name and work folder.')
        if os.path.exists(path):
            raise FileExistsError(f'session {name} exists already: {path}')
        os.makedirs(path)
        return path

    def write_meta(self, name, meta):
        with open(self.meta_path(name), 'w') as f:
            json.dump(meta, f, indent=1)

    def meta(self, name):
        return json.load(open(self.meta_path(name)))

    def key(self, name):
        return pd.read_csv(self.key_path(name), dtype={'spot_id': str, 'barcode': str})

    def has_answer(self, name):
        return any(os.path.exists(self.answer_path(name, ext)) for ext in ('json', 'csv'))

    def answer_json(self, name):
        return json.load(open(self.answer_path(name, 'json')))

    def answer_csv(self, name, **kw):
        return pd.read_csv(self.answer_path(name, 'csv'), **kw)

    def sessions(self, name=None):
        """Names of the prepared sessions; with `name`, that session and the sessions built from it (`<name>_...`)."""
        keys = self._dir('keys')
        names = sorted(f[:-5] for f in os.listdir(keys) if f.endswith('.json'))
        if name is not None:
            names = [n for n in names if n == name or n.startswith(name + '_')]
        return names

    def parts(self, name, kind):
        """Sessions of a given kind whose parent is `name`, in order."""
        out = []
        for n in self.sessions(name):
            m = self.meta(n)
            if m.get('parent') == name and m['kind'] == kind:
                out.append(n)
        return out
