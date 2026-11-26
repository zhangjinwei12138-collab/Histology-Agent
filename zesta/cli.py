"""Command line of ZeSTA. Run `zesta --help` or `zesta <command> --help`."""
import argparse
import os
import sys
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

from . import agent, audit as audit_mod, expression, regions, retrieval, tissues
from .workspace import Work

pd.set_option('display.width', 200)


def _spots(value):
    return 'all' if value == 'all' else int(value)


def _tissue(args):
    return tissues.get(args.task, args.organ, None, args.platform, args.examples)


def _add_tissue(p):
    p.add_argument('--task', help=f'HEST-Bench task with built-in sample text: {", ".join(tissues.TISSUES)}')
    p.add_argument('--organ', help='for another tissue: one-line description of the section, e.g. "Human liver: a ... section, H&E stained."')
    p.add_argument('--platform', choices=['xenium', 'visium'], help='for another tissue: imaging-based pseudo-spots or sequencing-based spots')
    p.add_argument('--examples', help='for another tissue: examples of tissue categories, comma-separated')


# ---------------------------------------------------------------- expression
def expression_prepare(args):
    info = expression.prepare(Work(args.work), args.name, args.patches, args.genes, _tissue(args), args.seed, args.spots)
    print(f'session {args.name}: {info["spots"]} of {info["of"]} spots on {info["sheets"]} sheets -> {info["session"]}')
    if args.spots == 'all':
        print('all-spots mode: `zesta run` labels the other spots after this first session')


def expression_extend(args):
    built = expression.extend(Work(args.work), args.name)
    print(f'{len(built)} later sessions built: {" ".join(built)}' if built else 'the first session already covers every spot')


def expression_predict(args):
    pred, table = expression.predict(Work(args.work), args.name)
    pred.round(3).to_csv(args.out)
    if args.labels:
        table.to_csv(args.labels, index=False)
    print(f'{len(pred)} spots x {pred.shape[1]} genes -> {args.out}')


def expression_score(args):
    compare = dict(c.split('=', 1) for c in args.compare or [])
    summary, per_gene = expression.score(Work(args.work), args.name, args.adata, compare)
    print(summary.round(3).to_string(index=False))
    if args.out:
        per_gene.round(4).to_csv(args.out, index=False)


# ---------------------------------------------------------------- regions
def regions_schemes(args):
    for name in regions.builtin_schemes():
        s = regions.load_scheme(name)
        print(f'{name:18s} {len(s["categories"])} categories: ' + ', '.join(c['name'] for c in s['categories']))


def regions_prepare(args):
    candidates = [l.strip() for l in open(args.candidates) if l.strip()] if args.candidates else None
    tile_files = [l.strip() for l in open(args.tile_list) if l.strip()] if args.tile_list else None
    built = regions.prepare(Work(args.work), args.name, regions.load_scheme(args.scheme), args.seed, image=args.image, coords=args.coords,
                            tile_px=args.tile_px, patches=args.patches, tile_files=tile_files, spots=args.spots, part_size=args.part_size,
                            candidates=candidates, tiles_only=args.tiles_only, coords_prefix=args.coords_prefix)
    print(f'{len(built)} session(s) built: {" ".join(built)}')


def regions_score(args):
    truth = pd.read_csv(args.truth, index_col=0, dtype=str)[args.label_column]
    truth.index = truth.index.astype(str)
    work = Work(args.work)
    if args.map_labels:
        scheme = work.meta(regions.sessions_of(work, args.name[0])[0])['scheme']
        truth = truth.map(scheme.get('label_map', {}))
    metrics, f1, by_conf, table = regions.score(work, args.name, truth)
    print(f'{metrics["n"]} scored spots: accuracy {metrics["accuracy"]:.3f}, macro-F1 {metrics["macro_F1"]:.3f}, kappa {metrics["kappa"]:.3f}')
    print('\nF1 per category\n' + f1.round(3).to_string())
    print('\naccuracy by stated confidence\n' + by_conf.round(3).to_string())
    if args.out:
        table.to_csv(args.out, index=False)


