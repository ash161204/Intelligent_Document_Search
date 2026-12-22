# Measuring the search

**Question:** given one manual and one question about it, does the app find the page with the answer?

**Data:** [PM209](https://github.com/AIM3-RUC/MPMQA) (Zhang et al., *MPMQA: Multimodal Question Answering on Product Manuals*, AAAI 2023): 209 real manuals from 27 brands, 10,018 pages and 22,021 questions written by people. Every question has exactly one correct page. The split is the authors' own, and no manual appears in two parts.

| Part | Manuals | Pages | Questions | Used for |
|---|---|---|---|---|
| train | 146 | 7,004 | 15,839 | not used |
| validation | 21 | 1,011 | 2,257 | choosing settings |
| **test** | 42 | 2,003 | 3,925 | **the final score only** |

**Before** is this project's earlier document search (commit `2a85e19`), run unmodified with each page as one document. **After** is the code the app runs now.

## Result on the test part

3,925 questions, 42 manuals. Settings were fixed before this was run, and it was run once.

| | Recall@1 | Recall@3 | Recall@5 | MRR@10 |
|---|---|---|---|---|
| Before | 0.658 | 0.878 | 0.924 | 0.772 |
| After, without re-ranking | 0.717 | 0.899 | 0.943 | 0.814 |
| **After** | **0.805** | **0.930** | **0.957** | **0.871** |
| Gain in points (95% interval) | +14.8 (12.5 to 16.7) | +5.2 (3.3 to 6.8) | +3.3 (1.9 to 4.2) | |

Median search time was 591 ms on a laptop CPU that was busy with other work.

- **Recall@K**: how often the correct page is among the first K results. **MRR**: 1 if it is first, ½ if second, and so on, averaged.
- The intervals resample whole manuals, because questions about one manual are alike.

## What was tried (validation part)

| Setting | Tried | Kept | Why |
|---|---|---|---|
| Passage length | 50, 80, 120 words | 80 | 120 was worse; 50 was about equal but needs 43% more vectors |
| Combining keyword and meaning ranks | meaning ×1, ×1.5, ×2.5; k = 10, 60 | ×1, k = 10 | best Recall@5 |
| Passages re-ranked | 10, 20, 30 | 20 | 30 added time, not accuracy |
| "May not cover that" limit | 0.01 to 0.99 | 0.1 | on 200 questions put to a manual of another brand, it warned on 92%; it warned wrongly on 4% of correct first results |

## Limits of these numbers

- PM209's text comes from OCR of page pictures. Uploaded PDFs usually have cleaner text, so results may differ.
- The questions are mostly about features and use, not faults, and were written by people looking at the page. Real users describe problems more loosely ("why does it stink"), which is harder.
- This benchmark measures finding the page, not the guided help. That has its own check, below.

## Guided help

`run_guide.py` compares the guide with and without its checker, and with and without picture reading, on the same questions. Half of the checker questions are put to another brand's manual, where the right reply is "not covered". An AI grades the replies against the human-written answers, so read a sample of the saved replies before quoting a number. **No results yet:** it needs an API key.

```bash
python -m evals.run_guide DATA_DIR PM209.zip RESULTS_DIR checker 40
python -m evals.run_guide DATA_DIR PM209.zip RESULTS_DIR pictures 40
```

It saves every reply, so if the free quota runs out, the same command continues later.

## Run it again

```bash
# from backend/, with requirements-dev.txt installed. PM209.zip is linked in the MPMQA repository.
python -m evals.prepare_pm209 PM209.zip DATA_DIR
python -m evals.tune DATA_DIR first
python -m evals.tune DATA_DIR rerank
python -m evals.calibrate DATA_DIR
python -m evals.run_techfix DATA_DIR RESULTS_DIR test
```

The "before" score needs the old code and its own environment; see the top of `run_original.py`.
