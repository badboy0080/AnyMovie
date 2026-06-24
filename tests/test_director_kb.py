import json
import tempfile
import unittest
from pathlib import Path

from loop.knowledge.ingest import ingest_all
from loop.knowledge.retriever import DirectorKnowledgeRetriever


class DirectorKnowledgeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.index_path = Path(self.temp_dir.name) / "index.json"

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_ingest_builds_chunks(self):
        store = ingest_all(rebuild=True)
        self.assertGreater(len(store.chunks), 50)

    def test_retrieve_crisis_hits_handheld_or_tracking(self):
        store = ingest_all(rebuild=True)
        retriever = DirectorKnowledgeRetriever(store)
        hits = retriever.retrieve("警报突发，危机爆发，紧张追逐", plot_keywords=["危机", "爆发"], top_k=8)
        titles = " ".join(str(hit.get("title", "")) for hit in hits)
        blob = titles + " " + " ".join(str(hit.get("text", "")) for hit in hits)
        self.assertTrue(any(keyword in blob for keyword in ("手持", "跟镜", "跟拍", "快速", "紧张")))

    def test_retrieve_hero_entrance_hits_low_angle(self):
        store = ingest_all(rebuild=True)
        retriever = DirectorKnowledgeRetriever(store)
        hits = retriever.retrieve("英雄出场，权力压制，低机位仰拍", plot_keywords=["英雄出场", "权力"], top_k=8)
        blob = " ".join(str(hit.get("text", "")) for hit in hits)
        self.assertTrue(any(keyword in blob for keyword in ("低机位", "仰拍", "英雄", "权力")))


if __name__ == "__main__":
    unittest.main()
