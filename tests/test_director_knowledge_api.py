import tempfile
import unittest
import unittest.mock
from pathlib import Path

from fastapi.testclient import TestClient

from backend.app import app


class DirectorKnowledgeApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.knowledge_dir = Path(self.temp_dir.name) / "director_knowledge"
        self.knowledge_dir.mkdir(parents=True)
        self.index_path = Path(self.temp_dir.name) / "director_kb" / "index.json"
        self.client = TestClient(app)
        self._patches = []

        import backend.director_knowledge_service as dk

        self._patches.append(unittest.mock.patch.object(dk, "DIRECTOR_KNOWLEDGE_DIR", self.knowledge_dir))
        self._patches.append(unittest.mock.patch.object(dk, "DIRECTOR_KB_INDEX", self.index_path))
        self._patches.append(unittest.mock.patch("loop.knowledge.ingest.DIRECTOR_KNOWLEDGE_DIR", self.knowledge_dir))
        self._patches.append(unittest.mock.patch("loop.knowledge.ingest.DIRECTOR_KB_INDEX", self.index_path))
        self._patches.append(unittest.mock.patch("backend.director_knowledge_service.reindex_knowledge", lambda: {"chunk_count": 1, "built_at": ""}))
        for patcher in self._patches:
            patcher.start()

    def tearDown(self) -> None:
        for patcher in reversed(self._patches):
            patcher.stop()
        self.temp_dir.cleanup()

    def test_upload_list_and_read_document(self):
        files = {"file": ("test-book.md", "# 测试书籍\n\n危机场景用 handheld。", "text/markdown")}
        upload_res = self.client.post("/api/director-knowledge/upload", files=files)
        self.assertEqual(upload_res.status_code, 200)
        payload = upload_res.json()
        self.assertEqual(payload["name"], "test-book.md")
        self.assertIn("危机", payload["content"])

        list_res = self.client.get("/api/director-knowledge")
        self.assertEqual(list_res.status_code, 200)
        docs = list_res.json()["documents"]
        self.assertEqual(len(docs), 1)
        self.assertEqual(docs[0]["name"], "test-book.md")

        read_res = self.client.get("/api/director-knowledge/test-book.md")
        self.assertEqual(read_res.status_code, 200)
        self.assertIn("handheld", read_res.json()["content"])

    def test_list_nested_documents(self):
        nested = self.knowledge_dir / "seedance"
        nested.mkdir()
        (nested / "01-camera.md").write_text("# 运镜\n\nOne-Move 规则。", encoding="utf-8")
        (self.knowledge_dir / "root-book.md").write_text("# 根目录", encoding="utf-8")

        list_res = self.client.get("/api/director-knowledge")
        self.assertEqual(list_res.status_code, 200)
        docs = list_res.json()["documents"]
        self.assertEqual(len(docs), 2)
        ids = {doc["id"] for doc in docs}
        self.assertIn("seedance/01-camera.md", ids)
        self.assertIn("root-book.md", ids)

        read_res = self.client.get("/api/director-knowledge/seedance/01-camera.md")
        self.assertEqual(read_res.status_code, 200)
        self.assertIn("One-Move", read_res.json()["content"])


if __name__ == "__main__":
    unittest.main()
