from functools import lru_cache

from google import genai
from google.genai import types

from custody_report_service.config import get_settings

# Longer than the slowest normal report, shorter than the worker's 300 s lease.
TIMEOUT_SECONDS = 120


@lru_cache
def get_client() -> genai.Client:
    key = get_settings().gemini_api_key
    if key is None:
        raise RuntimeError("DOC_GEMINI_API_KEY is not set")
    return genai.Client(
        api_key=key.get_secret_value(),
        http_options=types.HttpOptions(
            timeout=TIMEOUT_SECONDS * 1000,
            # The worker already retries failed jobs, so the SDK must not
            retry_options=types.HttpRetryOptions(attempts=1),
        ),
    )
