"""Task texts given to the agent (written to TASK.md in each session folder).

The wording is that of the paper's runs. Only the folder paths, the counts (spots, sheets, genes) and the sample text
change from one session to the next. Do not edit the wording when reproducing results.
"""

# One-line prompt that starts a session. The full task sits in TASK.md inside the session folder.
LAUNCH = ('Read the file {folder}/TASK.md and follow its instructions exactly. '
          'It says which files you may read and which single file, if any, you may write.')


def _id_range(ids):
    return f'{ids[0]}–{ids[-1]}'


def _platform_lines(tissue, n_genes):
    if tissue['platform'] == 'xenium':
        expr = ('- Expression was measured by imaging-based spatial transcriptomics with a targeted gene panel; '
                'counts are summed in 100-µm square pseudo-spots.')
        tile = '- Each image tile is centred on one spot and shows about 112 µm × 112 µm at 0.5 µm/pixel (shown downsampled).'
    else:
        expr = ('- Expression was measured by sequencing-based spatial transcriptomics (spots 55 µm in diameter, 100 µm apart); '
                f'you predict {n_genes} of the measured genes.')
        tile = ('- Each image tile is centred on one spot and shows about 112 µm × 112 µm at 0.5 µm/pixel (shown downsampled), '
                'so it includes some tissue around the spot.')
    return expr, tile


def expression(folder, tissue, ids, n_sheets, n_genes, sampled=True):
    """Zero-shot run: define regions, assign every spot, score every gene in every region."""
    n = len(ids)
    expr, tile = _platform_lines(tissue, n_genes)
    if sampled:
        which = f'- {n} spots were sampled at random from the section.'
        tiles = f'the {n} sampled tiles'
    else:
        which = f'- All {n} spots of the section are included.'
        tiles = f'the {n} tiles'
    return f"""You are taking a blind test: predict spatial gene expression from H&E images alone, and state how confident you are.

## Rules (strict)
- Use ONLY the files in this folder: {folder}/
- Do not read, list or search any other file or directory. Do not use the web. Do not run code that touches other paths. You may use the Read tool to view the images in the folder (and Bash only to list this folder or print its text files).
- Do not write any files. Return everything in your final message.

## The sample
- {tissue['organ']}
{expr}
{tile}
{which}

## Files
- `overview.png`: low-resolution map of the whole section (every spot tile placed at its position). Use it for context.
- `sheet_01.png` … `sheet_{n_sheets:02d}.png`: {tiles}, 48 per sheet, each labelled with its spot id ({_id_range(ids)}) under the tile.
- `spots.csv`: spot_id, x, y (normalised position on the section, same orientation as overview.png).
- `genes.txt`: the {n_genes} genes to predict.

## Task
1. Look at the overview and every sheet.
2. Define 5–10 tissue categories that you think matter for these {n_genes} genes (for example {tissue['examples']}). Use your own judgement.
3. Assign every one of the {n} spots a primary category, optionally a secondary category with a weight (0–1, the share of the tile it covers), and a label confidence from 1 (guess) to 5 (certain).
4. For each of the {n_genes} genes, give a relative expression level from 0 (absent) to 10 (highest in this section) for every category, a confidence from 1 (guess) to 5 (certain) that your ordering of categories is right for this gene, and a one-line reason.

## Output
Your final message must be a single JSON object and nothing else:
{{
  "categories": [{{"name": "...", "description": "..."}}],
  "spots": [{{"id": "S001", "primary": "...", "secondary": "... or null", "secondary_weight": 0.0, "label_confidence": 1}}],
  "genes": [{{"gene": "GENE", "levels": {{"<category name>": 0}}, "confidence": 1, "reason": "..."}}],
  "notes": "anything that limited your predictions"
}}
Include all {n} spots and all {n_genes} genes; category names in "levels" must match "categories" exactly."""


