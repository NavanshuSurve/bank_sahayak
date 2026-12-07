"""Build and query the help-guide vector index."""

import hashlib
from pathlib import Path

from django.conf import settings

from .chunking import chunk_document
from .embeddings import embed_texts, embedding_model_name
from .exceptions import HelpRetrievalError
from .vector_store import HelpVectorStore


def _source_text():
    path = Path(settings.HELP_GUIDE_PATH)
    try:
        return path.read_text(encoding="utf-8")
    except OSError as exc:
        raise HelpRetrievalError(
            f"The help guide could not be read at {path}."
        ) from exc


def _source_hash(text):
    normalized = text.replace("\r\n", "\n").strip()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def _store():
    return HelpVectorStore(settings.HELP_VECTOR_DB_PATH)


def build_help_index(force=False):
    """Chunk, embed and store the help guide.

    Skips the work when the stored index already matches the guide and
    the configured embedding model, unless ``force`` is true.
    """
    text = _source_text()
    source_hash = _source_hash(text)
    model = embedding_model_name()
    store = _store()

    if not force and store.matches(
        source_hash=source_hash,
        embedding_model=model,
    ):
        return {
            "built": False,
            "reason": "index is up to date",
            "chunks": int(store.metadata().get("chunk_count", 0)),
            "model": model,
            "path": str(store.path),
        }

    chunks = chunk_document(text)
    if not chunks:
        raise HelpRetrievalError(
            "The help guide did not produce any chunks."
        )

    embeddings = embed_texts([chunk.embedding_text for chunk in chunks])
    store.rebuild(chunks, embeddings, source_hash, model)

    return {
        "built": True,
        "chunks": len(chunks),
        "model": model,
        "path": str(store.path),
    }


def search_help(query, top_k=None):
    """Return the help chunks most relevant to ``query``."""
    store = _store()

    if not store.exists():
        raise HelpRetrievalError(
            "The help index is not built. Run: "
            "python manage.py build_help_index"
        )

    model = embedding_model_name()
    stored_model = store.metadata().get("embedding_model")

    if stored_model and stored_model != model:
        raise HelpRetrievalError(
            "The help index was built with a different embedding model. "
            "Rebuild it with: python manage.py build_help_index --force"
        )

    query_vector = embed_texts([query])[0]
    limit = top_k or settings.HELP_RETRIEVAL_TOP_K

    return store.search(query_vector, top_k=limit)
