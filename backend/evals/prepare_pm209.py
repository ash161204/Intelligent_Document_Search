"""Convert PM209.zip (MPMQA, AAAI 2023) into one small JSONL file per split.

    python -m evals.prepare_pm209 path/to/PM209.zip path/to/output_dir

Every output row is one manual page: its text lines (with the printed size of each line, which the
chunker uses to spot headings) and the human-written questions whose answer is on that page.
The archive is read in place; nothing is unpacked.
"""

from __future__ import annotations

import json
import statistics
import sys
import zipfile
from collections import Counter
from pathlib import Path


def region_lines(region: dict) -> list[list]:
    """OCR words -> printed lines as [text, size]. Words are already in reading order."""
    lines: list[list[dict]] = []
    for word in region.get("ocr_info") or []:
        if not (word.get("word") or "").strip():
            continue
        box = word["bbox"]
        if lines:
            last = lines[-1][-1]["bbox"]
            same_line = abs((box["y"] + box["height"] / 2) - (last["y"] + last["height"] / 2)) < 0.6 * max(last["height"], box["height"])
            if same_line:
                lines[-1].append(word)
                continue
        lines.append([word])
    return [[" ".join(w["word"].strip() for w in line), round(statistics.median(w["bbox"]["height"] for w in line), 1)] for line in lines]


def convert(row: dict) -> dict:
    regions = {r["id"]: r for r in row["bounding_boxes"]}
    manual, _, number = row["id"].rpartition("_")
    questions = []
    for qa in row.get("qa_data") or []:
        relevant = qa["answer"].get("relevant") or []
        questions.append({
            "id": qa["id"],
            "question": qa["question"]["text"].strip(),
            "answer": qa["answer"]["text"].strip(),
            "regions": sorted({regions[r]["structure"] for r in relevant if r in regions}),
        })
    return {
        "manual": manual,
        "page": int(number),
        "image": row["image_filename"],
        "lines": [line for r in row["bounding_boxes"] for line in region_lines(r)],
        "questions": questions,
    }


def main() -> None:
    archive, out = Path(sys.argv[1]), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    manuals_by_split: dict[str, set[str]] = {}
    with zipfile.ZipFile(archive) as z:
        for split in ("train", "val", "test"):
            pages, questions, structures = 0, 0, Counter()
            manuals: set[str] = set()
            with z.open(f"PM209/data/{split}.jsonl") as src, open(out / f"{split}.jsonl", "w", encoding="utf-8") as dst:
                for raw in src:
                    page = convert(json.loads(raw))
                    dst.write(json.dumps(page, ensure_ascii=False) + "\n")
                    pages += 1
                    questions += len(page["questions"])
                    manuals.add(page["manual"])
                    structures.update(s for q in page["questions"] for s in q["regions"])
            manuals_by_split[split] = manuals
            print(f"{split:5} manuals={len(manuals):4} pages={pages:5} questions={questions:6} answer regions={dict(structures)}")
    shared = (manuals_by_split["train"] | manuals_by_split["val"]) & manuals_by_split["test"]
    print("manuals shared between test and train/val:", len(shared))


if __name__ == "__main__":
    main()