def extension(folder, out_file, tissue, ids, n_sheets, categories, n_first):
    """All-spots mode: assign the regions of the first pass to further spots of the same section."""
    n = len(ids)
    if tissue['platform'] == 'xenium':
        spot = '- Each spot is a 100-µm square of the section (expression was measured there by imaging-based spatial transcriptomics).'
        tile = '- Each image tile is centred on one spot and shows about 112 µm × 112 µm at 0.5 µm/pixel (shown downsampled).'
    else:
        spot = ('- Each spot is 55 µm in diameter, 100 µm from its neighbours '
                '(expression was measured there by sequencing-based spatial transcriptomics).')
        tile = ('- Each image tile is centred on one spot and shows about 112 µm × 112 µm at 0.5 µm/pixel (shown downsampled), '
                'so it includes some tissue around the spot.')
    regions = '\n'.join(f"{i + 1}. `{c['name']}`: {c['description']}" for i, c in enumerate(categories))
    k = len(categories)
    return f"""You are labelling tissue regions on H&E image tiles of one section. The regions were defined on this same section by an earlier pass that looked at {n_first} other spots; your job is to assign the same regions to {n} more spots, as consistently with that pass as you can.

## Rules (strict)
- Use ONLY the files in this folder: {folder}/
- Do not read, list or search any other file or directory. Do not use the web. Do not run code that touches other paths. You may use the Read tool to view the images in the folder, and Bash only to list this folder, print its text files and write your output file.
- Write ONLY this one file: {out_file}

## The sample
- {tissue['organ']}
{spot}
{tile}
- The {n} spots of this folder are a random sample of the section.

## Files
- `overview.png`: low-resolution map of the whole section (every spot tile placed at its position). Use it for context.
- `regions.png`: one row per region, with example tiles that the earlier pass assigned to that region (its clearest ones). Use them to calibrate your labels.
- `sheet_01.png` … `sheet_{n_sheets:02d}.png`: the {n} tiles to label, 48 per sheet, each labelled with its spot id ({ids[0]}-style) under the tile.
- `spots.csv`: spot_id, x, y (normalised position on the section, same orientation as overview.png).

## The {k} regions (name: description, as written by the earlier pass)
{regions}

## Task
1. Look at the overview, regions.png and every sheet.
2. Assign every one of the {n} spots a primary region, optionally a secondary region with a weight (0–1, the share of the tile it covers), and a label confidence from 1 (guess) to 5 (certain).
3. Use only the {k} region names above, exactly as written. Do not add, rename or merge regions. If a tile fits none of them well, choose the closest one and give it a low confidence.

## Output
Write {out_file}
Format: header `spot_id,primary,secondary,secondary_weight,label_confidence`, then one row per spot (all {n} ids of spots.csv exactly once, ids exactly as printed). Leave `secondary` empty and set `secondary_weight` to 0 when there is no secondary region. You may write the file in parts.
Your final message: one line saying how many rows you wrote.
"""


def _category_lines(scheme):
    return '\n'.join(f"- **{c['name']}**: {c['definition']}" for c in scheme['categories'])


def regions(folder, out_file, scheme, ids, n_sheets, tiles_only=False):
    """Region recognition with given categories on one section (names and one-line definitions only)."""
    n = len(ids)
    um = scheme['tile_um']
    text = f"""You are taking a test: annotate {scheme['title']} the way a pathologist did, from the images alone.

## Rules (strict)
- Use ONLY the files in this folder: {folder}/
- Do not read, list or search any other file or directory. Do not use the web. You may use the Read tool to view the images in the folder and Bash only to list this folder or print its text files.
- Write exactly one file: {out_file}

## The sample
- {scheme['sample']}, from a spatial transcriptomics study ({scheme['spots']}).
- A pathologist annotated regions on the whole section; each spot takes the label of the region it lies in, so a mixed tile gets the label of its surrounding region.
- Each image tile is centred on one spot and shows about {um} µm × {um} µm (shown downsampled).

## Files
- `overview.png`: low-resolution image of the whole section. Use it for context.
- `sheet_01.png` … `sheet_{n_sheets:02d}.png`: the {n} tiles, 48 per sheet, each labelled with its spot id ({_id_range(ids)}) under the tile.
- `spots.csv`: spot_id, x, y (normalised position on the section, same orientation as overview.png).

## Categories (use exactly these names)
{_category_lines(scheme)}

## Task
Look at the overview and every sheet, then give every one of the {n} spots exactly one category from the list above (the one the pathologist would most likely have assigned) and a confidence from 1 (guess) to 5 (certain).

## Output
Write {out_file} as CSV with header `spot_id,label,confidence` and one row per spot ({n} rows). Your final message: one line saying how many rows you wrote and how many spots you gave to each category.
"""
    if tiles_only:
        text = _tiles_only(text)
    return text


