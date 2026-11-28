"""Retrieval evaluation for MythVerse.

Compares retrieval set-ups on the same question set:

    dense        question -> dense vector search
    hyde         HyDE passage -> dense vector search        (what the app did before)
    hybrid       question -> dense + BM25, fused with RRF
    hybrid+hyde  HyDE passage (dense) + question (BM25), fused with RRF
    dense+rerank   dense search, then a cross-encoder re-scores the top candidates
    hybrid+rerank  hybrid search, then the cross-encoder re-scores the top candidates

Run from the backend/ folder:

    python -m evaluation.rag_evaluation                       # all four
    python -m evaluation.rag_evaluation --configs dense,hyde  # a subset
    python -m evaluation.rag_evaluation --limit 20            # quick smoke test

HyDE passages are cached in evaluation/results/hyde_cache.json so the LLM is
called only once per question, no matter how many configurations you compare.
Results are written to evaluation/results/<tag>.md and <tag>.json (default tag: latest).
"""

import argparse
import json
import re
import time
from pathlib import Path

from app.config import DENSE_MODEL, HYDE_MODEL, QDRANT_COLLECTION
from app.retriever.book_retriever import generate_hypothetical_document_strict, search_book

EVAL_DIR = Path(__file__).resolve().parent
DATASET_PATH = EVAL_DIR / "rag_dataset.json"
RESULTS_DIR = EVAL_DIR / "results"
HYDE_CACHE_PATH = RESULTS_DIR / "hyde_cache.json"

TOP_K = 100

# Groq's free tier limits output tokens per minute, so HyDE calls are retried after a pause.
MAX_HYDE_ATTEMPTS = 8
HYDE_RETRY_WAIT_SECONDS = 20
CUTOFFS = (1, 3, 5, 10, 100)

CONFIGS = {
    "dense": {"mode": "dense", "use_hyde": False},
    "hyde": {"mode": "dense", "use_hyde": True},
    "hybrid": {"mode": "hybrid", "use_hyde": False},
    "hybrid+hyde": {"mode": "hybrid", "use_hyde": True},
    "dense+rerank": {"mode": "dense", "use_hyde": False, "rerank": True},
    "hybrid+rerank": {"mode": "hybrid", "use_hyde": False, "rerank": True},
}


def normalize(text):
    """Normalize text for easier reference matching."""
    return re.sub(r"\s+", " ", text.strip().lower())


def reference_matches(result, expected_reference):
    """
    Check whether a retrieved result matches an expected scripture reference.
    """

    metadata = result["metadata"]

    book = metadata.get("book", "")
    chapter = str(metadata.get("chapter", "")).strip()
    verse = str(metadata.get("verse", "")).strip()

    # Bhagavad Gita
    if book == "Bhagavad Gita":

        match = re.search(r"(\d+):(\d+)", expected_reference)

        if not match:
            return False

        return chapter == match.group(1) and verse == match.group(2)

    # Bible
    if book == "Bible":

        reference = metadata.get("reference")

        if not reference:
            return False

        actual_reference = re.sub(r"^psalm\b", "psalms", normalize(str(reference)))
        expected = re.sub(r"^psalm\b", "psalms", normalize(expected_reference))

        return actual_reference == expected

    return False


def get_expected_references(item):
    expected_references = item.get("expected_references")

    if expected_references is None:
        expected_reference = item.get("expected_reference")

        if expected_reference is None:
            raise KeyError(
                "Dataset must contain 'expected_references' or 'expected_reference'"
            )

        expected_references = [expected_reference]

    return expected_references


def load_hyde_cache():
    if HYDE_CACHE_PATH.exists():
        return json.loads(HYDE_CACHE_PATH.read_text(encoding="utf-8"))
    return {}


