You are labelling tissue regions on H&E image tiles of one section. The regions were defined on this same section by an earlier pass that looked at 480 other spots; your job is to assign the same regions to 421 more spots, as consistently with that pass as you can.

## Rules (strict)
- Use ONLY the files in this folder: <work>/sessions/caseA_p01/
- Do not read, list or search any other file or directory. Do not use the web. Do not run code that touches other paths. You may use the Read tool to view the images in the folder, and Bash only to list this folder, print its text files and write your output file.
- Write ONLY this one file: <work>/sessions/caseA_p01/answer.csv

## The sample
- Human breast: an invasive ductal carcinoma section, H&E stained.
- Each spot is a 100-µm square of the section (expression was measured there by imaging-based spatial transcriptomics).
- Each image tile is centred on one spot and shows about 112 µm × 112 µm at 0.5 µm/pixel (shown downsampled).
- The 421 spots of this folder are a random sample of the section.

## Files
- `overview.png`: low-resolution map of the whole section (every spot tile placed at its position). Use it for context.
- `regions.png`: one row per region, with example tiles that the earlier pass assigned to that region (its clearest ones). Use them to calibrate your labels.
- `sheet_01.png` … `sheet_09.png`: the 421 tiles to label, 48 per sheet, each labelled with its spot id (S0481-style) under the tile.
- `spots.csv`: spot_id, x, y (normalised position on the section, same orientation as overview.png).

## The 3 regions (name: description, as written by the earlier pass)
1. `invasive_tumour`: Sheets and nests of carcinoma cells infiltrating the stroma
2. `fibrous_stroma`: Collagenous stroma with few cells
3. `adipose`: Mature fat with thin septa; few nuclei

## Task
1. Look at the overview, regions.png and every sheet.
2. Assign every one of the 421 spots a primary region, optionally a secondary region with a weight (0–1, the share of the tile it covers), and a label confidence from 1 (guess) to 5 (certain).
3. Use only the 3 region names above, exactly as written. Do not add, rename or merge regions. If a tile fits none of them well, choose the closest one and give it a low confidence.

## Output
Write <work>/sessions/caseA_p01/answer.csv
Format: header `spot_id,primary,secondary,secondary_weight,label_confidence`, then one row per spot (all 421 ids of spots.csv exactly once, ids exactly as printed). Leave `secondary` empty and set `secondary_weight` to 0 when there is no secondary region. You may write the file in parts.
Your final message: one line saying how many rows you wrote.
