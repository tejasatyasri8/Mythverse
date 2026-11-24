import logging

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.config import RATE_LIMIT_PER_MINUTE
from app.database.database import get_db
from app.database.models import ChatHistory
from app.models.chat_models import ChatRequest, ChatResponse
from app.services.llm import GenerationError, generate_response
from app.services.rate_limiter import RateLimiter, client_ip

logger = logging.getLogger(__name__)

router = APIRouter()

limiter = RateLimiter(limit=RATE_LIMIT_PER_MINUTE, window_seconds=60)


def enforce_rate_limit(request: Request):
    ip = client_ip(
        request.headers.get("x-forwarded-for"),
        request.client.host if request.client else None,
    )

    if not limiter.allow(ip):
        raise HTTPException(
            status_code=429,
            detail="Too many requests. Please wait a minute and try again.",
        )


@router.post(
    "/",
    response_model=ChatResponse,
    dependencies=[Depends(enforce_rate_limit)],
)
def chat(
    request: ChatRequest,
    db: Session = Depends(get_db),
):
    # Log metadata only, never the user's message text.
    logger.info(
        "chat request: mode=%s session=%s message_chars=%d history=%d",
        request.mode,
        request.session_id,
        len(request.message),
        len(request.history),
    )

    # ---------------------------------
    # Validate SINGLE mode
    # ---------------------------------

    if request.mode == "single":

        if not request.religion or not request.holy_book:
            raise HTTPException(
                status_code=400,
                detail="Please select religion and holy book",
            )

    # ---------------------------------
    # Validate COMPARE mode
    # ---------------------------------

    elif request.mode == "compare":

        if not request.first_religion or not request.first_book:
            raise HTTPException(
                status_code=400,
                detail="First scripture is missing",
            )

        if not request.second_religion or not request.second_book:
            raise HTTPException(
                status_code=400,
                detail="Second scripture is missing",
            )

    # ---------------------------------
    # Generate response
    # ---------------------------------

    try:
        ai_response = generate_response(
            user_message=request.message,
            mode=request.mode,

            religion=request.religion,
            holy_book=request.holy_book,

            first_religion=request.first_religion,
            first_book=request.first_book,

            second_religion=request.second_religion,
            second_book=request.second_book,

            history=request.history,
        )

    except GenerationError:
        # Nothing is saved to the database when generation fails.
        raise HTTPException(
            status_code=503,
            detail="MythVerse couldn't generate an answer right now. Please try again in a moment.",
        )

    answer = ai_response["answer"]
    sources = ai_response["sources"]

    # ---------------------------------
    # Save the exchange
    # ---------------------------------

    db.add(
        ChatHistory(
            session_id=request.session_id,
            role="user",
            content=request.message,
        )
    )

    db.add(
        ChatHistory(
            session_id=request.session_id,
            role="assistant",
            content=answer,
        )
    )

    db.commit()

    return {
        "reply": answer,
        "sources": sources,
    }
