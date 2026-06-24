from __future__ import annotations

import re
from typing import Any

from backend.paths import DIRECTOR_KB_INDEX
from loop.knowledge.store import KnowledgeChunk, KnowledgeStore

TOKEN_RE = re.compile(r"[\u4e00-\u9fffA-Za-z0-9]+")


def _tokenize(text: str) -> set[str]:
    return {token.lower() for token in TOKEN_RE.findall(text or "") if len(token) >= 2}


class DirectorKnowledgeRetriever:
    """MVP 检索：关键词 + 适配情节标签匹配。"""

    def __init__(self, store: KnowledgeStore | None = None) -> None:
        self.store = store or KnowledgeStore(DIRECTOR_KB_INDEX)
        if not self.store.chunks:
            self.store.load()

    def ensure_index(self) -> None:
        if not self.store.chunks and not DIRECTOR_KB_INDEX.is_file():
            from loop.knowledge.ingest import ingest_all

            self.store = ingest_all(rebuild=True)
            return
        if not self.store.chunks:
            self.store.load()

    def retrieve(
        self,
        query: str,
        *,
        plot_keywords: list[str] | None = None,
        top_k: int = 10,
    ) -> list[dict[str, Any]]:
        self.ensure_index()
        query_tokens = _tokenize(query)
        plot_tokens = _tokenize(" ".join(plot_keywords or []))
        scored: list[tuple[float, KnowledgeChunk]] = []
        for chunk in self.store.chunks:
            text_tokens = _tokenize(f"{chunk.title} {chunk.text}")
            tag_tokens = _tokenize(" ".join(chunk.tags))
            overlap = len(query_tokens & text_tokens)
            tag_overlap = len((query_tokens | plot_tokens) & tag_tokens)
            preset_bonus = 0.5 if chunk.preset_ids else 0.0
            score = overlap + tag_overlap * 2 + preset_bonus
            if score <= 0 and not plot_tokens:
                continue
            if plot_tokens and tag_overlap == 0 and overlap == 0:
                continue
            scored.append((score, chunk))
        scored.sort(key=lambda item: item[0], reverse=True)
        if not scored and self.store.chunks:
            scored = [(0.1, chunk) for chunk in self.store.chunks[:top_k]]
        results: list[dict[str, Any]] = []
        for score, chunk in scored[:top_k]:
            results.append(
                {
                    "score": score,
                    "id": chunk.id,
                    "title": chunk.title,
                    "text": chunk.text,
                    "tags": chunk.tags,
                    "preset_ids": chunk.preset_ids,
                    "source": chunk.source,
                    "kind": chunk.kind,
                }
            )
        return results

    def format_for_prompt(self, hits: list[dict[str, Any]]) -> str:
        if not hits:
            return "（知识库暂无命中，请按 cinematic presets 默认规则规划。）"
        lines = ["导演知识库检索片段（Top-K）："]
        for index, hit in enumerate(hits, start=1):
            preset_hint = f" preset={','.join(hit.get('preset_ids') or [])}" if hit.get("preset_ids") else ""
            lines.append(f"{index}. [{hit.get('title')}]{preset_hint}\n{hit.get('text')}")
        return "\n\n".join(lines)