# ---------------------------------------------------------------- retrieval
def retrieval_prepare(args):
    tissue = _tissue(args) if (args.task or args.organ) else None
    built = retrieval.prepare(Work(args.work), args.name, args.embeddings, args.reference, args.patches, args.genes, tissue, args.seed, args.spots)
    print(f'{len(built)} retrieval sessions built: {built[0]} ... {built[-1]}')


def retrieval_score(args):
    summary, per_gene = retrieval.score(Work(args.work), args.name, args.adata)
    print(summary.round(3).to_string())
    if args.out:
        per_gene.round(4).to_csv(args.out)


# ---------------------------------------------------------------- running sessions
def _pending(work, names):
    out = []
    for name in names:
        found = work.sessions(name)
        if not found:
            sys.exit(f'no session {name} in {work.root}')
        out += [n for n in found if not work.has_answer(n) and n not in out]
    return out


def _run_one(work, name, args):
    summary = agent.run(work, name, args.model, args.tools, args.claude, args.claude_arg or [])
    ok, messages = agent.collect(work, name)
    check = audit_mod.audit(work, name)
    clean = not check['outside'] and not check['web']
    cost = f', ${summary["cost_usd"]:.2f}' if summary.get('cost_usd') else ''
    print(f'{name}: {"answer stored" if ok else "NO VALID ANSWER"}; audit {"clean" if clean else "NOT CLEAN"}; '
          f'{summary.get("turns")} turns, {summary.get("minutes")} min{cost}', flush=True)
    if summary.get('is_error') or summary.get('exit_code'):
        print(f'   the run ended with an error: {str(summary.get("final_message"))[:300]} (see {work.log_path(name)}.stderr)')
    for m in messages:
        print(f'   {m}')
    for p in check['outside']:
        print(f'   path outside the session folder: {p}')
    return ok


def run(args):
    work = Work(args.work)
    todo = _pending(work, args.name)
    if args.dry_run:
        for name in todo:
            print(f'# {name}\ncd {work.session(name)} && ' + ' '.join(repr(c) if ' ' in c else c for c in agent.command(work.session(name), args.model, args.tools, args.claude, args.claude_arg or [])))
        return
    while todo:
        print(f'running {len(todo)} session(s): {" ".join(todo)}', flush=True)
        with ThreadPoolExecutor(max_workers=args.jobs) as pool:
            done = list(pool.map(lambda n: _run_one(work, n, args), todo))
        todo = []
        if args.no_extend:
            break
        for name in args.name:                              # all-spots mode: build and run the later sessions
            if os.path.exists(work.meta_path(name)):
                meta = work.meta(name)
                if meta['kind'] == 'expression' and meta['mode'] == 'all' and work.has_answer(name) and not work.parts(name, 'extension'):
                    todo += expression.extend(work, name)
        if not all(done) and not todo:
            sys.exit(1)


def collect(args):
    work = Work(args.work)
    text = open(args.answer).read() if args.answer else None
    for name in ([args.name[0]] if text else _pending(work, args.name)):
        ok, messages = agent.collect(work, name, text)
        print(f'{name}: {"answer stored" if ok else "NO VALID ANSWER"}')
        for m in messages:
            print(f'   {m}')


def audit(args):
    if not args.transcript and not args.work:
        sys.exit('give --work, or --transcript with --allowed')
    work = Work(args.work) if args.work else None
    if args.transcript:
        report = {args.transcript: audit_mod.audit_log(args.transcript, args.allowed or [])}
    else:
        report = {n: audit_mod.audit(work, n) for name in (args.name or [None]) for n in work.sessions(name) if os.path.exists(work.log_path(n))}
    bad = 0
    for name, r in report.items():
        clean = not r['outside'] and not r['web']
        bad += not clean
        print(f'{name}: {"clean" if clean else "NOT CLEAN"}; tools {r["tools"]}')
        for p in r['outside']:
            print(f'   path outside the allowed folders: {p}')
    print(f'{len(report)} session(s) audited, {bad} not clean')
    sys.exit(1 if bad else 0)


