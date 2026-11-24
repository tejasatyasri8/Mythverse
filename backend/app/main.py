import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import ALLOWED_ORIGINS
from app.routes import chat
from app.database.database import engine
from app.database.database import Base
from app.database import models

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)

Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="MythVerse API",
    description="Backend API for MythVerse AI Chatbot",
    version="1.1.0"
)

# Only the real frontend origins are allowed (set ALLOWED_ORIGINS in .env / Render).
# The app uses no cookies, so credentials are not needed.
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type"],
)

app.include_router(chat.router, prefix="/chat", tags=["Chat"])


@app.get("/")
def home():
    return {
        "message": "Welcome to MythVerse!"
    }


@app.get("/health")
def health():
    """Cheap endpoint the frontend pings on page load to wake a sleeping Render instance."""
    return {"status": "ok"}
