"""Zero-shot expression prediction: read the section (regions), recall the level of each gene in each region.

Two modes:
  spots = 480 (default, the setting of the paper): one session on 480 spots sampled at random from the section.
  spots = 'all': the same first session, then further sessions that assign the regions of the first session to every
                 other spot of the section. All spots take the gene levels stated in the first session.
"""
import os
import shutil

import numpy as np
import pandas as pd

from . import prompts, sheets
from .data import Patches, read_genes, read_counts
from .score import pearson_per_gene

FIRST_PASS = 480      # spots of the first session
PART_SIZE = 480       # at most this many spots in a later session of the all-spots mode
N_EXAMPLES = 6        # example tiles per region shown to the later sessions
LABEL_COLUMNS = ['spot_id', 'primary', 'secondary', 'secondary_weight', 'label_confidence']


def _positions(patches, flipx, flipy):
    """Spot positions after the random flip, scaled to [0, 1] over the whole section."""
    xy = patches.coords.copy()
    if flipx:
        xy[:, 0] = -xy[:, 0]
    if flipy:
        xy[:, 1] = -xy[:, 1]
    return (xy - xy.min(0)) / (xy.max(0) - xy.min(0))


def sample_rows(n_slide, seed, n=FIRST_PASS):
    """Rows of the patch file shown in the first session, in the order of their spot ids, and the two random flips."""
    rng = np.random.default_rng(seed)
    n = min(n, n_slide)
    rows = np.sort(rng.choice(n_slide, n, replace=False))
    rows = rows[rng.permutation(n)]
    flipx, flipy = (int(v) for v in rng.integers(0, 2, 2))
    return rows, flipx, flipy


def rest_rows(n_slide, seed, first_rows):
    """Every other row of the patch file, shuffled (the spots of the later sessions in the all-spots mode)."""
    rest = np.setdiff1d(np.arange(n_slide), first_rows)
    return np.random.default_rng(20261112 + int(seed)).permutation(rest)


def spot_ids(n_first, n_rest=0, n_slide=0):
    """Spot ids: S001... for the first session, continued with the width of the slide's spot count for the others."""
    first = [f'S{i + 1:0{max(3, len(str(n_first)))}d}' for i in range(n_first)]
    width = len(str(n_slide))
    return first, [f'S{n_first + i + 1:0{width}d}' for i in range(n_rest)]


def prepare(work, name, patches_path, genes_path, tissue, seed, spots=FIRST_PASS):
    """Build the first session of a slide.

    The session folder gets only images, normalised positions, the gene list and TASK.md. The key (spot id -> barcode)
    and the flips are stored outside it."""
    mode = 'all' if spots == 'all' else 'sampled'
    n_wanted = FIRST_PASS if mode == 'all' else int(spots)
    patches = Patches(patches_path)
    genes = read_genes(genes_path)
    slide = os.path.splitext(os.path.basename(patches_path))[0]
    folder = work.new_session(name, hide=[slide])

    rows, flipx, flipy = sample_rows(len(patches), seed, n_wanted)
    n = len(rows)
    ids, _ = spot_ids(n)
    xy = _positions(patches, flipx, flipy)

    pd.DataFrame({'spot_id': ids, 'x': xy[rows, 0].round(4), 'y': xy[rows, 1].round(4)}).to_csv(f'{folder}/spots.csv', index=False)
    n_sheets = sheets.write_sheets(lambda j: patches.tile(rows[j], sheets.TILE, flipx, flipy), ids, folder)
    sheets.mosaic_overview(patches, xy, f'{folder}/overview.png')
    with open(f'{folder}/genes.txt', 'w') as f:
        f.write('\n'.join(genes) + '\n')
    with open(f'{folder}/TASK.md', 'w') as f:
        f.write(prompts.expression(folder, tissue, ids, n_sheets, len(genes), sampled=n < len(patches)) + '\n')

    pd.DataFrame({'spot_id': ids, 'barcode': patches.barcodes[rows], 'row': rows}).to_csv(work.key_path(name), index=False)
    work.write_meta(name, dict(kind='expression', answer='final_json', mode=mode, seed=int(seed), flipx=flipx, flipy=flipy,
                               n=n, n_slide=len(patches), slide=slide, patches=patches.path, genes=genes, tissue=tissue))
    return dict(session=folder, spots=n, of=len(patches), sheets=n_sheets)


def _first_labels(work, name):
    """Labels of the first session, one row per spot of its key."""
    answer = work.answer_json(name)
    key = work.key(name)
    names = [c['name'] for c in answer['categories']]
    lab = pd.DataFrame(answer['spots']).rename(columns={'id': 'spot_id'})
    for col, default in (('secondary', None), ('secondary_weight', 0.0), ('label_confidence', np.nan)):
        if col not in lab:
            lab[col] = default
    lab = key.merge(lab, on='spot_id', how='left')
    lab['secondary'] = lab.secondary.where(lab.secondary.isin(names), '')
    lab['secondary_weight'] = pd.to_numeric(lab.secondary_weight, errors='coerce').fillna(0).where(lab.secondary != '', 0.0)
    return answer, names, lab


