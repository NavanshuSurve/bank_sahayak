"""A small SQLite-backed vector store for help-guide chunks.

The help corpus is small (a few dozen chunks), so an exact cosine
similarity scan in Python is both simpler and accurate. The SQLite file
keeps the vectors persistent without adding a vector-database
dependency to the project.
"""

import json
import math
import os
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS chunks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    section TEXT NOT NULL,
    title TEXT NOT NULL,
    chunk_index INTEGER NOT NULL,
    content TEXT NOT NULL,
    embedding TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS chunks_section_idx ON chunks(section);
"""


def cosine_similarity(left, right):
    """Cosine similarity of two vectors, 0.0 for unusable input."""
    if not left or not right or len(left) != len(right):
        return 0.0

    dot = sum(a * b for a, b in zip(left, right))
    left_norm = math.sqrt(sum(a * a for a in left))
    right_norm = math.sqrt(sum(b * b for b in right))

    if not left_norm or not right_norm:
        return 0.0

    return dot / (left_norm * right_norm)


class HelpVectorStore:
    """Persistent vector store for help chunks."""

    def __init__(self, path):
        self.path = Path(path)

    def exists(self):
        return self.path.is_file()

    def metadata(self):
        if not self.exists():
            return {}

        with closing(sqlite3.connect(self.path)) as connection:
            rows = connection.execute(
                "SELECT key, value FROM meta"
            ).fetchall()

        return {key: value for key, value in rows}

    def matches(self, source_hash, embedding_model):
        """True when the stored index was built from the same inputs."""
        meta = self.metadata()
        return (
            meta.get("source_hash") == source_hash
            and meta.get("embedding_model") == embedding_model
        )

    def rebuild(self, chunks, embeddings, source_hash, embedding_model):
        """Replace the whole index atomically."""
        if len(chunks) != len(embeddings):
            raise ValueError("Every chunk needs exactly one embedding.")

        self.path.parent.mkdir(parents=True, exist_ok=True)
        handle, temp_name = tempfile.mkstemp(
            prefix="help_vectors_",
            suffix=".sqlite3",
            dir=self.path.parent,
        )
        os.close(handle)

        try:
            with closing(sqlite3.connect(temp_name)) as connection:
                with connection:
                    connection.executescript(SCHEMA)
                    connection.executemany(
                        """
                        INSERT INTO chunks
                            (section, title, chunk_index, content, embedding)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        [
                            (
                                chunk.section,
                                chunk.title,
                                chunk.index,
                                chunk.content,
                                json.dumps(vector),
                            )
                            for chunk, vector in zip(chunks, embeddings)
                        ],
                    )
                    connection.executemany(
                        "INSERT INTO meta (key, value) VALUES (?, ?)",
                        [
                            ("source_hash", source_hash),
                            ("embedding_model", embedding_model),
                            ("chunk_count", str(len(chunks))),
                            (
                                "dimensions",
                                str(len(embeddings[0]) if embeddings else 0),
                            ),
                        ],
                    )

            os.replace(temp_name, self.path)
        finally:
            if os.path.exists(temp_name):
                os.remove(temp_name)

    def search(self, query_vector, top_k=3):
        """Return the ``top_k`` most similar chunks, best first."""
        if not self.exists():
            return []

        with closing(sqlite3.connect(self.path)) as connection:
            rows = connection.execute(
                """
                SELECT section, title, chunk_index, content, embedding
                FROM chunks
                """
            ).fetchall()

        scored = []
        for section, title, chunk_index, content, raw_embedding in rows:
            scored.append(
                {
                    "section": section,
                    "title": title,
                    "chunk_index": chunk_index,
                    "content": content,
                    "score": cosine_similarity(
                        query_vector,
                        json.loads(raw_embedding),
                    ),
                }
            )

        scored.sort(key=lambda item: item["score"], reverse=True)
        return scored[:top_k]
