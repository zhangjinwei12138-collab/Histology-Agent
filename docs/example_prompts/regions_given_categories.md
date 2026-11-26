You are taking a test: annotate a breast cancer H&E section the way a pathologist did, from the images alone.

## Rules (strict)
- Use ONLY the files in this folder: <work>/sessions/r01/
- Do not read, list or search any other file or directory. Do not use the web. You may use the Read tool to view the images in the folder and Bash only to list this folder or print its text files.
- Write exactly one file: <work>/sessions/r01/answer.csv

## The sample
- Human breast: a HER2-positive breast cancer section, H&E stained, from a spatial transcriptomics study (spots 100 µm in diameter, 200 µm apart).
- A pathologist annotated regions on the whole section; each spot takes the label of the region it lies in, so a mixed tile gets the label of its surrounding region.
- Each image tile is centred on one spot and shows about 110 µm × 110 µm (shown downsampled).

## Files
- `overview.png`: low-resolution image of the whole section. Use it for context.
- `sheet_01.png` … `sheet_10.png`: the 480 tiles, 48 per sheet, each labelled with its spot id (S001–S480) under the tile.
- `spots.csv`: spot_id, x, y (normalised position on the section, same orientation as overview.png).

## Categories (use exactly these names)
- **invasive cancer**: carcinoma cells infiltrating the stroma as sheets, nests, cords or single cells, outside any preserved duct outline
- **cancer in situ**: carcinoma cells filling ducts whose rounded outline is preserved (ductal carcinoma in situ: solid, cribriform or comedo pattern, sometimes with central necrosis)
- **breast glands**: normal or benign breast ducts and lobules (acini with bland epithelium and myoepithelium) and their loose specialised stroma
- **immune infiltrate**: areas dominated by dense lymphocytes or plasma cells (lymphoid aggregates, heavily inflamed stroma)
- **connective tissue**: fibrous or collagenous stroma with fibroblasts and vessels, without tumour cells
- **adipose tissue**: mature fat cells

## Task
Look at the overview and every sheet, then give every one of the 480 spots exactly one category from the list above (the one the pathologist would most likely have assigned) and a confidence from 1 (guess) to 5 (certain).

## Output
Write <work>/sessions/r01/answer.csv as CSV with header `spot_id,label,confidence` and one row per spot (480 rows). Your final message: one line saying how many rows you wrote and how many spots you gave to each category.
