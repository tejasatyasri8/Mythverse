import logging

from app.config import MODEL_NAME
from app.models.chat_models import HistoryItem
from app.retriever.book_retriever import search_book
from app.services.formatting import build_context, clean_llm_response
from app.services.groq_client import client

logger = logging.getLogger(__name__)

MAX_HISTORY_MESSAGES = 6
TOP_K = 5


class GenerationError(Exception):
    """Raised when retrieval or the LLM fails, so the API can return a proper error status."""


SYSTEM_MESSAGE = {
    "role": "system",
    "content": (
        "You are MythVerse, a wise and concise scripture knowledge assistant. "
        "Answer the user's question directly and naturally using ONLY the provided scripture context.\n\n"
        "Core Rules:\n"
        "1. Use only the supplied scripture context to answer.\n"
        "2. Do not use outside knowledge or add unverified details.\n"
        "3. If the context is insufficient, clearly state that the selected scripture does not provide enough information.\n"
        "4. Keep explanations clear, concise, and beginner-friendly without using rigid or multi-section headings.\n"
        "5. If the user greets you (e.g., Hello, Namaste, Vanakkam, Hi, etc.) or offers a casual acknowledgment, respond warmly and briefly as a scripture assistant without forcing scripture verses into the greeting.\n"
        "6. When you rely on a passage, cite it in square brackets using exactly the reference shown above that passage in the context, "
        "for example [Bhagavad Gita 2:47] or [Genesis 1:1]. Never cite a reference that is not in the context.\n"
        "8. If the passages do not directly address the question, say so in one sentence, then give the closest principle. Never overstate what a verse says."
    ),
}

GREETINGS = {"hi", "hello", "hey", "greetings", "namaste"}

GREETING_REPLY = (
    "Hello! 🙏 I'm MythVerse, your scripture knowledge assistant. "
    "Ask me anything about the scripture you selected and I'll answer from its verses."
)


def _history_messages(history: list[HistoryItem] | None) -> list[dict]:
    return [
        {"role": item.role, "content": item.content}
        for item in (history or [])[-MAX_HISTORY_MESSAGES:]
    ]


def _ask_llm(messages: list[dict]) -> str:
    response = client.chat.completions.create(
        model=MODEL_NAME,
        messages=messages,
    )

    answer = clean_llm_response(response.choices[0].message.content)

    if not answer:
        raise GenerationError("The model returned an empty answer")

    return answer


def generate_response(
    user_message: str,
    mode: str,

    religion: str | None = None,
    holy_book: str | None = None,

    first_religion: str | None = None,
    first_book: str | None = None,

    second_religion: str | None = None,
    second_book: str | None = None,

    history: list[HistoryItem] | None = None,
) -> dict:
    """Retrieve passages, ask the LLM, and return {"answer": str, "sources": list}.

    The caller (routes/chat.py) has already validated that the scripture fields
    needed for the chosen mode are present.
    Raises GenerationError if retrieval or the LLM fails.
    """

    if user_message.strip().lower().strip("!. ") in GREETINGS:
        return {"answer": GREETING_REPLY, "sources": []}

    try:
        messages: list = [SYSTEM_MESSAGE, *_history_messages(history)]

        # =================================
        # SINGLE MODE
        # =================================

        if mode == "single":
            verses = search_book(
                query=user_message,
                religion=religion,
                book=holy_book,
                top_k=TOP_K,
            )

            if not verses:
                return {
                    "answer": "I couldn't find relevant teachings in the selected scripture.",
                    "sources": [],
                }

            messages.append(
                {
                    "role": "user",
                    "content": (
                        f"Religion: {religion}\n"
                        f"Holy Book: {holy_book}\n\n"
                        f"Scripture Context:\n"
                        f"{build_context(verses)}\n\n"
                        f"Question:\n"
                        f"{user_message}"
                    ),
                }
            )

            return {"answer": _ask_llm(messages), "sources": verses}

        # =================================
        # COMPARE MODE
        # =================================

        first_verses = search_book(
            query=user_message,
            religion=first_religion,
            book=first_book,
            top_k=TOP_K,
        )

        second_verses = search_book(
            query=user_message,
            religion=second_religion,
            book=second_book,
            top_k=TOP_K,
        )

        if not first_verses and not second_verses:
            return {
                "answer": "I couldn't find relevant teachings in either selected scripture.",
                "sources": [],
            }

        messages.append(
            {
                "role": "user",
                "content": (
                    f"FIRST SCRIPTURE\n"
                    f"Religion: {first_religion}\n"
                    f"Book: {first_book}\n\n"
                    f"Context:\n"
                    f"{build_context(first_verses)}\n\n"
                    f"========================================\n\n"
                    f"SECOND SCRIPTURE\n"
                    f"Religion: {second_religion}\n"
                    f"Book: {second_book}\n\n"
                    f"Context:\n"
                    f"{build_context(second_verses)}\n\n"
                    f"========================================\n\n"
                    f"Question:\n"
                    f"{user_message}\n\n"
                    "Compare the two scriptures using ONLY the contexts provided above."
                ),
            }
        )

        return {
            "answer": _ask_llm(messages),
            "sources": first_verses + second_verses,
        }

    except GenerationError:
        raise

    except Exception as error:
        logger.exception("Response generation failed")
        raise GenerationError(str(error)) from error
