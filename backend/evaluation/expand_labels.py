"""Step 2: make the test fairer by finding more valid verses for each question.

Why: a question like "what does the Gita say about duty" has many good answers, but the
test only accepts the 3 verses written in rag_dataset.json. A search that returns a
perfectly good 4th verse is scored as a miss.

How (pooling + LLM judge, a standard way to build search tests):
  1. Search the question with dense and hybrid search and pool the top results.
  2. Ask the LLM to judge, strictly, which pooled verses really answer the question.
  3. Write rag_dataset_pooled.json = original verses + the verses the judge approved.

Run it once per search set-up (collection + model) you want to compare, so that no set-up
is favoured because only its results were judged. Judgements are cached in
evaluation/results/judgments.json, so repeated runs only judge new verses.

Run from backend/ (see the guide for the exact commands):

    python -m evaluation.expand_labels
"""

import argparse
import json
import re
import time
from pathlib import Path

from app.config import DENSE_MODEL, MODEL_NAME, QDRANT_COLLECTION
from app.retriever.book_retriever import search_book
from app.services.formatting import clean_llm_response
from app.services.groq_client import client as llm_client
from evaluation.rag_evaluation import DATASET_PATH, EVAL_DIR, RESULTS_DIR, get_expected_references

JUDGMENTS_PATH = RESULTS_DIR / "judgments.json"
POOLED_PATH = EVAL_DIR / "rag_dataset_pooled.json"

MAX_ATTEMPTS = 6
RETRY_WAIT_SECONDS = 20

SYSTEM_PROMPT = (
    "You judge search results for a scripture question-answering app. "
    "For the question, decide which numbered passages DIRECTLY address it or clearly "
    "support an answer to it. Be strict: a passage that is only loosely related, or "
    "just shares a keyword, is NOT relevant. "
    "Reply with ONLY a JSON list of the relevant passage numbers, for example [1, 4]. "
    "Reply [] if none are relevant."
)


def result_reference(result):
    """Reference in the same format the dataset uses: '2:47' for the Gita, 'Psalms 23:1' for the Bible."""
    metadata = result["metadata"]
    if metadata.get("book") == "Bhagavad Gita":
        return f"{metadata.get('chapter')}:{metadata.get('verse')}"
    return str(metadata.get("reference"))


def load_json(path, default):
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return default


def parse_relevant(text, count):
    """Pull the JSON list of passage numbers out of the model's reply."""
    matches = re.findall(r"\[[\d,\s]*\]", clean_llm_response(text))
    if not matches:
        raise ValueError(f"no JSON list in reply: {text!r}")
    numbers = json.loads(matches[-1])
    return {n for n in numbers if isinstance(n, int) and 1 <= n <= count}


def judge(question, candidates):
    """Ask the LLM which candidates are relevant. Returns a set of 1-based numbers."""
    passages = "\n\n".join(
        f"[{i}] {' '.join(c['text'].split())[:450]}" for i, c in enumerate(candidates, start=1)
    )
    user = f"Question: {question}\n\nPassages:\n{passages}"

    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            response = llm_client.chat.completions.create(
                model=MODEL_NAME,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user},
                ],
                temperature=0,
                max_tokens=2000,
            )
            return parse_relevant(response.choices[0].message.content, len(candidates))
        except Exception as error:
            print(f"\n  judge attempt {attempt}/{MAX_ATTEMPTS} failed: {str(error)[:100]} -- waiting")
            time.sleep(RETRY_WAIT_SECONDS)

    raise RuntimeError("The judge kept failing. Wait a few minutes and run again; progress is saved.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--depth", type=int, default=10, help="how many top results per retriever to pool")
    parser.add_argument("--limit", type=int, default=None, help="only the first N questions (smoke test)")
    args = parser.parse_args()

    dataset = json.loads(DATASET_PATH.read_text(encoding="utf-8"))
    if args.limit:
        dataset = dataset[: args.limit]

    judgments = load_json(JUDGMENTS_PATH, {})
    print(f"Pooling from collection '{QDRANT_COLLECTION}' with model '{DENSE_MODEL}'")

    for index, item in enumerate(dataset, start=1):
        original = get_expected_references(item)

        pooled = {}
        for mode in ("dense", "hybrid"):
            results = search_book(
                query=item["question"],
                religion=item["religion"],
                book=item["book"],
                top_k=args.depth,
                mode=mode,
                use_hyde=False,
                rerank=False,
            )
            for result in results:
                pooled.setdefault(result_reference(result), result)

        def key(reference):
            return f"{item['religion']}|{item['book']}|{item['question']}|{reference}"

        # Original verses are accepted without judging; only judge verses not seen before.
        todo = [
            (reference, result)
            for reference, result in pooled.items()
            if reference not in original and key(reference) not in judgments
        ]

        if todo:
            relevant = judge(item["question"], [result for _, result in todo])
            for number, (reference, _) in enumerate(todo, start=1):
                judgments[key(reference)] = number in relevant

            RESULTS_DIR.mkdir(parents=True, exist_ok=True)
            JUDGMENTS_PATH.write_text(json.dumps(judgments, indent=1, ensure_ascii=False), encoding="utf-8")
            time.sleep(2)

        print(f"judged {index}/{len(dataset)}", end="\r")

    # Build the pooled dataset from everything judged so far.
    expanded = []
    before = after = 0

    for item in load_json(DATASET_PATH, []):
        original = get_expected_references(item)
        prefix = f"{item['religion']}|{item['book']}|{item['question']}|"
        approved = [k[len(prefix):] for k, ok in judgments.items() if ok and k.startswith(prefix)]

        merged = list(dict.fromkeys(original + approved))
        before += len(original)
        after += len(merged)

        expanded.append({**{k: v for k, v in item.items() if k != "expected_reference"}, "expected_references": merged})

    POOLED_PATH.write_text(json.dumps(expanded, indent=2, ensure_ascii=False), encoding="utf-8")

    total = len(expanded)
    print(f"\nValid verses per question: {before / total:.1f} before, {after / total:.1f} after judging")
    print(f"Wrote {POOLED_PATH}")


if __name__ == "__main__":
    main()
