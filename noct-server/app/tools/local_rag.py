import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any


SUPPORTED_EXTENSIONS = {".md", ".txt", ".json", ".py", ".kt", ".kts", ".xml", ".yaml", ".yml"}


@dataclass
class DocumentChunk:
    doc_path: str
    chunk_index: int
    text: str
    tokens: list[str]


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[a-zA-ZÀ-ÿ0-9_.-]{2,}", text.lower())


class LocalRagIndex:
    """Camada 3 (Memória própria): índice local isolado para arquivos e documentos privados do projeto."""

    def __init__(self, rag_dir: Path) -> None:
        self.rag_dir = rag_dir
        self.chunks: list[DocumentChunk] = []
        self.reindex()

    def reindex(self) -> int:
        self.rag_dir.mkdir(parents=True, exist_ok=True)
        chunks: list[DocumentChunk] = []
        for file_path in sorted(self.rag_dir.rglob("*")):
            if not file_path.is_file() or file_path.suffix.lower() not in SUPPORTED_EXTENSIONS:
                continue
            try:
                raw = file_path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue

            rel_path = str(file_path.relative_to(self.rag_dir))
            paragraphs = [p.strip() for p in re.split(r"\n\s*\n", raw) if p.strip()]
            buffer = ""
            idx = 0
            for para in paragraphs:
                if len(buffer) + len(para) < 700:
                    buffer = f"{buffer}\n\n{para}".strip()
                else:
                    if buffer:
                        chunks.append(DocumentChunk(rel_path, idx, buffer, _tokenize(buffer)))
                        idx += 1
                    buffer = para
            if buffer:
                chunks.append(DocumentChunk(rel_path, idx, buffer, _tokenize(buffer)))

        self.chunks = chunks
        return len(self.chunks)

    def search(self, query: str, top_k: int = 3) -> dict[str, Any]:
        query_tokens = _tokenize(query)
        if not query_tokens or not self.chunks:
            return {"query": query, "results": [], "indexed_chunks": len(self.chunks)}

        doc_count = len(self.chunks)
        df: dict[str, int] = {}
        for token in set(query_tokens):
            df[token] = sum(1 for chunk in self.chunks if token in chunk.tokens)

        scored: list[tuple[float, DocumentChunk]] = []
        for chunk in self.chunks:
            if not chunk.tokens:
                continue
            score = 0.0
            token_counts: dict[str, int] = {}
            for t in chunk.tokens:
                token_counts[t] = token_counts.get(t, 0) + 1

            for q in query_tokens:
                tf = token_counts.get(q, 0)
                if tf == 0:
                    continue
                idf = math.log((doc_count + 1) / (df.get(q, 0) + 1)) + 1.0
                score += (tf / (tf + 1.2)) * idf

            if score > 0:
                scored.append((score, chunk))

        scored.sort(key=lambda item: item[0], reverse=True)
        results = [
            {
                "document": chunk.doc_path,
                "chunk_index": chunk.chunk_index,
                "score": round(score, 4),
                "excerpt": chunk.text,
            }
            for score, chunk in scored[:top_k]
        ]
        return {
            "query": query,
            "results": results,
            "indexed_chunks": len(self.chunks),
        }
