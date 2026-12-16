import json
from pathlib import Path
import pytest

from app.cache import HybridDiskCache
from app.orchestrator import NoctOrchestrator, sanitize_turn_citations
from app.tools.local_rag import LocalRagIndex


def test_sanitize_turn_citations_removes_hallucinated_urls():
    allowed = {"https://docs.python.org/3/"}
    raw = "Consulte https://docs.python.org/3/ e também https://fake-invented-link.example/404."
    cleaned = sanitize_turn_citations(raw, allowed)
    assert "https://docs.python.org/3/" in cleaned
    assert "https://fake-invented-link.example/404" not in cleaned
    assert "[URL removida: não verificada neste turno]" in cleaned


def test_cache_serves_stale_fallback_for_404(tmp_path: Path):
    cache = HybridDiskCache(cache_dir=tmp_path, ttl_seconds=0)
    cache.set("web_fetch", "https://exemplo.local/artigo", {
        "url": "https://exemplo.local/artigo",
        "content": "Conteúdo preservado em cache local.",
        "ok": True,
    })
    assert cache.get("web_fetch", "https://exemplo.local/artigo", allow_stale=False) is None
    stale = cache.get("web_fetch", "https://exemplo.local/artigo", allow_stale=True)
    assert stale is not None
    assert stale["content"] == "Conteúdo preservado em cache local."


def test_local_rag_retrieves_private_docs(tmp_path: Path):
    doc = tmp_path / "runbook.md"
    doc.write_text("Porta padrão do orquestrador Noct na LAN é 8000 com FastAPI.", encoding="utf-8")
    rag = LocalRagIndex(tmp_path)
    res = rag.search("qual a porta do orquestrador?", top_k=2)
    assert len(res["results"]) == 1
    assert "8000" in res["results"][0]["excerpt"]


@pytest.mark.asyncio
async def test_rejects_unknown_tool_and_malformed_json(tmp_path: Path):
    cache = HybridDiskCache(cache_dir=tmp_path)
    rag = LocalRagIndex(tmp_path)
    orch = NoctOrchestrator(cache=cache, rag_index=rag)

    res1, rec1, _ = await orch._validate_and_execute_tool(
        step=1,
        raw_name="shell_exec",
        raw_arguments="{}",
        allow_web=True,
        allow_local_rag=True,
        verified_map={},
        local_docs=set(),
    )
    assert rec1.status == "rejected"
    assert "não permitida" in res1["error"]

    res2, rec2, _ = await orch._validate_and_execute_tool(
        step=2,
        raw_name="web_search",
        raw_arguments="{invalid json",
        allow_web=True,
        allow_local_rag=True,
        verified_map={},
        local_docs=set(),
    )
    assert rec2.status == "rejected"
    assert "JSON" in res2["error"]
