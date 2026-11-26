"""Images shown to the agent: tile sheets, the overview of a section and example tiles of each region."""
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFont

TILE = 160                 # side of a tile on a sheet, in pixels
LABEL = 24                 # height of the strip under a tile that carries the spot id
COLS, ROWS = 8, 6
PER_SHEET = COLS * ROWS    # 48 tiles per sheet

_FONTS = [
    '/usr/share/fonts/google-droid-sans-fonts/DroidSans.ttf',   # the font of the sheets in the paper's runs
    '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',
    '/usr/share/fonts/dejavu-sans-fonts/DejaVuSans.ttf',
    '/usr/share/fonts/dejavu/DejaVuSans.ttf',
    '/System/Library/Fonts/Supplemental/Arial.ttf',
    'C:/Windows/Fonts/arial.ttf',
]


def label_font(size=18):
    """Font of the spot ids. Set ZESTA_FONT to a .ttf file to choose one."""
    for path in [os.environ.get('ZESTA_FONT')] + _FONTS:
        if path and os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                pass
    return ImageFont.load_default()


def write_sheets(get_tile, ids, out_dir):
    """Write `sheet_01.png`, ... with 48 tiles each; `get_tile(i)` returns the TILE-pixel image of spot i.

    Returns the number of sheets."""
    font = label_font()
    n_sheets = int(np.ceil(len(ids) / PER_SHEET))
    for s in range(n_sheets):
        sheet = Image.new('RGB', (COLS * TILE, ROWS * (TILE + LABEL)), 'white')
        draw = ImageDraw.Draw(sheet)
        for k, j in enumerate(range(s * PER_SHEET, min(len(ids), (s + 1) * PER_SHEET))):
            c, r = k % COLS, k // COLS
            sheet.paste(get_tile(j), (c * TILE, r * (TILE + LABEL)))
            draw.text((c * TILE + 4, r * (TILE + LABEL) + TILE + 2), ids[j], fill='black', font=font)
        sheet.save(os.path.join(out_dir, f'sheet_{s + 1:02d}.png'))
    return n_sheets


def mosaic_overview(patches, xy_norm, path, width=1400, cell=12):
    """Overview built from the tiles themselves: every spot tile at `cell` pixels, placed at its normalised position.

    `xy_norm` holds the positions after the random flip and scaling to [0, 1]. The small tiles are pasted as stored
    (not mirrored), as in the paper's runs."""
    xy = patches.coords
    height = int(width * (np.ptp(xy[:, 1]) / np.ptp(xy[:, 0])))
    overview = Image.new('RGB', (width + cell, height + cell), 'white')
    img = patches.h5['img']
    for start in range(0, len(patches), 256):
        block = img[start:start + 256]
        for k in range(len(block)):
            i = start + k
            overview.paste(Image.fromarray(block[k]).resize((cell, cell)), (int(xy_norm[i, 0] * width), int(xy_norm[i, 1] * height)))
    overview.save(path)
    return overview.size


def image_overview(image, path, width=1400):
    """Overview of a whole-section image: the image itself, downsized to `width` pixels."""
    small = image.resize((width, int(image.height * width / image.width)))
    small.save(path)
    return small.size


def region_examples(names, tiles_by_region, path, n_examples=6, label_width=300):
    """One row per region with up to `n_examples` example tiles (used when more spots are labelled with fixed regions)."""
    font = label_font()
    sheet = Image.new('RGB', (label_width + n_examples * (TILE + 6), len(names) * (TILE + 10) + 6), 'white')
    draw = ImageDraw.Draw(sheet)
    for r, name in enumerate(names):
        y = 6 + r * (TILE + 10)
        tiles = tiles_by_region[name]
        draw.text((8, y + TILE // 2 - 22), f'{r + 1}. {name}', fill='black', font=font)
        draw.text((8, y + TILE // 2 + 4), f'({len(tiles)} examples)', fill=(110, 110, 110), font=font)
        for k, tile in enumerate(tiles):
            sheet.paste(tile, (label_width + k * (TILE + 6), y))
    sheet.save(path)
