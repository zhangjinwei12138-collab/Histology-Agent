"""Retrieval from a reference slide.

For each test spot, the k = 8 reference spots with the most similar tile embedding (cosine) are retrieved. A session
shows 48 test spots: each test tile next to its neighbour tiles, and a table with the measured level of every gene at
every neighbour, rescaled per gene to 0-10. The agent predicts the level of every gene at every test spot.

Embeddings are read from h5 files with `barcodes` and `embeddings` (for example UNI features of the HEST-Bench tiles).
"""
import os

import numpy as np
import pandas as pd
from PIL import Image, ImageDraw

from . import prompts, sheets
from .data import Patches, read_counts, read_embeddings, read_genes
from .expression import rest_rows, sample_rows, spot_ids
from .score import pearson_per_gene

K = 8                # neighbours per test spot
PER_SESSION = 48     # test spots per session
PER_SHEET = 12       # test spots (rows) per sheet
GAP = 16             # white gap between the test tile and its neighbours


def _test_spots(work, name, patches, seed, spots):
    """Test spots of a slide: those of its zero-shot sessions if they exist, otherwise sampled in the same way."""
    if os.path.exists(work.key_path(name)):
        keys = [work.key(name)] + [work.key(p) for p in work.parts(name, 'extension')]
        return pd.concat(keys, ignore_index=True)[['spot_id', 'barcode', 'row']]
    rows, _, _ = sample_rows(len(patches), seed)
    rest = rest_rows(len(patches), seed, rows) if spots == 'all' else np.array([], int)
    first_ids, rest_ids = spot_ids(len(rows), len(rest), len(patches))
    rows = np.concatenate([rows, rest]).astype(int)
    table = pd.DataFrame({'spot_id': first_ids + rest_ids, 'barcode': patches.barcodes[rows], 'row': rows})
    return table if spots == 'all' else table.iloc[:int(spots)]


def prepare(work, name, embeddings, references, patches_path=None, genes_path=None, tissue=None, seed=None, spots=480, k=K):
    """Build the retrieval sessions `<name>_rag_p01`, ... of one test slide.

    `references` is a list of (patch file, AnnData file, embedding file), one per reference slide. If the zero-shot
    session `name` exists, its patch file, genes, sample text and spots are used; otherwise give them here."""
    if os.path.exists(work.meta_path(name)):
        meta = work.meta(name)
        patches_path, genes, tissue, seed = meta['patches'], meta['genes'], meta['tissue'], meta['seed']
    else:
        if patches_path is None or genes_path is None or tissue is None or seed is None:
            raise ValueError(f'no zero-shot session {name}: give the patch file, the genes, the tissue and a seed')
        genes = read_genes(genes_path)
    if work.parts(name, 'retrieval'):
        raise FileExistsError(f'the retrieval sessions of {name} exist already')
    patches = Patches(patches_path)
    test = _test_spots(work, name, patches, seed, spots)
    e_test = read_embeddings(embeddings).reindex(test.barcode)
    if e_test.isna().any().any():
        raise ValueError('some test spots have no embedding')

    # reference pool: every spot of the reference slides that has an embedding and expression
    pool, e_pool, ref_patches = [], [], {}
    hide = [os.path.splitext(os.path.basename(patches_path))[0]]
    for ref_patch, ref_adata, ref_emb in references:
        import anndata as ad
        slide = os.path.splitext(os.path.basename(ref_patch))[0]
        hide.append(slide)
        emb = read_embeddings(ref_emb)
        have = set(ad.read_h5ad(ref_adata, backed='r').obs_names)
        barcodes = [b for b in emb.index if b in have]
        pool.append(pd.DataFrame(np.log1p(read_counts(ref_adata, barcodes, genes)), columns=genes).assign(slide=slide, barcode=barcodes))
        e_pool.append(emb.loc[barcodes].values)
        ref_patches[slide] = Patches(ref_patch)
    pool = pd.concat(pool, ignore_index=True)
    e_pool = np.vstack(e_pool)
    y = pool[genes].values
    lo, hi = np.percentile(y, 1, axis=0), np.percentile(y, 99, axis=0)
    levels = np.clip((y - lo) / np.where(hi > lo, hi - lo, 1) * 10, 0, 10)     # 0-10 per gene over the reference spots

    sim = e_test.values @ e_pool.T
    nn = np.argsort(-sim, axis=1)[:, :k]
    n = len(test)
    neighbours = pd.DataFrame({'test_id': np.repeat(test.spot_id.values, k), 'neighbour': [f'N{j + 1}' for j in range(k)] * n,
                               'slide': pool.slide.values[nn.reshape(-1)], 'barcode': pool.barcode.values[nn.reshape(-1)],
                               'cosine': sim[np.repeat(np.arange(n), k), nn.reshape(-1)]})
    neighbours.to_csv(os.path.join(work.root, 'keys', f'{name}_rag_neighbours.csv'), index=False)
    shown = neighbours[['test_id', 'neighbour']].copy()
    shown[genes] = np.round(levels[nn.reshape(-1)], 1)

    font = sheets.label_font()
    size = sheets.TILE
    built = []
    for p in range(int(np.ceil(n / PER_SESSION))):
        session = f'{name}_rag_p{p + 1:02d}'
        folder = work.new_session(session, hide=hide)
        part = test.iloc[p * PER_SESSION:(p + 1) * PER_SESSION].reset_index(drop=True)
        shown.iloc[p * PER_SESSION * k:(p + 1) * PER_SESSION * k].to_csv(f'{folder}/neighbours.csv', index=False)
        with open(f'{folder}/genes.txt', 'w') as f:
            f.write('\n'.join(genes) + '\n')
        n_sheets = int(np.ceil(len(part) / PER_SHEET))
        for b in range(n_sheets):
            rows = part.iloc[b * PER_SHEET:(b + 1) * PER_SHEET]
            sheet = Image.new('RGB', (size + GAP + k * size, PER_SHEET * (size + sheets.LABEL)), 'white')
            draw = ImageDraw.Draw(sheet)
            for r, spot in enumerate(rows.itertuples()):
                i = p * PER_SESSION + b * PER_SHEET + r
                y0 = r * (size + sheets.LABEL)
                sheet.paste(patches.tile(spot.row, size), (0, y0))
                draw.text((4, y0 + size + 2), f'{spot.spot_id} TEST', fill='black', font=font)
                for j in range(k):
                    ref = ref_patches[pool.slide.values[nn[i, j]]]
                    sheet.paste(ref.tile(ref.row_of(pool.barcode.values[nn[i, j]]), size), (size + GAP + j * size, y0))
                    draw.text((size + GAP + j * size + 4, y0 + size + 2), f'N{j + 1}', fill='black', font=font)
            sheet.save(f'{folder}/sheet_{b + 1}.png')
        out_file = f'{folder}/answer.csv'
        with open(f'{folder}/TASK.md', 'w') as f:
            f.write(prompts.retrieval(folder, out_file, tissue, len(part), n_sheets, len(genes), k) + '\n')
        part.to_csv(work.key_path(session), index=False)
        work.write_meta(session, dict(kind='retrieval', answer='file', parent=name, part=p + 1, n=len(part), genes=genes, k=k))
        built.append(session)
    return built


