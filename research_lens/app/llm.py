"""Thin LLM wrapper. Returns "" when no key/library, so agents fall back to extractive logic."""
import logging
from threading import Lock

from . import config

logger = logging.getLogger("research_lens.llm")
_model = None
_model_lock = Lock()


def llm_available() -> bool:
    return bool(config.GEMINI_API_KEY)


def llm_mode() -> str:
    return "gemini" if llm_available() else "extractive"


def generate(prompt: str) -> str:
    global _model
    if not llm_available():
        return ""
    try:
        with _model_lock:
            if _model is None:
                import google.generativeai as genai
                genai.configure(api_key=config.GEMINI_API_KEY)
                _model = genai.GenerativeModel(config.GEMINI_MODEL)
        try:
            response = _model.generate_content(
                prompt,
                request_options={"timeout": config.LLM_TIMEOUT_SECONDS},
            )
        except TypeError:
            response = _model.generate_content(prompt)
        return (response.text or "").strip()
    except Exception as exc:  # network, quota, missing library, timeout
        logger.warning("LLM call failed; falling back to extractive mode", extra={"error": str(exc)})
        return ""
