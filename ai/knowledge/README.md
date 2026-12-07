# Help-guide retrieval (RAG)

The `retrieve_help` AI tool answers how-to questions from
`docs/HELP_GUIDE.txt` without putting the whole guide in the prompt.

## Pipeline

1. `chunking.py` splits the guide into sections and packs the lines into
   overlapping chunks of at most 1200 characters. Each chunk keeps its
   section number and heading.
2. `embeddings.py` embeds chunk text through litellm using
   `AI_EMBEDDING_PROVIDER` / `AI_EMBEDDING_MODEL` (default: the local
   Ollama `nomic-embed-text` model).
3. `vector_store.py` stores chunks and vectors in a SQLite file and ranks
   them with exact cosine similarity. The corpus is tiny, so a full scan
   is accurate and fast, and no extra vector-database dependency is
   needed.
4. `retriever.py` builds and queries the index.
5. The `retrieve_help` tool in `ai/tools/help_guide.py` is registered in
   `ai/tools/registry.py` and returns the best-matching sections to the
   model.

## Build or refresh the index

```bash
python manage.py build_help_index
python manage.py build_help_index --force
```

The command is a no-op when the guide and embedding model are unchanged.
The generated `help_vectors.sqlite3` is a local build artifact and is
git-ignored; run the command after checking out the project or after
editing the help guide.

## Configuration

| Setting | Default |
| --- | --- |
| `AI_EMBEDDING_PROVIDER` | `AI_PROVIDER` |
| `AI_EMBEDDING_MODEL` | `nomic-embed-text` for Ollama, else `text-embedding-3-small` |
| `HELP_GUIDE_PATH` | `docs/HELP_GUIDE.txt` |
| `HELP_VECTOR_DB_PATH` | `ai/knowledge/help_vectors.sqlite3` |
| `HELP_RETRIEVAL_TOP_K` | `3` |

If the embedding model changes, rebuild with `--force`; the retriever
refuses to mix vectors from different models.
