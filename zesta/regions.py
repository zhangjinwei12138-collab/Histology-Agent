"""Region recognition with given categories.

The agent gets the tiles of a section, an overview, the spot positions and, for each category, its name and a one-line
definition. It returns one category and a confidence (1-5) per spot. No examples and no training data are used.

Tile sources:
  image + coords     tiles are cut out of a whole-section image around the spot centres; the overview is the image
  patches            tiles come from a HEST-format patch file; the overview is a mosaic of the tiles
  patches + image    tiles from the patch file, overview and positions from the image (matched by barcode)
  tile files         independent tiles of a tile benchmark (scheme kind "tiles": no overview, no positions)
"""
import json
import os

import numpy as np
import pandas as pd
from PIL import Image

from . import prompts, sheets
from .data import Patches, SectionImage
from .score import accuracy_by_confidence, label_metrics, per_class_f1

SCHEME_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'schemes')
PART_SIZE = 480
ANSWER_COLUMNS = ['spot_id', 'label', 'confidence']


def builtin_schemes():
    return sorted(f[:-5] for f in os.listdir(SCHEME_DIR) if f.endswith('.json'))


def load_scheme(name_or_path):
    """A category scheme: a built-in name (see `builtin_schemes()`) or the path of a JSON file of the same form."""
    path = name_or_path if os.path.exists(name_or_path) else os.path.join(SCHEME_DIR, f'{name_or_path}.json')
    if not os.path.exists(path):
        raise FileNotFoundError(f'no scheme {name_or_path!r}; built-in schemes: {builtin_schemes()}')
    scheme = json.load(open(path, encoding='utf-8'))
    scheme.setdefault('kind', 'section')
    needed = ['title', 'sample', 'categories'] + (['spots', 'tile_um'] if scheme['kind'] == 'section' else [])
    missing = [k for k in needed if k not in scheme]
    if missing:
        raise ValueError(f'scheme {path} lacks {missing}')
    return scheme


def _split(order, spots, part_size):
    """Spots of each session: the first `spots` of the shuffled order, or all of them in parts of at most `part_size`."""
    if spots != 'all':
        return [order[:int(spots)]]
    return np.array_split(order, int(np.ceil(len(order) / part_size)))