_TILES_ONLY_LINE = ('- All tiles are from this one section and are shown in random order: neither the order of the tiles nor the spot ids '
                    'tell where a tile lies on the section.\n')


def _tiles_only(text):
    """The tiles-only variant: the same task without the overview and the spot positions."""
    def swap(t, old, new):
        assert t.count(old) == 1, old
        return t.replace(old, new)
    text = swap(text, '- `overview.png`: low-resolution image of the whole section. Use it for context.\n', '')
    text = swap(text, '- `spots.csv`: spot_id, x, y (normalised position on the section, same orientation as overview.png).\n', '')
    text = swap(text, 'Look at the overview and every sheet, then', 'Look at every sheet, then')
    text = swap(text, '(shown downsampled).\n', '(shown downsampled).\n' + _TILES_ONLY_LINE)
    return text


def tiles(folder, out_file, scheme, ids, n_sheets):
    """Classification of independent tiles (a tile benchmark: no section, so no overview and no positions)."""
    n = len(ids)
    return f"""You are taking a test: label {scheme['title']} the way a pathologist did, from the images alone.

## Rules (strict)
- Use ONLY the files in this folder: {folder}/
- Do not read, list or search any other file or directory. Do not use the web. You may use the Read tool to view the images in the folder and Bash only to list this folder or print its text files.
- Write exactly one file: {out_file}

## The sample
- {scheme['sample']}.
- A pathologist outlined regions of one tissue type on each section; every tile was cut from inside one region and carries that region's label.
- The tiles are independent of each other (different sections, random order). Each tile shows about 112 µm × 112 µm (shown downsampled).

## Files
- `sheet_01.png` … `sheet_{n_sheets:02d}.png`: the {n} tiles, 48 per sheet, each labelled with its tile id ({_id_range(ids)}) under the tile.

## Categories (use exactly these names)
{_category_lines(scheme)}

## Task
Look at every sheet, then give every one of the {n} tiles exactly one category from the list above (the one the pathologist assigned) and a confidence from 1 (guess) to 5 (certain).

## Output
Write {out_file} as CSV with header `spot_id,label,confidence` and one row per tile ({n} rows). Your final message: one line saying how many rows you wrote and how many tiles you gave to each category.
"""


def retrieval_line(tissue):
    """Short description of the section used in the first sentence of a retrieval task."""
    if tissue['platform'] == 'xenium':
        return tissue['short'] + '; imaging-based spatial transcriptomics, counts summed in 100-um square pseudo-spots'
    return tissue['short'] + '; sequencing-based spatial transcriptomics, spots 55 um wide, 100 um apart'


def retrieval(folder, out_file, tissue, n_spots, n_sheets, n_genes, k=8):
    """Retrieval from a reference slide: predict from the test tile, its k nearest reference tiles and their measured levels."""
    return f"""Predict the expression of {n_genes} genes in {n_spots} spots of an H&E section ({retrieval_line(tissue)}). For each test spot you get its tile and the {k} most similar spots, found by an image-embedding model, from another section of the same tissue type (a different patient), together with the MEASURED expression of those {k} neighbours.

Read ONLY files in this folder (no other files, no web): {folder}/
- sheet_1.png ... sheet_{n_sheets}.png: each row is one test spot. First column = the test tile (labelled "<ID> TEST"); then its neighbours N1...N{k} (N1 = most similar according to the embedding model).
- neighbours.csv: for each test spot and neighbour, the measured level of each gene, 0-10 (log1p counts rescaled per gene over all spots of the reference section; 0 = lowest, 10 = highest).
- genes.txt: the {n_genes} genes.

Task: for every test spot and every gene, predict the level on the same 0-10 scale. Use the neighbours' measured values as your main evidence, but look at the images: judge which neighbours really resemble the test spot (tissue type, cell composition, cell density, fraction of the tile covered by tissue) and weight them accordingly; where the test spot differs from its neighbours, adjust using your knowledge of which cell types express each gene.

Write ONLY this one file: {out_file}
Format: header `test_id,` followed by the {n_genes} genes in genes.txt order; one row per test spot ({n_spots} rows); numbers 0-10, one decimal allowed.
Your final message: one line saying how many rows you wrote."""
