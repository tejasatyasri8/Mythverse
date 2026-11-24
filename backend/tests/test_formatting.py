from app.services.formatting import (
    build_context,
    clean_llm_response,
    clean_passage,
    format_reference,
    passage_for_display,
)

# Same shape as the text built in app/embeddings/create_embeddings.py
BIBLE_RAW = """
    Bible

    Book:
    Genesis 1:1

    Chapter:
    1

    Verse:
    1

    Text:
    In the beginning God created the heaven and the earth. 
    """

GITA_RAW = """
    Bhagavad Gita

    Chapter 2
    Verse 47

    Sanskrit:
    कर्मण्येवाधिकारस्ते

    Translation:
    You have a right to perform your duty.

    Meaning:
    Act without attachment to results.
    """


def test_bible_passage_keeps_only_verse_text():
    assert passage_for_display(BIBLE_RAW) == (
        "In the beginning God created the heaven and the earth."
    )


def test_gita_passage_drops_sanskrit_and_keeps_translation_and_meaning():
    text = passage_for_display(GITA_RAW)

    assert "कर्मण्येवाधिकारस्ते" not in text
    assert text.startswith("You have a right to perform your duty.")
    assert "Meaning: Act without attachment to results." in text


def test_gita_verse_with_empty_translation_still_shows_meaning():
    raw = """
    Bhagavad Gita

    Chapter 1
    Verse 47

    Sanskrit:
    some sanskrit

    Translation:


    Meaning:
    Only the meaning exists.
    """

    assert passage_for_display(raw) == "Meaning: Only the meaning exists."


def test_unknown_format_is_just_cleaned():
    assert passage_for_display("   hello   \n\n\n   world ") == "hello\n\nworld"


def test_clean_passage_handles_none():
    assert clean_passage(None) == ""


def test_format_reference_prefers_explicit_reference():
    assert format_reference({"reference": "Psalms 23:1", "book": "Bible"}) == "Psalms 23:1"


def test_format_reference_builds_from_chapter_and_verse():
    meta = {"book": "Bhagavad Gita", "chapter": 2, "verse": 47, "reference": None}
    assert format_reference(meta) == "Bhagavad Gita 2:47"


def test_format_reference_falls_back_to_book_or_unknown():
    assert format_reference({"book": "Bible"}) == "Bible"
    assert format_reference({}) == "Unknown source"


def test_clean_llm_response_removes_thinking_and_code_blocks():
    raw = "<think>secret reasoning</think>Answer here ```code``` done"
    assert clean_llm_response(raw) == "Answer here  done"


def test_clean_llm_response_removes_unclosed_think_block():
    assert clean_llm_response("Visible<think>never finished") == "Visible"


def test_clean_llm_response_handles_empty():
    assert clean_llm_response(None) == ""
    assert clean_llm_response("") == ""


def test_build_context_labels_each_passage_with_its_reference():
    verses = [
        {
            "text": "Verse text one",
            "metadata": {"religion": "Hinduism", "book": "Bhagavad Gita", "chapter": 2, "verse": 47, "reference": "Bhagavad Gita 2:47"},
        },
        {
            "text": "Verse text two",
            "metadata": {"religion": "Hinduism", "book": "Bhagavad Gita", "chapter": 3, "verse": 1, "reference": None},
        },
    ]

    context = build_context(verses)

    assert "[Bhagavad Gita 2:47]" in context
    assert "[Bhagavad Gita 3:1]" in context
    assert "Verse text one" in context and "Verse text two" in context


def test_rerank_by_scores_orders_highest_first_and_is_stable():
    from app.services.formatting import rerank_by_scores

    results = [{"id": "a"}, {"id": "b"}, {"id": "c"}, {"id": "d"}]
    scores = [0.1, 0.9, 0.9, 0.5]

    assert [r["id"] for r in rerank_by_scores(results, scores)] == ["b", "c", "d", "a"]