def status(args):
    work = Work(args.work)
    rows = []
    for n in work.sessions(args.name[0] if args.name else None):
        m = work.meta(n)
        rows.append(dict(session=n, kind=m['kind'], spots=m.get('n'), answer='yes' if work.has_answer(n) else '-',
                         log='yes' if os.path.exists(work.log_path(n)) else '-'))
    print(pd.DataFrame(rows).to_string(index=False) if rows else 'no sessions')


# ---------------------------------------------------------------- parser
def build_parser():
    ap = argparse.ArgumentParser(prog='zesta', description=__doc__)
    top = ap.add_subparsers(dest='command', required=True)

    def group(name, text):
        g = top.add_parser(name, help=text, description=text)
        return g.add_subparsers(dest='step', required=True)

    def sub(parent, name, func, text):
        p = parent.add_parser(name, help=text, description=text)
        p.add_argument('--work', required=True, help='work folder (sessions, keys, answers, logs)')
        p.set_defaults(func=func)
        return p

    ex = group('expression', 'zero-shot expression prediction: read the regions of a section, recall the level of each gene')
    p = sub(ex, 'prepare', expression_prepare, 'build the first session of a slide from a HEST-format patch file')
    p.add_argument('--name', required=True, help='neutral session name, e.g. caseA (the agent sees it in the folder path)')
    p.add_argument('--patches', required=True, help='patch file of the slide (.h5 with img, barcode, coords)')
    p.add_argument('--genes', required=True, help='genes to predict: var_50genes.json of HEST-Bench or a text file, one gene per line')
    p.add_argument('--seed', type=int, required=True, help='seed of the spot sample, the spot order and the flips')
    p.add_argument('--spots', type=_spots, default=480, help='480 (default): one session on 480 sampled spots; all: every spot of the section')
    _add_tissue(p)
    p = sub(ex, 'extend', expression_extend, 'all-spots mode: build the sessions for the spots the first session did not see (`zesta run` does this itself)')
    p.add_argument('--name', required=True)
    p = sub(ex, 'predict', expression_predict, 'write the predicted level (0-10) of every gene at every labelled spot')
    p.add_argument('--name', required=True)
    p.add_argument('--out', required=True, help='CSV: barcode, one column per gene')
    p.add_argument('--labels', help='also write the region labels of the spots to this CSV')
    p = sub(ex, 'score', expression_score, 'Pearson per gene against measured log1p counts')
    p.add_argument('--name', required=True)
    p.add_argument('--adata', required=True, help='AnnData file of the slide with raw counts')
    p.add_argument('--compare', action='append', metavar='NAME=CSV', help='predictions of another method on the same slide (barcode, genes)')
    p.add_argument('--out', help='write the per-gene correlations to this CSV')

    rg = group('regions', 'region recognition with given categories (names and one-line definitions)')
    p = rg.add_parser('schemes', help='list the built-in category schemes')
    p.set_defaults(func=regions_schemes)
    p = sub(rg, 'prepare', regions_prepare, 'build the session(s) of one section')
    p.add_argument('--name', required=True, help='neutral session name')
    p.add_argument('--scheme', required=True, help='built-in scheme name or a JSON file (see zesta/schemes/)')
    p.add_argument('--seed', type=int, required=True)
    p.add_argument('--image', help='whole-section image')
    p.add_argument('--coords', help='CSV of spot centres in image pixels: barcode, x, y')
    p.add_argument('--tile-px', type=int, help='side of the square cut out of the image around each spot, in image pixels')
    p.add_argument('--patches', help='HEST-format patch file (tiles); with --image, the overview and positions come from the image')
    p.add_argument('--coords-prefix', default='', help='text to put before the patch barcodes to match the barcodes of --coords')
    p.add_argument('--tile-list', help='for schemes of kind "tiles": text file with one tile image path per line')
    p.add_argument('--candidates', help='text file with the barcodes that may be sampled (default: all spots)')
    p.add_argument('--spots', type=_spots, default=480, help='480 (default): sample 480 spots; all: every spot')
    p.add_argument('--part-size', type=int, default=480, help='with --spots all: at most this many spots per session')
    p.add_argument('--tiles-only', action='store_true', help='give the tiles without the overview and the spot positions')
    p = sub(rg, 'score', regions_score, 'accuracy, macro-F1 and Cohen\'s kappa against expert labels, pooled over the sessions')
    p.add_argument('--name', required=True, nargs='+')
    p.add_argument('--truth', required=True, help='CSV with the barcode in the first column and the expert label in --label-column')
    p.add_argument('--label-column', default='label')
    p.add_argument('--map-labels', action='store_true', help='translate raw labels with the label_map of the scheme')
    p.add_argument('--out', help='write the per-spot table to this CSV')

    rt = group('retrieval', 'retrieval from a reference slide with measured expression')
    p = sub(rt, 'prepare', retrieval_prepare, 'build the retrieval sessions of one test slide (48 test spots each)')
    p.add_argument('--name', required=True, help='name of the slide\'s zero-shot session, or a new neutral name')
    p.add_argument('--embeddings', required=True, help='tile embeddings of the test slide (.h5 with barcodes, embeddings)')
    p.add_argument('--reference', required=True, nargs=3, action='append', metavar=('PATCHES', 'ADATA', 'EMBEDDINGS'), help='one reference slide; repeat for several')
    p.add_argument('--patches', help='patch file of the test slide (not needed if the zero-shot session exists)')
    p.add_argument('--genes'); p.add_argument('--seed', type=int)
    p.add_argument('--spots', type=_spots, default=480, help='480 (default) or all; ignored if the zero-shot session exists')
    _add_tissue(p)
    p = sub(rt, 'score', retrieval_score, 'Pearson per gene against measured log1p counts')
    p.add_argument('--name', required=True); p.add_argument('--adata', required=True); p.add_argument('--out')

    def session_command(name, func, text):
        p = top.add_parser(name, help=text, description=text)
        p.add_argument('--work', required=name != 'audit', help='work folder')
        p.add_argument('name', nargs='*' if name in ('status', 'audit') else '+', help='session name(s); sessions built from them (parts) are included')
        p.set_defaults(func=func)
        return p

    p = session_command('run', run, 'run the sessions that have no answer yet with Claude Code, then check and audit them')
    p.add_argument('--model', default=agent.DEFAULT_MODEL)
    p.add_argument('--jobs', type=int, default=1, help='sessions run at the same time')
    p.add_argument('--claude', default='claude', help='path of the Claude Code command')
    p.add_argument('--tools', default=agent.DEFAULT_TOOLS, help='tools available to the session')
    p.add_argument('--claude-arg', action='append', help='extra argument passed to the Claude Code command (repeatable)')
    p.add_argument('--no-extend', action='store_true', help='all-spots mode: stop after the first session')
    p.add_argument('--dry-run', action='store_true', help='print the commands instead of running them')
    p = session_command('collect', collect, 'check and store the answers of sessions that were run by other means')
    p.add_argument('--answer', help='file with the final message of the session (for a first expression session)')
    p = session_command('audit', audit, 'list the tools used and every path touched outside the session folder')
    p.add_argument('--transcript', help='audit this event stream or Claude Code transcript instead')
    p.add_argument('--allowed', action='append', help='with --transcript: folder the session may touch (repeatable)')
    session_command('status', status, 'list the sessions of a work folder')
    return ap


def main(argv=None):
    args = build_parser().parse_args(argv)
    args.func(args)


if __name__ == '__main__':
    main()
