Predict the expression of 50 genes in 48 spots of an H&E section (human breast, invasive ductal carcinoma; imaging-based spatial transcriptomics, counts summed in 100-um square pseudo-spots). For each test spot you get its tile and the 8 most similar spots, found by an image-embedding model, from another section of the same tissue type (a different patient), together with the MEASURED expression of those 8 neighbours.

Read ONLY files in this folder (no other files, no web): <work>/sessions/caseA_rag_p01/
- sheet_1.png ... sheet_4.png: each row is one test spot. First column = the test tile (labelled "<ID> TEST"); then its neighbours N1...N8 (N1 = most similar according to the embedding model).
- neighbours.csv: for each test spot and neighbour, the measured level of each gene, 0-10 (log1p counts rescaled per gene over all spots of the reference section; 0 = lowest, 10 = highest).
- genes.txt: the 50 genes.

Task: for every test spot and every gene, predict the level on the same 0-10 scale. Use the neighbours' measured values as your main evidence, but look at the images: judge which neighbours really resemble the test spot (tissue type, cell composition, cell density, fraction of the tile covered by tissue) and weight them accordingly; where the test spot differs from its neighbours, adjust using your knowledge of which cell types express each gene.

Write ONLY this one file: <work>/sessions/caseA_rag_p01/answer.csv
Format: header `test_id,` followed by the 50 genes in genes.txt order; one row per test spot (48 rows); numbers 0-10, one decimal allowed.
Your final message: one line saying how many rows you wrote.
