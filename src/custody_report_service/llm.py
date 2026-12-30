import logging
import time
from functools import lru_cache

from google import genai
from google.genai import types

from custody_report_service.config import get_settings
from custody_report_service.extraction import ExtractedReport

logger = logging.getLogger(__name__)

# Longer than the slowest normal report, shorter than the worker's 300 s lease.
TIMEOUT_SECONDS = 120
MODEL = "gemini-3.5-flash-lite"
PROMPT = """You extract holdings from custodian reports.
Rules:
- Copy values from the text. Do not calculate or guess.
- If a value is missing, use null.
- Write quantity, price and total without thousand separators, for example 1200.50.
- Write dates as YYYY-MM-DD.
- Return every row."""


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


class GeminiExtractor:
    """Reads holdings from report text with a Gemini model."""

    def extract(self, text: str) -> ExtractedReport:
        started = time.perf_counter()
        usage = None
        try:
            response = get_client().interactions.create(
                model=MODEL,
                system_instruction=PROMPT,
                input=text,
                generation_config={"thinking_level": "minimal"},
                response_format={
                    "type": "text",
                    "mime_type": "application/json",
                    "schema": ExtractedReport.model_json_schema(),
                },
                store=False,
            )
            usage = response.usage
        finally:
            # Runs for failed calls too. Token counts are then None.
            logger.info(
                "llm call model=%s seconds=%.2f input_tokens=%s output_tokens=%s "
                "thought_tokens=%s",
                MODEL,
                time.perf_counter() - started,
                getattr(usage, "total_input_tokens", None),
                getattr(usage, "total_output_tokens", None),
                getattr(usage, "total_thought_tokens", None),
            )
        return ExtractedReport.model_validate_json(response.output_text)