def prepare(work, name, scheme, seed, image=None, coords=None, tile_px=None, patches=None, tile_files=None,
            spots=PART_SIZE, part_size=PART_SIZE, candidates=None, tiles_only=False, coords_prefix=''):
    """Build the session(s) of one section (or one set of independent tiles).

    `spots` is the number of spots sampled at random (default 480) or 'all'; with 'all', a section with more than
    `part_size` spots is split into several sessions `<name>_p01`, ... . `candidates` restricts the spots to a list
    of barcodes (for example the spots that have an expert label); the spots are then shuffled in the order of that list. `coords_prefix` is prepended to the patch barcodes
    to match the barcodes of the coords table."""
    kind = scheme['kind']
    section = tiles = None
    hide = []
    if kind == 'tiles':
        if not tile_files:
            raise ValueError('a scheme of kind "tiles" needs tile files')
        barcodes = np.array([str(f) for f in tile_files])
    else:
        if image is not None:
            section = SectionImage(image, coords)
            hide.append(os.path.splitext(os.path.basename(image))[0])
        if patches is not None:
            tiles = Patches(patches)
            hide.append(os.path.splitext(os.path.basename(patches))[0])
        if section is None and tiles is None:
            raise ValueError('give an image with coords, a patch file, or both')
        if section is not None and tiles is None and not tile_px:
            raise ValueError('tiles cut from an image need tile_px (the side of the crop in image pixels)')
        barcodes = section.barcodes if section is not None else tiles.barcodes
        if section is not None and tiles is not None:
            have = set(coords_prefix + b for b in tiles.barcodes)
            barcodes = np.array([b for b in barcodes if b in have])
    if candidates is not None:                           # keep the order of the candidate list
        have = set(barcodes)
        barcodes = np.array([str(c) for c in candidates if str(c) in have])
    if len(barcodes) == 0:
        raise ValueError('no spots to label')

    order = barcodes[np.random.default_rng(seed).permutation(len(barcodes))]
    groups = _split(order, spots, part_size)
    if section is None and tiles is not None:            # positions from the patch file, scaled to [0, 1]
        xy = tiles.coords
        xy_norm = (xy - xy.min(0)) / (xy.max(0) - xy.min(0))

    built = []
    for p, group in enumerate(groups, 1):
        session = name if len(groups) == 1 else f'{name}_p{p:02d}'
        folder = work.new_session(session, hide=hide)
        ids = [f'S{i + 1:0{max(3, len(str(len(group))))}d}' for i in range(len(group))]

        def tile(j):
            b = group[j]
            if kind == 'tiles':
                return Image.open(b).convert('RGB').resize((sheets.TILE, sheets.TILE))
            if tiles is not None:
                return tiles.tile(tiles.row_of(b[len(coords_prefix):] if section is not None else b), sheets.TILE)
            return section.tile(section.row_of(b), sheets.TILE, int(tile_px) // 2)

        n_sheets = sheets.write_sheets(tile, ids, folder)
        with_context = kind == 'section' and not tiles_only
        if with_context:
            if section is not None:
                rows = [section.row_of(b) for b in group]
                pos = section.coords[rows] / np.array([section.image.width, section.image.height])
                sheets.image_overview(section.image, f'{folder}/overview.png')
            else:
                rows = [tiles.row_of(b) for b in group]
                pos = xy_norm[rows]
                sheets.mosaic_overview(tiles, xy_norm, f'{folder}/overview.png')
            pd.DataFrame({'spot_id': ids, 'x': pos[:, 0].round(4), 'y': pos[:, 1].round(4)}).to_csv(f'{folder}/spots.csv', index=False)
        out_file = f'{folder}/answer.csv'
        text = (prompts.tiles(folder, out_file, scheme, ids, n_sheets) if kind == 'tiles'
                else prompts.regions(folder, out_file, scheme, ids, n_sheets, tiles_only=tiles_only))
        with open(f'{folder}/TASK.md', 'w') as f:
            f.write(text)
        pd.DataFrame({'spot_id': ids, 'barcode': group}).to_csv(work.key_path(session), index=False)
        work.write_meta(session, dict(kind='regions', answer='file', parent=None if len(groups) == 1 else name, part=p,
                                      n=len(group), seed=int(seed), tiles_only=bool(tiles_only), scheme=scheme))
        built.append(session)
    return built


def check(table, ids, names):
    """Check the label file of a session; returns (clean table or None, problems, notes)."""
    table = table.copy()
    table.columns = [c.strip() for c in table.columns]
    if list(table.columns) != ANSWER_COLUMNS:
        return None, [f'header is {list(table.columns)}'], []
    table = table.apply(lambda s: s.str.strip())
    problems, notes = [], []
    if table.spot_id.duplicated().any():
        problems.append(f'{int(table.spot_id.duplicated().sum())} duplicated ids')
    if set(table.spot_id) != set(ids):
        problems.append(f'{len(set(ids) - set(table.spot_id))} ids missing, {len(set(table.spot_id) - set(ids))} unknown ids')
    if problems:
        return None, problems, notes
    unknown = ~table.label.isin(names)
    if unknown.any():
        notes.append(f'{int(unknown.sum())} labels are not category names (scored as wrong), e.g. {sorted(set(table.label[unknown]))[:3]}')
    return table.set_index('spot_id').reindex(ids).reset_index(), problems, notes


def sessions_of(work, name):
    """The session `name`, or its parts if the section was split."""
    return [n for n in work.sessions(name) if work.meta(n)['kind'] == 'regions' and (n == name or work.meta(n).get('parent') == name)]


def answers(work, names):
    """Labels of the given sessions (and their parts) joined with their keys: session, spot_id, barcode, label, confidence."""
    out = []
    for name in names:
        for session in sessions_of(work, name):
            t = work.answer_csv(session, dtype=str, keep_default_na=False)
            out.append(work.key(session).merge(t, on='spot_id').assign(session=session))
    return pd.concat(out, ignore_index=True)


def score(work, names, truth, classes=None):
    """Compare the labels of one or more sessions with expert labels, pooled over all scored spots.

    `truth` maps barcode -> expert category (a pandas Series). Spots without an expert category in `classes`
    (default: the categories of the scheme) are not scored. Returns (pooled metrics, per-class F1, accuracy by confidence)."""
    table = answers(work, names)
    scheme = work.meta(sessions_of(work, names[0])[0])['scheme']
    classes = classes or [c['name'] for c in scheme['categories']]
    table['expert'] = table.barcode.map(truth)
    table = table[table.expert.isin(classes)]
    y, p = table.expert.values, table.label.values
    return (label_metrics(y, p), per_class_f1(y, p, classes),
            accuracy_by_confidence(y, p, pd.to_numeric(table.confidence, errors='coerce').values), table)
