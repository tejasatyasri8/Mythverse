from groq import Groq

from app.config import GROQ_API_KEY, LLM_TIMEOUT_SECONDS

# One shared client for both the answer model and the HyDE model.
# Timeout + a single retry so a slow Groq response cannot hang a request forever.
client = Groq(
    api_key=GROQ_API_KEY,
    timeout=LLM_TIMEOUT_SECONDS,
    max_retries=1,
)
