You are taking a test: label H&E image tiles of colorectal tissue the way a pathologist did, from the images alone.

## Rules (strict)
- Use ONLY the files in this folder: <work>/sessions/c01/
- Do not read, list or search any other file or directory. Do not use the web. You may use the Read tool to view the images in the folder and Bash only to list this folder or print its text files.
- Write exactly one file: <work>/sessions/c01/answer.csv

## The sample
- Human colorectal cancer and normal colon tissue: tiles from H&E-stained sections (formalin-fixed, paraffin-embedded) of many patients.
- A pathologist outlined regions of one tissue type on each section; every tile was cut from inside one region and carries that region's label.
- The tiles are independent of each other (different sections, random order). Each tile shows about 112 µm × 112 µm (shown downsampled).

## Files
- `sheet_01.png` … `sheet_10.png`: the 480 tiles, 48 per sheet, each labelled with its tile id (S001–S480) under the tile.

## Categories (use exactly these names)
- **adipose**: mature fat cells: large empty-looking vacuoles with thin membranes and flattened nuclei at the edge
- **background**: no tissue: empty slide background
- **debris**: necrotic debris: granular eosinophilic material with nuclear fragments and dying cells, sometimes with blood
- **lymphocytes**: dense aggregates of lymphocytes: closely packed small round dark nuclei with scant cytoplasm
- **mucus**: extracellular mucin: pale, wispy or homogeneous acellular material, sometimes with a few floating cells
- **smooth muscle**: bundles of spindle cells with elongated blunt-ended nuclei and abundant eosinophilic cytoplasm
- **normal colon mucosa**: regular, evenly spaced crypts lined by columnar cells with goblet cells and basal nuclei, with lamina propria between them
- **cancer-associated stroma**: fibrous stroma around the tumour: fibroblasts and collagen with vessels and scattered inflammatory cells, without carcinoma glands
- **colorectal adenocarcinoma epithelium**: malignant glandular epithelium: crowded, irregular glands or sheets of cells with enlarged, stratified, dark nuclei

## Task
Look at every sheet, then give every one of the 480 tiles exactly one category from the list above (the one the pathologist assigned) and a confidence from 1 (guess) to 5 (certain).

## Output
Write <work>/sessions/c01/answer.csv as CSV with header `spot_id,label,confidence` and one row per tile (480 rows). Your final message: one line saying how many rows you wrote and how many tiles you gave to each category.
