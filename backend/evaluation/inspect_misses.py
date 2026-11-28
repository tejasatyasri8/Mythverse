"""Step 1: look at the questions where search misses, and what it returned instead.

Run from backend/:

    python -m evaluation.inspect_misses

Writes evaluation/results/misses.txt (UTF-8). Open that file in VS Code.
It lists every question whose expected verse is NOT in the top 10, the rank of the
best expected verse (or "not in top 100"), and the top 3 verses the search returned.
"""

import argparse
import json
from pathlib import Path

from app.config import DENSE_MODEL, QDRANT_COLLECTION
from app.retriever.book_retriever import search_book
from evaluation.rag_evaluation import (
    DATASET_PATH,
    RESULTS_DIR,
    first_hit_rank,
    get_expected_references,
)


def one_line(text, limit=170):
    return " ".join((text or "").split())[:limit]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", default=None)
    parser.add_argument("--mode", default="dense")
    args = parser.parse_args()

    dataset_path = Path(args.dataset) if args.dataset else DATASET_PATH
    dataset = json.loads(dataset_path.read_text(encoding="utf-8"))

    lines = []
    misses = 0

    for index, item in enumerate(dataset, start=1):
        results = search_book(
            query=item["question"],
            religion=item["religion"],
            book=item["book"],
            top_k=100,
            mode=args.mode,
            use_hyde=False,
            rerank=False,
        )

        expected = get_expected_references(item)
        rank = first_hit_rank(results, expected)

        print(f"{index}/{len(dataset)}", end="\r")

        if rank is not None and rank <= 10:
            continue

        misses += 1
        where = f"rank {rank}" if rank else "not in top 100"

        lines.append(f"Q{index}: {item['question']}  [{item['book']}]")
        lines.append(f"  expected: {', '.join(expected)}  ->  best expected verse: {where}")
        for result in results[:3]:
            lines.append(
                f"  got: {result['metadata']['reference']} | {one_line(result['text'])}"
            )
        lines.append("")

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    out = RESULTS_DIR / "misses.txt"
    header = (
        f"Collection: {QDRANT_COLLECTION} | model: {DENSE_MODEL} | mode: {args.mode}\n"
        f"{misses} of {len(dataset)} questions have no expected verse in the top 10\n\n"
    )
    out.write_text(header + "\n".join(lines), encoding="utf-8")

    print(f"\n{misses} of {len(dataset)} questions miss the top 10.")
    print(f"Read the details in: {out}")


if __name__ == "__main__":
    main()