def extend(work, name, part_size=PART_SIZE):
    """All-spots mode: build the sessions that label every spot the first session did not see.

    Needs the checked answer of the first session. The other spots are shuffled and split into parts; each part folder
    holds images, positions and the region names and descriptions of the first session, and nothing else."""
    meta = work.meta(name)
    if meta['kind'] != 'expression':
        raise ValueError(f'{name} is not the first session of an expression run')
    answer, names, first = _first_labels(work, name)
    if first.primary.isna().any() or not first.primary.isin(names).all():
        raise ValueError('the first answer has spots without a valid primary region')
    if work.parts(name, 'extension'):
        raise FileExistsError(f'the later sessions of {name} exist already')
    patches = Patches(meta['patches'])
    key = work.key(name)
    assert (patches.barcodes[key.row.values] == key.barcode.values).all(), 'the patch file does not match the key'
    xy = _positions(patches, meta['flipx'], meta['flipy'])
    tissue = meta['tissue']

    rest = rest_rows(len(patches), meta['seed'], key.row.values)
    if len(rest) == 0:
        return []
    parts = np.array_split(rest, int(np.ceil(len(rest) / part_size)))
    _, ids = spot_ids(len(key), len(rest), len(patches))

    def tile(row):
        return patches.tile(row, sheets.TILE, meta['flipx'], meta['flipy'])

    # example tiles of each region: the most confident ones of the first session, single-region tiles before mixed ones
    row_of = dict(zip(first.spot_id, first.row))
    examples = {}
    for region in names:
        d = first[first.primary == region]
        d = d.sort_values(['secondary_weight', 'label_confidence'], ascending=[True, False], kind='stable')
        examples[region] = [tile(row_of[s]) for s in d.spot_id[:N_EXAMPLES]]

    built = []
    start = 0
    for p, rows in enumerate(parts, 1):
        part = f'{name}_p{p:02d}'
        folder = work.new_session(part, hide=[meta['slide']])
        pid = ids[start:start + len(rows)]
        start += len(rows)
        pd.DataFrame({'spot_id': pid, 'x': xy[rows, 0].round(4), 'y': xy[rows, 1].round(4)}).to_csv(f'{folder}/spots.csv', index=False)
        n_sheets = sheets.write_sheets(lambda j: tile(rows[j]), pid, folder)
        shutil.copy(os.path.join(work.session(name), 'overview.png'), f'{folder}/overview.png')
        sheets.region_examples(names, examples, f'{folder}/regions.png', N_EXAMPLES)
        out_file = f'{folder}/answer.csv'
        with open(f'{folder}/TASK.md', 'w') as f:
            f.write(prompts.extension(folder, out_file, tissue, pid, n_sheets, answer['categories'], len(key)))
        pd.DataFrame({'spot_id': pid, 'barcode': patches.barcodes[rows], 'row': rows}).to_csv(work.key_path(part), index=False)
        work.write_meta(part, dict(kind='extension', answer='file', parent=name, part=p, n=len(rows), regions=names))
        built.append(part)
    return built


def check_first(answer, ids, genes):
    """Problems of a first-session answer (empty list = complete)."""
    problems = []
    for field in ('categories', 'spots', 'genes'):
        if not isinstance(answer.get(field), list):
            return [f'no "{field}" list']
    names = [c.get('name') for c in answer['categories']]
    got = [s.get('id') for s in answer['spots']]
    if len(got) != len(set(got)):
        problems.append('duplicated spot ids')
    if set(got) != set(ids):
        problems.append(f'{len(set(ids) - set(got))} spots missing, {len(set(got) - set(ids))} unknown spot ids')
    bad = sorted({str(s.get('primary')) for s in answer['spots'] if s.get('primary') not in names})
    if bad:
        problems.append(f'primary regions that are not categories: {bad[:5]}')
    gg = [g.get('gene') for g in answer['genes']]
    if set(gg) != set(genes):
        problems.append(f'{len(set(genes) - set(gg))} genes missing, {len(set(gg) - set(genes))} unknown genes')
    incomplete = [g.get('gene') for g in answer['genes'] if set(g.get('levels', {})) != set(names)]
    if incomplete:
        problems.append(f'levels do not cover exactly the categories for {len(incomplete)} genes, e.g. {incomplete[:3]}')
    return problems


