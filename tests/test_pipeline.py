"""End-to-end tests on a small synthetic slide. No agent is run: the answers are written by the test."""
import json
import os

import numpy as np
import pandas as pd
import pytest

from zesta import agent, audit, expression, prompts, regions, retrieval, tissues
from zesta.cli import main
from zesta.workspace import Work

h5py = pytest.importorskip('h5py')
ad = pytest.importorskip('anndata')

GENES = ['GENE1', 'GENE2', 'GENE3', 'GENE4']
REGIONS = ['tumour', 'stroma', 'fat']


def make_slide(folder, slide, n, seed):
    """A patch file, an AnnData file and an embedding file whose spots fall into three made-up regions."""
    rng = np.random.default_rng(seed)
    region = rng.integers(0, 3, n)
    img = np.zeros((n, 32, 32, 3), np.uint8)
    img[np.arange(n), :, :, region] = 200                          # one colour channel per region
    side = int(np.ceil(np.sqrt(n)))
    coords = np.array([(i % side, i // side) for i in range(n)], float) * 100
    barcodes = np.array([f'{slide}_{i:04d}' for i in range(n)])
    with h5py.File(f'{folder}/{slide}.h5', 'w') as f:
        f['img'] = img
        f['barcode'] = barcodes.astype('S').reshape(-1, 1)
        f['coords'] = coords
    means = np.array([[9, 1, 0, 3], [1, 8, 0, 3], [0, 1, 9, 3]], float)
    counts = rng.poisson(means[region] + 0.5).astype(np.float32)
    ad.AnnData(X=counts, obs=pd.DataFrame(index=barcodes), var=pd.DataFrame(index=GENES)).write_h5ad(f'{folder}/{slide}.h5ad')
    emb = np.eye(3)[region] + rng.normal(0, 0.05, (n, 3))
    with h5py.File(f'{folder}/{slide}_emb.h5', 'w') as f:
        f['barcodes'] = barcodes.astype('S').reshape(-1, 1)
        f['embeddings'] = emb.astype(np.float32)
    return barcodes, region


@pytest.fixture
def data(tmp_path):
    folder = str(tmp_path)
    barcodes, region = make_slide(folder, 'TESTSLIDE', 700, 1)
    make_slide(folder, 'REFSLIDE', 300, 2)
    with open(f'{folder}/genes.txt', 'w') as f:
        f.write('\n'.join(GENES) + '\n')
    return dict(folder=folder, region=dict(zip(barcodes, region)), work=f'{folder}/w')


def first_answer(work, name, region):
    key = work.key(name)
    return {'categories': [{'name': r, 'description': f'{r} tissue'} for r in REGIONS],
            'spots': [{'id': s, 'primary': REGIONS[region[b]], 'secondary': None, 'secondary_weight': 0.0, 'label_confidence': 4}
                      for s, b in zip(key.spot_id, key.barcode)],
            'genes': [{'gene': g, 'levels': dict(zip(REGIONS, lv)), 'confidence': 3, 'reason': 'test'}
                      for g, lv in zip(GENES, [[10, 1, 0], [1, 9, 1], [0, 1, 10], [5, 5, 5]])]}


def test_expression_all_spots(data, capsys):
    d = data
    main(['expression', 'prepare', '--work', d['work'], '--name', 'caseA', '--patches', f'{d["folder"]}/TESTSLIDE.h5',
          '--genes', f'{d["folder"]}/genes.txt', '--task', 'COAD', '--seed', '7', '--spots', 'all'])
    work = Work(d['work'])
    folder = work.session('caseA')
    assert sorted(os.listdir(folder)) == ['TASK.md', 'genes.txt', 'overview.png'] + [f'sheet_{i:02d}.png' for i in range(1, 11)] + ['spots.csv']
    task = open(f'{folder}/TASK.md').read()
    assert 'TESTSLIDE' not in task and '480 spots were sampled at random' in task
    assert len(work.key('caseA')) == 480

    # the agent's final message of the first session
    ok, notes = agent.collect(work, 'caseA', 'Here is my answer:\n' + json.dumps(first_answer(work, 'caseA', d['region'])))
    assert ok and not notes
    parts = expression.extend(work, 'caseA')
    assert parts == ['caseA_p01']                                   # 700 - 480 = 220 other spots in one later session
    key = work.key('caseA_p01')
    assert len(key) == 220 and key.spot_id.iloc[0] == 'S481'
    assert 'regions.png' in os.listdir(work.session('caseA_p01'))
    rows = ['spot_id,primary,secondary,secondary_weight,label_confidence']
    rows += [f'{s},{REGIONS[d["region"][b]]},,0,5' for s, b in zip(key.spot_id, key.barcode)]
    with open(f'{work.session("caseA_p01")}/answer.csv', 'w') as f:
        f.write('\n'.join(rows) + '\n')
    ok, notes = agent.collect(work, 'caseA_p01')
    assert ok and not os.path.exists(f'{work.session("caseA_p01")}/answer.csv')

    pred, table = expression.predict(work, 'caseA')
    assert pred.shape == (700, 4) and table.barcode.is_unique
    summary, per_gene = expression.score(work, 'caseA', f'{d["folder"]}/TESTSLIDE.h5ad')
    assert list(summary.n) == [480, 220, 700]
    assert summary.ZeSTA.iloc[-1] > 0.6                              # three informative genes, one flat gene scored 0
    assert per_gene.set_index('gene').ZeSTA['GENE4'] == 0.0


def test_first_answer_checks(data):
    d = data
    work = Work(d['work'])
    expression.prepare(work, 'caseB', f'{d["folder"]}/TESTSLIDE.h5', f'{d["folder"]}/genes.txt', tissues.get('PRAD'), seed=3, spots=96)
    answer = first_answer(work, 'caseB', d['region'])
    answer['spots'] = answer['spots'][:-1]
    ok, notes = agent.collect(work, 'caseB', json.dumps(answer))
    assert not ok and 'missing' in notes[0]
    with pytest.raises(ValueError):                                  # the slide name must not appear in the session path
        expression.prepare(work, 'testslide_1', f'{d["folder"]}/TESTSLIDE.h5', f'{d["folder"]}/genes.txt', tissues.get('PRAD'), seed=3)


def test_same_seed_same_spots(data):
    d = data
    work = Work(d['work'])
    expression.prepare(work, 'c1', f'{d["folder"]}/TESTSLIDE.h5', f'{d["folder"]}/genes.txt', tissues.get('LUNG'), seed=11)
    expression.prepare(work, 'c2', f'{d["folder"]}/TESTSLIDE.h5', f'{d["folder"]}/genes.txt', tissues.get('LUNG'), seed=11)
    assert work.key('c1').equals(work.key('c2'))
    assert open(f'{work.session("c1")}/spots.csv').read() == open(f'{work.session("c2")}/spots.csv').read()


def test_regions(data):
    d = data
    work = Work(d['work'])
    scheme = dict(kind='section', title='a test section', sample='A synthetic section', spots='spots 55 µm in diameter, 100 µm apart', tile_um=112,
                  categories=[dict(name=r, definition=f'{r} tissue') for r in REGIONS])
    built = regions.prepare(work, 'r1', scheme, seed=5, patches=f'{d["folder"]}/TESTSLIDE.h5', spots='all')
    assert built == ['r1_p01', 'r1_p02']                             # 700 spots, at most 480 per session
    truth = {}
    for i, s in enumerate(built):
        key = work.key(s)
        assert 'overview.png' in os.listdir(work.session(s))
        labels = [REGIONS[d['region'][b]] for b in key.barcode]
        labels[0] = REGIONS[(d['region'][key.barcode[0]] + 1) % 3]   # one wrong label per session
        with open(f'{work.session(s)}/answer.csv', 'w') as f:
            f.write('spot_id,label,confidence\n' + ''.join(f'{a},{b},5\n' for a, b in zip(key.spot_id, labels)))
        assert agent.collect(work, s)[0]
        truth.update({b: REGIONS[d['region'][b]] for b in key.barcode})
    metrics, f1, by_conf, table = regions.score(work, ['r1'], pd.Series(truth))
    assert metrics['n'] == 700 and abs(metrics['accuracy'] - 698 / 700) < 1e-9 and metrics['kappa'] > 0.99

    built = regions.prepare(work, 'r2', scheme, seed=6, patches=f'{d["folder"]}/TESTSLIDE.h5', spots=96, tiles_only=True)
    assert sorted(os.listdir(work.session('r2'))) == ['TASK.md', 'sheet_01.png', 'sheet_02.png']
    assert 'overview' not in open(f'{work.session("r2")}/TASK.md').read()


def test_builtin_schemes():
    for name in regions.builtin_schemes():
        scheme = regions.load_scheme(name)
        ids = [f'S{i + 1:03d}' for i in range(96)]
        text = prompts.tiles('F', 'F/answer.csv', scheme, ids, 2) if scheme['kind'] == 'tiles' else prompts.regions('F', 'F/answer.csv', scheme, ids, 2)
        assert all(c['name'] in text for c in scheme['categories'])


def test_retrieval(data):
    d = data
    work = Work(d['work'])
    ref = (f'{d["folder"]}/REFSLIDE.h5', f'{d["folder"]}/REFSLIDE.h5ad', f'{d["folder"]}/REFSLIDE_emb.h5')
    built = retrieval.prepare(work, 'q1', f'{d["folder"]}/TESTSLIDE_emb.h5', [ref], patches_path=f'{d["folder"]}/TESTSLIDE.h5',
                              genes_path=f'{d["folder"]}/genes.txt', tissue=tissues.get('SKCM'), seed=4, spots=96)
    assert built == ['q1_rag_p01', 'q1_rag_p02']
    for s in built:
        folder = work.session(s)
        assert sorted(os.listdir(folder)) == ['TASK.md', 'genes.txt', 'neighbours.csv'] + [f'sheet_{i}.png' for i in range(1, 5)]
        nb = pd.read_csv(f'{folder}/neighbours.csv')
        assert len(nb) == 48 * 8 and nb[GENES].values.min() >= 0 and nb[GENES].values.max() <= 10
        nb.groupby('test_id', sort=False)[GENES].mean().round(1).reset_index().to_csv(f'{folder}/answer.csv', index=False)   # answer = neighbour mean
        assert agent.collect(work, s)[0]
    summary, per_gene = retrieval.score(work, 'q1', f'{d["folder"]}/TESTSLIDE.h5ad')
    assert summary.n_spots.iloc[0] == 96 and summary.mean_pearson['ZeSTA, retrieval'] > 0.5


def test_audit(tmp_path):
    folder = f'{tmp_path}/sessions/s1'
    log = f'{tmp_path}/log.jsonl'
    calls = [('Read', {'file_path': f'{folder}/TASK.md'}), ('Bash', {'command': f'ls {folder}'}), ('Read', {'file_path': 'sheet_01.png'}),
             ('Bash', {'command': 'cat /etc/hostname\n/secret/truth.csv'}), ('Read', {'file_path': '../keys/s1.csv'})]
    with open(log, 'w') as f:
        for tool, args in calls:
            f.write(json.dumps({'type': 'assistant', 'message': {'role': 'assistant', 'content': [{'type': 'tool_use', 'name': tool, 'input': args}]}}) + '\n')
    report = audit.audit_log(log, [folder])
    assert report['tools'] == {'Read': 3, 'Bash': 2} and report['web'] == 0
    assert report['outside'] == ['../keys/s1.csv', '/etc/hostname', '/secret/truth.csv']


def test_command_has_no_web_tools(tmp_path):
    cmd = agent.command(str(tmp_path))
    tools = cmd[cmd.index('--tools') + 1]
    assert 'Web' not in tools and '--restricted' in cmd and cmd[1] == '-p' and str(tmp_path) in cmd[2]