def save_hyde_cache(cache):
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    HYDE_CACHE_PATH.write_text(
        json.dumps(cache, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


def get_hyde_text(item, cache):
    # The model name is part of the key: passages written by one model are never
    # reused when HYDE_MODEL changes, so no need to delete the cache by hand.
    key = f"{HYDE_MODEL}|{item['religion']}|{item['book']}|{item['question']}"

    cached = cache.get(key)

    # An entry equal to the question itself is a leftover from an earlier failed call
    # (the old code cached the raw-query fallback), so it is regenerated.
    if cached and cached != item["question"]:
        return cached

    for attempt in range(1, MAX_HYDE_ATTEMPTS + 1):
        try:
            text = generate_hypothetical_document_strict(
                item["question"], item["religion"], item["book"]
            )
            cache[key] = text
            save_hyde_cache(cache)
            return text

        except Exception as error:
            print(
                f"\nHyDE attempt {attempt}/{MAX_HYDE_ATTEMPTS} failed: "
                f"{str(error)[:120]} -- waiting {HYDE_RETRY_WAIT_SECONDS}s"
            )
            time.sleep(HYDE_RETRY_WAIT_SECONDS)

    # Never fall back silently: a fallback would make a "HyDE" row secretly a dense row.
    raise RuntimeError(
        "HyDE kept failing for: " + item["question"]
        + ". Wait a few minutes and run again; passages already written are saved."
    )


def first_hit_rank(results, expected_references):
    for rank, result in enumerate(results, start=1):
        if any(reference_matches(result, expected) for expected in expected_references):
            return rank
    return None


def evaluate_config(dataset, name, settings, hyde_cache):
    hits = {cutoff: 0 for cutoff in CUTOFFS}
    reciprocal_rank_sum = 0.0

    for index, item in enumerate(dataset, start=1):
        hyde_text = get_hyde_text(item, hyde_cache) if settings["use_hyde"] else None

        results = search_book(
            query=item["question"],
            religion=item["religion"],
            book=item["book"],
            top_k=TOP_K,
            mode=settings["mode"],
            use_hyde=settings["use_hyde"],
            hyde_text=hyde_text,
            rerank=settings.get("rerank", False),
        )

        rank = first_hit_rank(results, get_expected_references(item))

        if rank is not None:
            for cutoff in CUTOFFS:
                if rank <= cutoff:
                    hits[cutoff] += 1
            reciprocal_rank_sum += 1 / rank

        print(f"[{name}] {index}/{len(dataset)}", end="\r")

    total = len(dataset)

    label = f"{name} [{HYDE_MODEL}]" if settings["use_hyde"] else name

    return {
        "config": label,
        "hyde_model": HYDE_MODEL if settings["use_hyde"] else None,
        "questions": total,
        **{f"recall@{cutoff}": hits[cutoff] / total for cutoff in CUTOFFS},
        "mrr": reciprocal_rank_sum / total,
    }


def to_markdown(rows):
    header = "| Config | Recall@1 | Recall@3 | Recall@5 | Recall@10 | Recall@100 | MRR |"
    divider = "|---|---|---|---|---|---|---|"

    lines = [header, divider]

    for row in rows:
        lines.append(
            f"| {row['config']} "
            f"| {row['recall@1']:.1%} "
            f"| {row['recall@3']:.1%} "
            f"| {row['recall@5']:.1%} "
            f"| {row['recall@10']:.1%} "
            f"| {row['recall@100']:.1%} "
            f"| {row['mrr']:.3f} |"
        )

    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="MythVerse retrieval evaluation")
    parser.add_argument(
        "--configs",
        default=",".join(CONFIGS),
        help=f"comma separated, from: {', '.join(CONFIGS)}",
    )
    parser.add_argument("--limit", type=int, default=None, help="only use the first N questions")
    parser.add_argument(
        "--dataset",
        default=None,
        help="question file (default rag_dataset.json; use evaluation/rag_dataset_pooled.json for the widened labels)",
    )
    parser.add_argument(
        "--tag",
        default="latest",
        help="name for the result files, e.g. --tag bge_pooled writes results/bge_pooled.md",
    )
    args = parser.parse_args()

    names = [name.strip() for name in args.configs.split(",") if name.strip()]
    unknown = [name for name in names if name not in CONFIGS]
    if unknown:
        parser.error(f"unknown config(s): {', '.join(unknown)}")

    dataset_path = Path(args.dataset) if args.dataset else DATASET_PATH
    dataset = json.loads(dataset_path.read_text(encoding="utf-8"))
    if args.limit:
        dataset = dataset[: args.limit]

    hyde_cache = load_hyde_cache()

    rows = [
        evaluate_config(dataset, name, CONFIGS[name], hyde_cache)
        for name in names
    ]

    table = to_markdown(rows)
    uses_hyde = any(CONFIGS[name]["use_hyde"] for name in names)
    note = (
        f"Collection: {QDRANT_COLLECTION} | embedding model: {DENSE_MODEL} | questions: {dataset_path.name}\n"
    )
    if uses_hyde:
        note += f"HyDE model used for HyDE rows: {HYDE_MODEL}\n"
    note += "\n"

    print("\n")
    print(f"MYTHVERSE RETRIEVAL EVALUATION ({len(dataset)} questions)")
    print(note.strip())
    print(table)

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    (RESULTS_DIR / f"{args.tag}.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    (RESULTS_DIR / f"{args.tag}.md").write_text(note + table + "\n", encoding="utf-8")
    print(f"\nSaved to {RESULTS_DIR}")


if __name__ == "__main__":
    main()
