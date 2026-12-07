"""Embedding helpers backed by the configured litellm provider."""

import logging

from django.conf import settings
from litellm import embedding

from .exceptions import HelpRetrievalError

logger = logging.getLogger(__name__)


def embedding_model_name():
    """Fully qualified model name stored with the index."""
    return f"{settings.AI_EMBEDDING_PROVIDER}/{settings.AI_EMBEDDING_MODEL}"


def embed_texts(texts):
    """Embed a list of texts and return a list of float vectors."""
    texts = [str(text) for text in texts]
    if not texts:
        return []

    params = {
        "model": embedding_model_name(),
        "input": texts,
        "timeout": settings.AI_TIMEOUT,
    }
    if settings.AI_API_KEY:
        params["api_key"] = settings.AI_API_KEY
    if settings.AI_API_BASE:
        params["api_base"] = settings.AI_API_BASE

    try:
        response = embedding(**params)
    except Exception as exc:
        logger.error(
            "Help embedding request failed. Model: %s, Error type: %s",
            embedding_model_name(),
            type(exc).__name__,
        )
        raise HelpRetrievalError(
            "The help search service is unavailable right now."
        ) from exc

    vectors = [list(map(float, item["embedding"])) for item in response.data]

    if len(vectors) != len(texts):
        raise HelpRetrievalError(
            "The embedding service returned an unexpected result."
        )

    return vectors
