"""Readers for the input data.

Tiles come from a HEST-format patch file (one `.h5` per slide with `img`, `barcode` and `coords`, as in HEST-Bench) or are
cut out of a whole-section image around spot centres given in pixels. Expression is read from an AnnData file.
"""
import json
import os

import numpy as np
import pandas as pd
from PIL import Image

Image.MAX_IMAGE_PIXELS = None


def _text(value):
    return value.decode() if isinstance(value, bytes) else str(value)


class Patches:
    """A HEST-format patch file: `img` (N, H, W, 3) uint8, `barcode` (N, 1), `coords` (N, 2)."""

    def __init__(self, path):
        import h5py
        self.path = os.path.abspath(path)
        self.h5 = h5py.File(path, 'r')
        self.barcodes = np.array([_text(b[0]) for b in self.h5['barcode'][:]])
        self.coords = self.h5['coords'][:].astype(float)
        self._row = None

    def __len__(self):
        return len(self.barcodes)

    def row_of(self, barcode):
        if self._row is None:
            self._row = {b: i for i, b in enumerate(self.barcodes)}
        return self._row[barcode]

    def tile(self, row, size, flipx=False, flipy=False):
        """Tile of one spot, resized to `size` pixels and then mirrored if asked."""
        im = Image.fromarray(self.h5['img'][int(row)]).resize((size, size))
        if flipx:
            im = im.transpose(Image.FLIP_LEFT_RIGHT)
        if flipy:
            im = im.transpose(Image.FLIP_TOP_BOTTOM)
        return im


class SectionImage:
    """A whole-section image with spot centres in pixels.

    `coords` is a CSV with one row per spot: the first column is the barcode and the centre is in columns `x`, `y`
    (or `xaxis`, `yaxis`, the names used by STimage-1K4M).
    """

    def __init__(self, image, coords):
        self.path = os.path.abspath(image)
        self.image = Image.open(image).convert('RGB')
        table = pd.read_csv(coords, index_col=0)
        table.index = table.index.astype(str)
        cols = ('x', 'y') if 'x' in table.columns else ('xaxis', 'yaxis')
        self.table = table
        self.barcodes = np.array(table.index)
        self.coords = table[list(cols)].values.astype(float)
        self._row = None

    def __len__(self):
        return len(self.barcodes)

    def row_of(self, barcode):
        if self._row is None:
            self._row = {b: i for i, b in enumerate(self.barcodes)}
        return self._row[barcode]

    def tile(self, row, size, half):
        """Square crop of `2 * half` pixels around the spot centre, resized to `size` pixels."""
        x, y = self.coords[int(row)]
        return self.image.crop((int(x) - half, int(y) - half, int(x) + half, int(y) + half)).resize((size, size))


def read_genes(path):
    """Gene list from a HEST-Bench `var_50genes.json` (key `genes`) or a text file with one gene per line."""
    if str(path).endswith('.json'):
        return list(json.load(open(path))['genes'])
    return [line.strip() for line in open(path) if line.strip()]


def read_counts(adata_path, barcodes, genes):
    """Raw counts of `genes` at `barcodes` as a dense array (spots x genes)."""
    import anndata as ad
    a = ad.read_h5ad(adata_path)
    c = a[list(barcodes), list(genes)].X
    return c.toarray() if hasattr(c, 'toarray') else np.asarray(c)


def read_embeddings(path):
    """Tile embeddings (h5 with `barcodes` and `embeddings`), L2-normalised, as a table indexed by barcode."""
    import h5py
    with h5py.File(path, 'r') as f:
        barcodes = [_text(b[0]) if hasattr(b, '__len__') and not isinstance(b, (bytes, str)) else _text(b) for b in f['barcodes'][:]]
        emb = f['embeddings'][:].astype(np.float32)
    return pd.DataFrame(emb / np.linalg.norm(emb, axis=1, keepdims=True), index=barcodes)
