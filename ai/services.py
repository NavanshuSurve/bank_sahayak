import logging

from django.conf import settings
from litellm import completion



from .exceptions import AIServiceError


logger = logging.getLogger(__name__)


def generate_response(messages, tools=None):
    """
    Generate an AI response using the configured provider.

    Supports normal conversations and tool calling.
    """

    model = f"{settings.AI_PROVIDER}/{settings.AI_MODEL}"
    max_tokens = settings.AI_MAX_TOKENS

    params = {
        "model": model,
        "messages": messages,
        "timeout": settings.AI_TIMEOUT,
        "max_tokens": max_tokens,
        "temperature": settings.AI_TEMPERATURE,
    }

    # These are Ollama-only options; other providers (Groq, OpenAI, xAI)
    # reject them, e.g. Groq: "property 'keep_alive' is unsupported".
    if settings.AI_PROVIDER == "ollama":
        params["extra_body"] = {
            "think": False,
            "keep_alive": "10m",
            "options": {
                "num_predict": max_tokens,
            },
        }

    if settings.AI_API_KEY:
        params["api_key"] = settings.AI_API_KEY

    if settings.AI_API_BASE:
        params["api_base"] = settings.AI_API_BASE

    if tools:
        params["tools"] = tools
        params["tool_choice"] = "auto"

    try:
        response = completion(**params)
        return response

    except Exception as exc:
        logger.error(
            "AI request failed. Model: %s, Error type: %s",
            model,
            type(exc).__name__,
        )

        raise AIServiceError(
            "AI service is temporarily unavailable."
        ) from exc
