from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


@dataclass
class KnowledgeChunk:
    id: str
    source: str
    title: str
    text: str
    tags: list[str] = field(default_factory=list)
    preset_ids: list[str] = field(default_factory=list)
    kind: str = "general"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> KnowledgeChunk:
        return cls(
            id=str(data.get("id", "")),
            source=str(data.get("source", "")),
            title=str(data.get("title", "")),
            text=str(data.get("text", "")),
            tags=[str(item) for item in data.get("tags", [])],
            preset_ids=[str(item) for item in data.get("preset_ids", [])],
            kind=str(data.get("kind", "general")),
        )


class KnowledgeStore:
    """落盘索引：output/director_kb/index.json"""

    def __init__(self, index_path: Path) -> None:
        self.index_path = index_path
        self.chunks: list[KnowledgeChunk] = []

    def load(self) -> None:
        if not self.index_path.is_file():
            self.chunks = []
            return
        payload = json.loads(self.index_path.read_text(encoding="utf-8"))
        self.chunks = [KnowledgeChunk.from_dict(item) for item in payload.get("chunks", [])]

    def save(self, *, version: int = 1) -> None:
        self.index_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": version,
            "built_at": datetime.now(timezone.utc).isoformat(),
            "chunk_count": len(self.chunks),
            "chunks": [chunk.to_dict() for chunk in self.chunks],
        }
        self.index_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    def replace_all(self, chunks: list[KnowledgeChunk]) -> None:
        self.chunks = list(chunks)
