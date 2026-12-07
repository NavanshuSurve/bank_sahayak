import tempfile
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.test import SimpleTestCase

from ai.knowledge.chunking import HelpChunk, chunk_document
from ai.knowledge.exceptions import HelpRetrievalError
from ai.knowledge.vector_store import HelpVectorStore, cosine_similarity
from ai.tools.help_guide import retrieve_help
from ai.tools.registry import TOOL_REGISTRY


class HelpChunkingTests(SimpleTestCase):
    def _guide_chunks(self):
        text = Path(settings.HELP_GUIDE_PATH).read_text(encoding="utf-8")
        return chunk_document(text)

    def test_real_help_guide_produces_numbered_sections(self):
        chunks = self._guide_chunks()
        self.assertGreater(len(chunks), 12)
        sections = {chunk.section for chunk in chunks}
        for expected in ("1", "5", "7", "8", "9", "12"):
            self.assertIn(expected, sections)

    def test_chunks_respect_the_size_limit(self):
        for chunk in self._guide_chunks():
            self.assertLessEqual(len(chunk.content), 1200)

    def test_lost_card_section_contains_block_instructions(self):
        card_text = "\n".join(
            chunk.content
            for chunk in self._guide_chunks()
            if chunk.section == "5"
        )
        self.assertIn("card is lost", card_text.lower())
        self.assertIn("LOST", card_text)
        self.assertIn("block", card_text.lower())

    def test_embedding_text_includes_the_section_title(self):
        chunk = HelpChunk(
            section="1",
            title="1. TEST SECTION",
            index=0,
            content="hello",
        )
        self.assertTrue(chunk.embedding_text.startswith("1. TEST SECTION"))
        self.assertIn("hello", chunk.embedding_text)


class CosineSimilarityTests(SimpleTestCase):
    def test_identical_vectors_score_one(self):
        self.assertAlmostEqual(
            cosine_similarity([1.0, 2.0], [1.0, 2.0]),
            1.0,
        )

    def test_orthogonal_vectors_score_zero(self):
        self.assertAlmostEqual(
            cosine_similarity([1.0, 0.0], [0.0, 1.0]),
            0.0,
        )

    def test_mismatched_dimensions_score_zero(self):
        self.assertEqual(cosine_similarity([1.0], [1.0, 2.0]), 0.0)


class HelpVectorStoreTests(SimpleTestCase):
    def test_search_ranks_the_closest_vector_first(self):
        with tempfile.TemporaryDirectory() as directory:
            store = HelpVectorStore(Path(directory) / "vectors.sqlite3")
            chunks = [
                HelpChunk(
                    section="1",
                    title="Accounts",
                    index=0,
                    content="balance",
                ),
                HelpChunk(
                    section="5",
                    title="Cards",
                    index=0,
                    content="lost card",
                ),
            ]

            store.rebuild(
                chunks,
                [[1.0, 0.0], [0.0, 1.0]],
                "hash",
                "model",
            )

            results = store.search([0.1, 0.9], top_k=2)

            self.assertEqual(results[0]["title"], "Cards")
            self.assertGreater(results[0]["score"], results[1]["score"])

    def test_matches_requires_the_same_source_and_model(self):
        with tempfile.TemporaryDirectory() as directory:
            store = HelpVectorStore(Path(directory) / "vectors.sqlite3")
            chunk = HelpChunk(
                section="1",
                title="Accounts",
                index=0,
                content="balance",
            )
            store.rebuild([chunk], [[1.0, 0.0]], "hash", "model")

            self.assertTrue(store.matches("hash", "model"))
            self.assertFalse(store.matches("other-hash", "model"))
            self.assertFalse(store.matches("hash", "other-model"))


class RetrieveHelpToolTests(SimpleTestCase):
    def test_tool_is_registered(self):
        self.assertIn("retrieve_help", TOOL_REGISTRY)

    @patch("ai.tools.help_guide.search_help")
    def test_tool_returns_ranked_matches(self, search_help):
        search_help.return_value = [
            {
                "section": "5",
                "title": "5. CARDS",
                "content": "Block the card.",
                "score": 0.91234,
            }
        ]

        result = retrieve_help(customer=None, query="lost card")

        self.assertEqual(result["query"], "lost card")
        self.assertEqual(result["matches"][0]["title"], "5. CARDS")
        self.assertEqual(result["matches"][0]["relevance"], 0.9123)

    @patch("ai.tools.help_guide.search_help")
    def test_tool_degrades_when_the_index_is_unavailable(self, search_help):
        search_help.side_effect = HelpRetrievalError("not built")

        result = retrieve_help(customer=None, query="lost card")

        self.assertEqual(result["matches"], [])
        self.assertIn("error", result)
