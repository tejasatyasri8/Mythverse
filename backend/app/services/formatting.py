"""Pure text helpers (no network / no heavy imports) so they are easy to unit test."""

import re


def clean_llm_response(content: str | None) -> str:
    """
    Remove reasoning/thinking blocks and stray markdown code blocks
    before returning the final answer to the user.
    """

    if not content:
        return ""

    # <think>...</think>
    content = re.sub(
        r"<think>.*?</think>", "", content, flags=re.DOTALL | re.IGNORECASE
    )

    # Unclosed <think> block (response cut off while "thinking")
    content = re.sub(r"<think>.*$", "", content, flags=re.DOTALL | re.IGNORECASE)

    # Stray markdown code blocks
    content = re.sub(r"```.*?```", "", content, flags=re.DOTALL)

    return content.strip()


def clean_passage(text: str | None) -> str:
    """Strip the indentation that the indexing f-strings add and collapse blank lines."""

    lines = [line.strip() for line in (text or "").splitlines()]

    cleaned: list[str] = []
    for line in lines:
        if line == "" and (not cleaned or cleaned[-1] == ""):
            continue
        cleaned.append(line)

    return "\n".join(cleaned).strip()


def passage_for_display(raw_text: str | None) -> str:
    """
    The text stored in Qdrant is a labelled template ("Bible / Book: ... / Text: ...").
    For showing to the user and for the LLM we only want the readable part:
      - Bible: the verse text
      - Bhagavad Gita: translation + meaning (Sanskrit is dropped)
    """

    text = clean_passage(raw_text)

    match = re.search(r"(?:^|\n)Text:\n(.*)$", text, flags=re.DOTALL)
    if match:
        return match.group(1).strip()

    match = re.search(r"(?:^|\n)Translation:\n(.*)$", text, flags=re.DOTALL)
    if match:
        body = match.group(1).strip()
        # (?:^|\n+) also covers verses whose translation is empty ("Meaning:" comes first)
        body = re.sub(r"(?:^|\n+)Meaning:\n", "\n\nMeaning: ", body)
        return body.strip()

    return text


def format_reference(metadata: dict) -> str:
    """Human readable citation, e.g. 'Bhagavad Gita 2:47' or 'Genesis 1:1'."""

    reference = metadata.get("reference")
    if reference:
        return str(reference)

    book = metadata.get("book")
    chapter = metadata.get("chapter")
    verse = metadata.get("verse")

    if book and chapter is not None and verse is not None:
        return f"{book} {chapter}:{verse}"

    return str(book) if book else "Unknown source"


def rerank_by_scores(results: list[dict], scores) -> list[dict]:
    """Sort results by the given scores (highest first); ties keep the original order."""

    order = sorted(range(len(results)), key=lambda i: -float(scores[i]))
    return [results[i] for i in order]


def build_context(verses: list[dict]) -> str:
    """Context block for the LLM: every passage is labelled with the reference it must cite."""

    blocks = []

    for verse in verses:
        metadata = verse["metadata"]
        reference = metadata.get("reference") or format_reference(metadata)

        blocks.append(
            f"[{reference}]\n"
            f"Religion: {metadata.get('religion')}\n"
            f"Book: {metadata.get('book')}\n\n"
            f"{verse['text']}"
        )

    return "\n\n--------------------\n\n".join(blocks)
