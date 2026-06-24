from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import HTTPException

from backend.paths import DIRECTOR_KB_INDEX, DIRECTOR_KNOWLEDGE_DIR, ROOT

ALLOWED_EXTENSIONS = frozenset({".md", ".txt"})
SAFE_NAME_RE = re.compile(r"^[\w\u4e00-\u9fff\-\.\(\)（）\s]+$")


def _ensure_dir() -> Path:
    DIRECTOR_KNOWLEDGE_DIR.mkdir(parents=True, exist_ok=True)
    return DIRECTOR_KNOWLEDGE_DIR


def _is_user_doc(path: Path) -> bool:
    if not path.is_file():
        return False
    if path.name.lower() == "readme.md":
        return False
    return path.suffix.lower() in ALLOWED_EXTENSIONS


def _relative_doc_id(path: Path, base: Path) -> str:
    return str(path.relative_to(base)).replace("\\", "/")


def _safe_doc_path(doc_id: str) -> Path:
    raw = (doc_id or "").strip().replace("\\", "/")
    if not raw or raw.startswith("/") or ".." in raw.split("/"):
        raise HTTPException(status_code=400, detail="无效文档名")
    parts = [part for part in raw.split("/") if part]
    if not parts:
        raise HTTPException(status_code=400, detail="无效文档名")
    for part in parts:
        if part.startswith(".") or not SAFE_NAME_RE.match(part):
            raise HTTPException(status_code=400, detail="文档名含非法字符")
    base = _ensure_dir().resolve()
    target = (base.joinpath(*parts)).resolve()
    if target.parent != base and base not in target.parents:
        raise HTTPException(status_code=400, detail="无效文档路径")
    return target


def _relative_source(path: Path) -> str:
    try:
        return str(path.relative_to(ROOT)).replace("\\", "/")
    except ValueError:
        return f"config/director_knowledge/{path.name}"


def _file_stat(path: Path, *, base: Path | None = None) -> dict[str, Any]:
    folder = base or _ensure_dir()
    stat = path.stat()
    doc_id = _relative_doc_id(path, folder)
    parent = path.parent.resolve()
    folder_rel = ""
    if parent != folder.resolve():
        folder_rel = _relative_doc_id(parent, folder)
    return {
        "id": doc_id,
        "name": path.name,
        "folder": folder_rel,
        "size_bytes": stat.st_size,
        "updated_at": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat(),
        "source": _relative_source(path),
    }


def list_user_documents() -> list[dict[str, Any]]:
    folder = _ensure_dir()
    items = [
        _file_stat(path, base=folder)
        for path in sorted(folder.rglob("*"))
        if _is_user_doc(path)
    ]
    return items


def get_index_meta() -> dict[str, Any]:
    if not DIRECTOR_KB_INDEX.is_file():
        return {"chunk_count": 0, "built_at": ""}
    import json

    payload = json.loads(DIRECTOR_KB_INDEX.read_text(encoding="utf-8"))
    return {
        "chunk_count": int(payload.get("chunk_count") or len(payload.get("chunks", []))),
        "built_at": str(payload.get("built_at") or ""),
    }


def list_knowledge_overview() -> dict[str, Any]:
    return {
        "documents": list_user_documents(),
        "index": get_index_meta(),
        "allowed_extensions": sorted(ALLOWED_EXTENSIONS),
    }


def read_document(doc_id: str) -> dict[str, Any]:
    path = _safe_doc_path(doc_id)
    if not path.is_file() or not _is_user_doc(path):
        raise HTTPException(status_code=404, detail="文档不存在")
    return {
        **_file_stat(path),
        "content": path.read_text(encoding="utf-8"),
    }


def save_upload_bytes(filename: str, content: bytes) -> dict[str, Any]:
    filename = (filename or "").strip()
    if not filename:
        raise HTTPException(status_code=400, detail="文件名为空")
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail="只支持 .md 和 .txt 文件")
    if not content:
        raise HTTPException(status_code=400, detail="上传文件为空")
    if len(content) > 5 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="文件不能超过 5MB")
    try:
        text = content.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=400, detail="文件必须是 UTF-8 编码文本") from exc
    path = _safe_doc_path(filename)
    path.write_text(text, encoding="utf-8")
    reindex_knowledge()
    return read_document(_relative_doc_id(path, _ensure_dir()))


def delete_document(doc_id: str) -> dict[str, str]:
    path = _safe_doc_path(doc_id)
    if not path.is_file() or not _is_user_doc(path):
        raise HTTPException(status_code=404, detail="文档不存在")
    path.unlink()
    reindex_knowledge()
    return {"status": "deleted", "id": doc_id}


def reindex_knowledge() -> dict[str, Any]:
    from loop.knowledge.ingest import ingest_all

    store = ingest_all(rebuild=True)
    meta = get_index_meta()
    return {"chunk_count": len(store.chunks), **meta}
