"""Check the AI judge by hand.

Picks 20 verses the judge APPROVED and 10 it REJECTED at random, and writes the question
and the verse text to evaluation/results/spot_check.txt (UTF-8). Open it in VS Code and
mark each one yourself. Then:

    precision = approved verses you agree with / 20
    misses    = rejected verses you think were actually fine / 10

Verse text is read from the local files in backend/data (no Qdrant needed).

Run from backend/:

    python -m evaluation.spot_check
"""

import json
import random
from pathlib import Path

EVAL_DIR = Path(__file__).resolve().parent
BACKEND_DIR = EVAL_DIR.parent
RESULTS_DIR = EVAL_DIR / "results"
JUDGMENTS_PATH = RESULTS_DIR / "judgments.json"

GITA_PATH = BACKEND_DIR / "data" / "hinduism" / "processed" / "bhagavad_gita.json"
BIBLE_PATH = BACKEND_DIR / "data" / "christianity" / "processed" / "bible.json"


def load_verses():
    """Return {'2:47': text} for the Gita and {'Psalms 23:1': text} for the Bible."""
    verses = {}

    for verse in json.loads(GITA_PATH.read_text(encoding="utf-8")):
        text = (verse.get("translation") or "").strip() or (verse.get("meaning") or "").strip()
        verses[f"{verse['chapter']}:{verse['verse']}"] = text

    for verse in json.loads(BIBLE_PATH.read_text(encoding="utf-8")):
        verses[str(verse["reference"])] = (verse.get("text") or "").strip()

    return verses


def main():
    judgments = json.loads(JUDGMENTS_PATH.read_text(encoding="utf-8"))
    verses = load_verses()
    random.seed(7)

    approved = [k for k, ok in judgments.items() if ok]
    rejected = [k for k, ok in judgments.items() if not ok]
    print(f"Judge approved {len(approved)} extra verses and rejected {len(rejected)}.")

    lines = []
    for title, keys, count in (
        ("APPROVED by the judge: do you agree it answers the question?  (write Y or N)", approved, 20),
        ("REJECTED by the judge: was it actually a good answer?  (write Y if yes)", rejected, 10),
    ):
        lines.append("=" * 70)
        lines.append(title)
        lines.append("=" * 70)

        for number, key in enumerate(random.sample(keys, min(count, len(keys))), start=1):
            religion, book, question, reference = key.split("|", 3)
            text = " ".join(verses.get(reference, "(verse not found)").split())[:350]
            lines.append(f"{number}. Q: {question}")
            lines.append(f"   {reference}: {text}")
            lines.append("   Your mark: ")
            lines.append("")

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    out = RESULTS_DIR / "spot_check.txt"
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"Open and mark: {out}")


if __name__ == "__main__":
    main()