def check(table, ids, genes):
    """Check the prediction file of a session; returns (clean table or None, problems)."""
    table = table.copy()
    table.columns = [c.strip() for c in table.columns]
    if list(table.columns) != ['test_id'] + list(genes):
        return None, ['the header is not test_id followed by the genes in genes.txt order']
    table['test_id'] = table.test_id.astype(str).str.strip()
    problems = []
    if table.test_id.duplicated().any():
        problems.append(f'{int(table.test_id.duplicated().sum())} duplicated ids')
    if set(table.test_id) != set(ids):
        problems.append(f'{len(set(ids) - set(table.test_id))} ids missing, {len(set(table.test_id) - set(ids))} unknown ids')
    values = table[list(genes)].apply(pd.to_numeric, errors='coerce')
    if values.isna().any().any():
        problems.append(f'{int(values.isna().sum().sum())} cells are not numbers')
    if problems:
        return None, problems
    table[list(genes)] = values
    return table.set_index('test_id').reindex(ids).reset_index(), []


def predictions(work, name):
    """Predicted levels of the retrieval sessions that have an answer: (table indexed by barcode, mean level of the neighbours shown)."""
    pred, shown = [], []
    for session in work.parts(name, 'retrieval'):
        if not os.path.exists(work.answer_path(session, 'csv')):
            continue
        genes = work.meta(session)['genes']
        key = work.key(session)
        t = work.answer_csv(session, dtype={'test_id': str}).set_index('test_id').reindex(key.spot_id)[genes]
        pred.append(t.set_axis(key.barcode.values))
        nb = pd.read_csv(os.path.join(work.session(session), 'neighbours.csv'), dtype={'test_id': str})
        shown.append(nb.groupby('test_id', sort=False)[genes].mean().reindex(key.spot_id).set_axis(key.barcode.values))
    if not pred:
        raise FileNotFoundError(f'no retrieval answers for {name}')
    return pd.concat(pred).rename_axis('barcode'), pd.concat(shown).rename_axis('barcode')


def score(work, name, adata_path):
    """Pearson per gene (mean over genes) of the retrieval prediction and of the plain mean of the neighbours shown."""
    pred, shown = predictions(work, name)
    genes = list(pred.columns)
    truth = np.log1p(read_counts(adata_path, pred.index, genes))
    rows = {'ZeSTA, retrieval': pearson_per_gene(pred.values, truth), 'Mean of the neighbours shown': pearson_per_gene(shown.values, truth)}
    if work.has_answer(name):                       # the zero-shot prediction on the same spots
        from .expression import predict
        zero, _ = predict(work, name)
        rows['ZeSTA, zero-shot'] = pearson_per_gene(zero.reindex(pred.index)[genes].values, truth)
    per_gene = pd.DataFrame(rows, index=genes).rename_axis('gene')
    return pd.DataFrame({'n_spots': len(pred), 'mean_pearson': per_gene.mean()}), per_gene
