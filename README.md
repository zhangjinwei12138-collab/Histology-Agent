# ZeSTA

ZeSTA is a training-free agent for tissue region recognition and spatial gene expression prediction from H&E images.
It is built on a general-purpose multimodal large language model (Claude Opus 5.5) and works in two stages, the way a pathologist does:

1. **Read.** The agent looks at the tiles of a section, defines and names tissue regions, and assigns every spot to a region.
2. **Recall.** For each gene, it states a relative expression level (0-10) in each region, with a confidence and a one-line reason.

Each spot takes the levels of its region. No model is trained, and no paired histology and expression data are needed.

This repository holds the code of the agent:

| Task | What the agent gets | What it returns |
|---|---|---|
| Zero-shot expression prediction | tiles, an overview of the section, spot positions, gene names, one line describing the tissue | regions, a region for every spot, a level for every gene in every region |
| Region recognition with given categories | tiles, overview, spot positions, the name and a one-line definition of each category | one category and a confidence for every spot |
| Retrieval from a reference slide | each test tile with its 8 most similar reference tiles and their measured gene levels | a level for every gene at every test spot |

The trained layer that combines the agent with foundation-model features, and the baselines of the paper, are not part of this release.

## Requirements

- Python 3.9 or newer with `numpy`, `pandas`, `pillow`, `h5py`, `anndata` and `scikit-learn`.
- [Claude Code](https://claude.com/claude-code), signed in, to run the agent sessions. Claude Opus 5.5 needs version 2.1.280 or newer (`claude --version`).

```bash
git clone https://github.com/zhangjinwei12138-collab/Histology-Agent.git
cd Histology-Agent
pip install -e .
zesta --help
```

## Data

Expression prediction and retrieval read slides in the layout of [HEST-Bench](https://huggingface.co/datasets/MahmoodLab/hest-bench):

```
<HEST>/<TASK>/patches/<slide>.h5     tiles: img (N, 224, 224, 3), barcode (N, 1), coords (N, 2)
<HEST>/<TASK>/adata/<slide>.h5ad     raw counts, used only for scoring
<HEST>/<TASK>/var_50genes.json       the 50 genes of the task
```

Any slide stored in the same patch format works. Region recognition also accepts a whole-section image with a table of spot centres.

## Zero-shot expression prediction

The number of spots is chosen with `--spots`:

- `--spots 480` (default, the setting of the paper): one session on 480 spots sampled at random from the section.
- `--spots all`: the same first session, followed by sessions that assign its regions to every other spot of the section.
  All spots then take the gene levels stated in the first session.

```bash
HEST=/path/to/hest-bench

# 1. build the session: tile sheets, overview, positions, gene list and the task text
zesta expression prepare --work work --name caseA \
    --patches $HEST/COAD/patches/TENX147.h5 --genes $HEST/COAD/var_50genes.json \
    --task COAD --seed 1                       # add --spots all for every spot

# 2. run the agent, check its answer and audit the session
zesta run --work work caseA                    # with --spots all, the later sessions are built and run here too

# 3. predicted level (0-10) of every gene at every labelled spot
zesta expression predict --work work --name caseA --out caseA_pred.csv --labels caseA_regions.csv

# 4. Pearson correlation per gene against measured log1p counts
zesta expression score --work work --name caseA --adata $HEST/COAD/adata/TENX147.h5ad
```

`--task` selects the sample text of one of the nine HEST-Bench tasks (`zesta/tissues.py`).
For another tissue, give `--organ`, `--platform` and `--examples` instead:

```bash
zesta expression prepare ... \
    --organ "Human liver: a hepatocellular carcinoma resection section, H&E stained." \
    --platform visium \
    --examples "tumour, non-tumour liver parenchyma, fibrous septa, bile ducts, vessels, necrosis, immune infiltrate, fat or empty space"
```

## Region recognition with given categories

A scheme lists the categories with a one-line definition each. The schemes of the paper are built in
(`zesta regions schemes`), and a JSON file of the same form can be given instead (see `zesta/schemes/`).

```bash
# tiles cut out of a whole-section image; spots.csv has the columns barcode, x, y (spot centres in image pixels)
zesta regions prepare --work work --name r01 --scheme her2_breast --seed 1 \
    --image section.png --coords spots.csv --tile-px 300

zesta run --work work r01

# expert labels: a CSV with the barcode in the first column
zesta regions score --work work --name r01 --truth expert_labels.csv --label-column label
```

Options of `zesta regions prepare`:

- `--spots 480` (default) samples 480 spots; `--spots all` labels every spot, in several sessions if the section has more than `--part-size` spots.
- `--patches slide.h5` takes the tiles from a HEST-format patch file instead of cutting them out of the image.
- `--candidates barcodes.txt` restricts the spots, for example to those that have an expert label.
- `--tiles-only` gives the agent the tiles without the overview and the spot positions.
- A scheme of kind `tiles` (such as `crc_9class`) labels independent tiles listed in `--tile-list`.

`zesta regions score` takes several session names and pools their spots, and reports accuracy, macro-F1, Cohen's kappa, the F1 of each category and the accuracy at each level of the agent's stated confidence.

## Retrieval from a reference slide

If one slide with measured expression is available, the agent can use it as a reference.
For each test spot, the eight reference spots with the most similar tile embedding are retrieved.
The agent sees the test tile, the neighbour tiles and their measured levels, and predicts every gene at the test spot.
One session handles 48 test spots.

The embeddings are read from h5 files with `barcodes` and `embeddings` (the paper uses UNI features of the HEST-Bench tiles).

```bash
zesta retrieval prepare --work work --name caseA --embeddings $EMB/TENX147.h5 \
    --reference $HEST/COAD/patches/TENX111.h5 $HEST/COAD/adata/TENX111.h5ad $EMB/TENX111.h5

zesta run --work work caseA --jobs 5
zesta retrieval score --work work --name caseA --adata $HEST/COAD/adata/TENX147.h5ad
```

If the zero-shot session `caseA` exists, retrieval uses the same spots, and the score table also lists the zero-shot prediction on them.
Otherwise give `--patches`, `--genes`, `--task` and `--seed` to `zesta retrieval prepare`.

## Blind protocol

Every session is a fresh run of the agent in its own folder.

- The session folder holds only what the agent may see: images, positions, gene or category names, the task text, and for retrieval the measured levels of the reference spots. The key that maps spot ids to barcodes is stored outside it.
- Spot ids are anonymous. In expression runs, the tiles and the positions are randomly flipped.
- `zesta run` starts the session with no web tools, no sub-agents and no MCP servers. The file tools are confined to the session folder, so the agent can read and write nothing outside it. Shell commands other than read-only ones (listing and printing files) are denied.
- The full event stream of the session is saved. `zesta audit` lists the tools that were used and every path in a tool call that lies outside the session folder. A session that touched anything else should be discarded.

The agent sees the path of its folder, so session names and the work folder must not name the sample. `zesta` refuses a session whose path contains the slide name.

```
work/sessions/<name>/    the folder of one session (TASK.md, images, tables)
work/keys/<name>.csv     spot id -> barcode, never shown to the agent
work/answers/<name>.*    the checked answer of the session
work/logs/<name>.jsonl   event stream of the session
```

## Running sessions by other means

`zesta run` calls `claude -p` once per session. `zesta run --dry-run` prints the commands without running them.
A session can also be started by hand, for example as a sub-agent of an interactive Claude Code session, with this one-line prompt:

```
Read the file <work>/sessions/<name>/TASK.md and follow its instructions exactly. It says which files you may read and which single file, if any, you may write.
```

Afterwards, `zesta collect --work work <name>` checks and stores the answer file of the session
(`--answer final_message.txt` for the first session of an expression run, whose answer is its final message),
and `zesta audit --transcript <file> --allowed <session folder>` audits a Claude Code transcript.

## Cost

A zero-shot expression session on 480 spots uses about 0.75 M tokens, a region-recognition session about 1.25 M, and retrieval about 6.5 M tokens over its ten sessions. `zesta run` prints the turns, the duration and the cost of each session.

## Reproducibility

- The inputs of a session are fully determined by the data and `--seed`: the same seed gives the same spots, spot ids, flips and images.
- The task texts are generated by `zesta/prompts.py`; rendered examples are in `docs/example_prompts/`.
- The answers of the agent vary from run to run and depend on the model version, so the scores of a new run will differ somewhat from published numbers.

## Tests

```bash
pip install -e ".[test]"
pytest tests
```

The tests build a small synthetic slide and run every step except the agent itself.

## License

The code is released under the MIT License (see [LICENSE](LICENSE)).

## Citation

```
ZeSTA: A Training-Free Multimodal LLM Agent for Tissue Region Recognition and Spatial Gene Expression Prediction from H&E.
Anonymous submission, under review.
```
