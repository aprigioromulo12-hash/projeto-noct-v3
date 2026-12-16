from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
import httpx

from app.cache import HybridDiskCache
from app.config import settings
from app.models import AgentRequest, AgentResponse
from app.orchestrator import NoctOrchestrator
from app.tools.local_rag import LocalRagIndex

app = FastAPI(
    title="Projeto Noct Orchestrator",
    version="1.0.0",
    description="Servidor Orquestrador FastAPI integrado ao llama-server (--jinja) e cliente Android com.faixa.luna0048",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)

cache = HybridDiskCache(
    cache_dir=settings.noct_cache_dir,
    ttl_seconds=settings.noct_cache_ttl_seconds,
)
rag_index = LocalRagIndex(rag_dir=settings.noct_rag_dir)
orchestrator = NoctOrchestrator(cache=cache, rag_index=rag_index)


@app.get("/health")
async def health_check() -> dict[str, object]:
    return {
        "status": "ok",
        "llama_server_url": settings.llama_server_url,
        "model": settings.llama_model_name,
        "rag_chunks": len(rag_index.chunks),
        "cache": cache.stats(),
    }


@app.post("/api/agent", response_model=AgentResponse)
async def run_agent(request: AgentRequest) -> AgentResponse:
    try:
        return await orchestrator.run(request)
    except httpx.ConnectError as exc:
        raise HTTPException(
            status_code=503,
            detail=f"llama-server indisponível em {settings.llama_server_url}: {exc}",
        ) from exc
    except httpx.HTTPStatusError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Erro do motor llama-server (HTTP {exc.response.status_code})",
        ) from exc


@app.post("/api/rag/reindex")
async def reindex_local_rag() -> dict[str, int]:
    total = rag_index.reindex()
    return {"indexed_chunks": total}


@app.get("/api/cache/stats")
async def get_cache_stats() -> dict[str, int]:
    return cache.stats()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=settings.noct_api_host,
        port=settings.noct_api_port,
        reload=False,
    )