def check_part(table, ids, names):
    """Check the label file of a later session; returns (clean table or None, problems)."""
    table = table.copy()
    table.columns = [c.strip() for c in table.columns]
    if list(table.columns) != LABEL_COLUMNS:
        return None, [f'header is {list(table.columns)}']
    table = table.apply(lambda s: s.str.strip())
    table['secondary'] = table.secondary.where(~table.secondary.str.lower().isin(['', 'null', 'none', 'nan']), '')
    problems = []
    if table.spot_id.duplicated().any():
        problems.append(f'{int(table.spot_id.duplicated().sum())} duplicated ids')
    if set(table.spot_id) != set(ids):
        problems.append(f'{len(set(ids) - set(table.spot_id))} ids missing, {len(set(table.spot_id) - set(ids))} unknown ids')
    if not table.primary.isin(names).all():
        problems.append(f'unknown primary {sorted(set(table.primary) - set(names))[:5]}')
    if not table.secondary.isin(names + ['']).all():
        problems.append(f'unknown secondary {sorted(set(table.secondary) - set(names + [""]))[:5]}')
    weight = pd.to_numeric(table.secondary_weight.replace('', '0'), errors='coerce')
    conf = pd.to_numeric(table.label_confidence, errors='coerce')
    if weight.isna().any() or (weight < 0).any() or (weight > 1).any():
        problems.append('secondary_weight outside 0-1')
    if conf.isna().any() or (~conf.isin([1, 2, 3, 4, 5])).any():
        problems.append('label_confidence outside 1-5')
    if problems:
        return None, problems
    same = table.secondary == table.primary            # a secondary region equal to the primary one counts as none
    table.loc[same, 'secondary'] = ''
    table['secondary_weight'] = weight.where(table.secondary != '', 0.0)
    table['label_confidence'] = conf.astype(int)
    return table.set_index('spot_id').reindex(ids).reset_index(), []


def labels(work, name):
    """Region labels of every spot labelled so far: the first session (part 0) and the later sessions that have an answer."""
    answer, names, first = _first_labels(work, name)
    out = [first.assign(part=0)]
    for part in work.parts(name, 'extension'):
        if not os.path.exists(work.answer_path(part, 'csv')):
            continue
        t = work.answer_csv(part, dtype=str, keep_default_na=False)
        t['secondary_weight'] = pd.to_numeric(t.secondary_weight)
        t['label_confidence'] = pd.to_numeric(t.label_confidence)
        out.append(work.key(part).merge(t, on='spot_id').assign(part=work.meta(part)['part']))
    table = pd.concat(out, ignore_index=True)
    assert table.barcode.is_unique
    return answer, table[['spot_id', 'barcode', 'row', 'part'] + LABEL_COLUMNS[1:]]


def predict(work, name):
    """Predicted level (0-10) of every gene at every labelled spot, as a table indexed by barcode.

    A spot takes the level of its primary region, or the mix (1 - w) * primary + w * secondary when the agent gave a
    secondary region with weight w."""
    answer, table = labels(work, name)
    genes = work.meta(name)['genes']
    levels = {g['gene']: g['levels'] for g in answer['genes']}
    pred = np.zeros((len(table), len(genes)))
    for j, gene in enumerate(genes):
        lev = levels.get(gene, {})
        v = table.primary.map(lev).astype(float).values
        s = table.secondary.map(lev).astype(float).values
        w = np.where(np.isnan(s), 0.0, table.secondary_weight.values)
        pred[:, j] = (1 - w) * v + w * np.nan_to_num(s)
    return pd.DataFrame(pred, index=pd.Index(table.barcode, name='barcode'), columns=genes), table


def score(work, name, adata_path, compare=None):
    """Pearson correlation per gene between the prediction and the measured log1p counts, across spots.

    `compare` maps a method name to a CSV of predictions (first column barcode, one column per gene) scored on the
    same spots. Returns (summary table by spot set, per-gene table on all labelled spots)."""
    pred, table = predict(work, name)
    genes = list(pred.columns)
    truth = np.log1p(read_counts(adata_path, pred.index, genes))
    methods = {'ZeSTA': pred.values}
    for label, path in (compare or {}).items():
        methods[label] = pd.read_csv(path, index_col=0).reindex(pred.index)[genes].values
    sets = [('first session', (table.part == 0).values)]
    if (table.part > 0).any():
        sets += [('later sessions', (table.part > 0).values), ('all labelled spots', np.ones(len(table), bool))]
    rows = [dict(spots=label, n=int(m.sum()), **{k: pearson_per_gene(v[m], truth[m]).mean() for k, v in methods.items()}) for label, m in sets]
    conf = {g['gene']: g.get('confidence') for g in work.answer_json(name)['genes']}
    per_gene = pd.DataFrame({'gene': genes, 'confidence': [conf.get(g) for g in genes],
                             **{k: pearson_per_gene(v, truth) for k, v in methods.items()}})
    return pd.DataFrame(rows), per_gene
