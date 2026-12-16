from typing import Any, Literal
from pydantic import BaseModel, Field, HttpUrl


class AgentRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=4000, description="Pergunta ou comando do cliente Android")
    session_id: str = Field(default="android-default", max_length=128)
    allow_web: bool = Field(default=True, description="Permite ferramentas web_search e web_fetch")
    allow_local_rag: bool = Field(default=True, description="Permite consulta à memória local privada")
    client_mode: Literal["lan", "hybrid"] = Field(default="lan")


class VerifiedSource(BaseModel):
    url: str
    title: str
    http_status: int
    source_layer: Literal["web_search", "web_fetch", "cache_fallback"]
    from_cache: bool = False


class ToolExecutionRecord(BaseModel):
    step: int
    tool_name: Literal["web_search", "web_fetch", "local_rag"]
    arguments: dict[str, Any]
    status: Literal["ok", "rejected", "error", "cache_fallback"]
    latency_ms: float
    summary: str


class AgentResponse(BaseModel):
    session_id: str
    answer: str
    verified_urls: list[VerifiedSource] = Field(default_factory=list)
    local_documents: list[str] = Field(default_factory=list)
    tool_trace: list[ToolExecutionRecord] = Field(default_factory=list)
    cache_hits: int = 0
    model: str


class WebSearchArgs(BaseModel):
    query: str = Field(..., min_length=2, max_length=300)
    max_results: int = Field(default=5, ge=1, le=8)


class WebFetchArgs(BaseModel):
    url: HttpUrl
    max_chars: int = Field(default=3500, ge=300, le=12000)


class LocalRagArgs(BaseModel):
    query: str = Field(..., min_length=2, max_length=300)
    top_k: int = Field(default=3, ge=1, le=8)
