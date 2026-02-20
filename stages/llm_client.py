"""
stages/llm_client.py

Unified LLM client that supports both Google Gemini and Groq.
Switch provider by setting LLM_PROVIDER=groq or LLM_PROVIDER=gemini in .env.
"""
from __future__ import annotations

import logging

logger = logging.getLogger(__name__)

_gemini_client = None
_groq_client = None


def _get_gemini():
    global _gemini_client
    if _gemini_client is None:
        import google.genai as genai
        from config.settings import GEMINI_API_KEY
        _gemini_client = genai.Client(api_key=GEMINI_API_KEY)
    return _gemini_client


def _get_groq():
    global _groq_client
    if _groq_client is None:
        from groq import Groq
        from config.settings import GROQ_API_KEY
        _groq_client = Groq(api_key=GROQ_API_KEY)
    return _groq_client


def generate_text(prompt: str) -> str:
    """
    Generate text using the configured LLM provider.
    Automatically falls back to the other provider if the primary fails with quota errors.
    """
    from config.settings import LLM_PROVIDER, GEMINI_MODEL, GROQ_MODEL

    providers = (
        [("groq", GROQ_MODEL), ("gemini", GEMINI_MODEL)]
        if LLM_PROVIDER == "groq"
        else [("gemini", GEMINI_MODEL), ("groq", GROQ_MODEL)]
    )

    last_error = None
    for provider, model in providers:
        try:
            if provider == "gemini":
                client = _get_gemini()
                resp = client.models.generate_content(model=model, contents=prompt)
                text = resp.text.strip()
                logger.info("Response from Gemini (%s): %d chars", model, len(text))
                return text
            else:
                client = _get_groq()
                resp = client.chat.completions.create(
                    model=model,
                    messages=[{"role": "user", "content": prompt}],
                    max_tokens=4096,
                    temperature=0.7,
                )
                text = resp.choices[0].message.content.strip()
                logger.info("Response from Groq (%s): %d chars", model, len(text))
                return text
        except Exception as exc:
            err = str(exc)
            logger.warning("Provider '%s' failed: %s — trying fallback.", provider, err[:120])
            last_error = exc

    raise RuntimeError(f"All LLM providers failed. Last error: {last_error}")
