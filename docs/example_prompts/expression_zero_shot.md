You are taking a blind test: predict spatial gene expression from H&E images alone, and state how confident you are.

## Rules (strict)
- Use ONLY the files in this folder: <work>/sessions/caseA/
- Do not read, list or search any other file or directory. Do not use the web. Do not run code that touches other paths. You may use the Read tool to view the images in the folder (and Bash only to list this folder or print its text files).
- Do not write any files. Return everything in your final message.

## The sample
- Human breast: an invasive ductal carcinoma section, H&E stained.
- Expression was measured by imaging-based spatial transcriptomics with a targeted gene panel; counts are summed in 100-µm square pseudo-spots.
- Each image tile is centred on one spot and shows about 112 µm × 112 µm at 0.5 µm/pixel (shown downsampled).
- 480 spots were sampled at random from the section.

## Files
- `overview.png`: low-resolution map of the whole section (every spot tile placed at its position). Use it for context.
- `sheet_01.png` … `sheet_10.png`: the 480 sampled tiles, 48 per sheet, each labelled with its spot id (S001–S480) under the tile.
- `spots.csv`: spot_id, x, y (normalised position on the section, same orientation as overview.png).
- `genes.txt`: the 50 genes to predict.

## Task
1. Look at the overview and every sheet.
2. Define 5–10 tissue categories that you think matter for these 50 genes (for example invasive tumour, ductal carcinoma in situ, normal ducts and lobules, fibrous stroma, immune infiltrate, vessels, necrosis, fat or empty space). Use your own judgement.
3. Assign every one of the 480 spots a primary category, optionally a secondary category with a weight (0–1, the share of the tile it covers), and a label confidence from 1 (guess) to 5 (certain).
4. For each of the 50 genes, give a relative expression level from 0 (absent) to 10 (highest in this section) for every category, a confidence from 1 (guess) to 5 (certain) that your ordering of categories is right for this gene, and a one-line reason.

## Output
Your final message must be a single JSON object and nothing else:
{
  "categories": [{"name": "...", "description": "..."}],
  "spots": [{"id": "S001", "primary": "...", "secondary": "... or null", "secondary_weight": 0.0, "label_confidence": 1}],
  "genes": [{"gene": "GENE", "levels": {"<category name>": 0}, "confidence": 1, "reason": "..."}],
  "notes": "anything that limited your predictions"
}
Include all 480 spots and all 50 genes; category names in "levels" must match "categories" exactly.
