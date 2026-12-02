"""Tes RAG aturan maskapai tanpa API."""

import json
import unittest
from pathlib import Path
from unittest import mock

import chat
import retrieval
from db import connect
from schedule import ensure_schedule
from test_api import FakeClient, call, say

CASES = json.loads(
    (Path(__file__).parent.parent / "evals" / "policy_cases.json").read_text(encoding="utf-8")
)


class FakeEmbedder:
    """Vektor satu-panas: pertanyaan dianggap mirip dengan potongan `target`."""

    def __init__(self, target):
        self.target, self.embedded = target, []
        self.ids = [c["source_id"] for c in retrieval.load_chunks()]

    def _vector(self, source):
        return [1.0 if i == source else 0.0 for i in self.ids]

    def documents(self, chunks):
        self.embedded.append(len(chunks))
        return [self._vector(c["source_id"]) for c in chunks]

    def query(self, text):
        return self._vector(self.target)


class RetrievalTests(unittest.TestCase):
    def test_chunks(self):
        ids = [c["source_id"] for c in retrieval.load_chunks()]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(len(ids), 17)
        self.assertTrue(all(c["text"] for c in retrieval.load_chunks()))

    def test_eval_cases_point_to_real_chunks(self):
        ids = {c["source_id"] for c in retrieval.load_chunks()}
        for case in CASES:
            self.assertTrue(set(case["sources"]) <= ids, case["question"])

    def test_keyword_search(self):
        conn = connect()
        for question, expected in (
            ("Berapa kg bagasi kabin?", "bagasi#kabin"),
            ("power bank boleh dibawa?", "bagasi#terlarang"),
            ("syarat kursi pintu darurat", "booking#pintu-darurat"),
        ):
            result = retrieval.search(conn, question)
            self.assertEqual(result["mode"], "keyword")
            self.assertEqual(result["results"][0]["source_id"], expected, question)
        self.assertEqual(retrieval.search(conn, "zzz qqq")["results"], [])

    def test_hybrid_search_caches_and_refreshes_vectors(self):
        conn, embedder = connect(), FakeEmbedder("checkin#tiba")
        first = retrieval.search(conn, "zzz", embedder)
        self.assertEqual((first["mode"], first["results"][0]["source_id"]), ("hybrid", "checkin#tiba"))
        retrieval.search(conn, "zzz", embedder)
        self.assertEqual(embedder.embedded, [17])
        with conn:
            conn.execute("UPDATE policy_vectors SET digest = 'lama' WHERE source_id = 'bagasi#kabin'")
        retrieval.search(conn, "zzz", embedder)
        self.assertEqual(embedder.embedded, [17, 1])

    def test_embedding_failure_falls_back(self):
        broken = mock.Mock()
        broken.documents.side_effect = RuntimeError("kuota")
        with self.assertLogs("fawaz-fly", "WARNING"):
            result = retrieval.search(connect(), "bagasi kabin", broken)
        self.assertEqual(result["mode"], "keyword")
        self.assertTrue(result["results"])


class JudgeParsingTests(unittest.TestCase):
    def test_verdict_parsing_never_passes_by_default(self):
        import sys

        sys.path.insert(0, str(Path(__file__).parent.parent / "evals"))
        from run import parse_verdict

        good = parse_verdict('```json\n{"faithful": false, "unsupported": ["x"]}\n```')
        self.assertEqual((good["faithful"], good["unsupported"]), (False, ["x"]))
        for bad in ("", "ya setia", '{"faithful": "true"}', "{}"):
            self.assertIsNone(parse_verdict(bad)["faithful"], bad)


class CitationTests(unittest.TestCase):
    TRACE = [{"tool": "search_policy", "result": {"results": [
        {"source_id": "bagasi#kabin", "title": "A", "text": "a"},
        {"source_id": "bagasi#tercatat", "title": "B", "text": "b"},
    ]}}]

    def test_numbers_and_removes_unknown(self):
        text, sources = retrieval.cite(
            "Gratis 20 kg [bagasi#tercatat]. Kabin 7 kg [bagasi#kabin, bagasi#tercatat]. "
            "Karangan [bagasi#palsu].",
            self.TRACE,
        )
        self.assertEqual(text, "Gratis 20 kg [1]. Kabin 7 kg [2, 1]. Karangan.")
        self.assertEqual([s["source_id"] for s in sources], ["bagasi#tercatat", "bagasi#kabin"])

    def test_hyphen_typo_is_matched_and_never_leaks(self):
        trace = [{"tool": "search_policy", "result": {"results": [
            {"source_id": "checkin#dokumen", "title": "C", "text": "c"}]}}]
        text, sources = retrieval.cite("Bawa identitas [check-in#dokumen].", trace)
        self.assertEqual((text, sources[0]["source_id"]), ("Bawa identitas [1].", "checkin#dokumen"))
        self.assertEqual(retrieval.cite("Boleh [check-in#palsu].", trace), ("Boleh.", []))

    def test_citation_without_search_is_dropped(self):
        self.assertEqual(retrieval.cite("Boleh [bagasi#kabin].", []), ("Boleh.", []))

    def test_chat_returns_sources(self):
        conn = connect()
        ensure_schedule(conn)
        client = FakeClient(
            call("search_policy", {"query": "bagasi kabin"}), say("Maksimal 7 kg [bagasi#kabin].")
        )
        result = chat.handle(conn, client, chat.new_session_id(), "bagasi kabin?")
        self.assertEqual(result["reply"], "Maksimal 7 kg [1].")
        self.assertEqual(result["sources"][0]["source_id"], "bagasi#kabin")


if __name__ == "__main__":
    unittest.main()
