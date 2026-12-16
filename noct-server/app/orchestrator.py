import json
import re
import time
from typing import Any
import httpx
from pydantic import ValidationError

from app.cache import HybridDiskCache
from app.config import settings
from app.models import (
    AgentRequest,
    AgentResponse,
    LocalRagArgs,
    ToolExecutionRecord,
    VerifiedSource,
    WebFetchArgs,
    WebSearchArgs,
)
from app.tools.local_rag import LocalRagIndex
from app.tools.web_fetch import execute_web_fetch
from app.tools.web_search import execute_web_search

URL_PATTERN = re.compile(r"https?://[^\s\)\]>\"']+")

SYSTEM_PROMPT = """Você é o agente operacional do Projeto Noct.
Regras obrigatórias de operação e confiabilidade:
1. Responda de forma objetiva, técnica e operacional em português.
2. Nunca invente fatos, caminhos de arquivos ou URLs.
3. Use `local_rag` para consultar documentos privados do projeto antes de assumir detalhes internos.
4. Use `web_search` para descoberta na web e `web_fetch` para ler o conteúdo completo de uma URL específica já retornada por `web_search`.
5. Cite APENAS URLs reais que tenham sido retornadas pelas ferramentas neste turno atual. Se nenhuma URL verificada estiver disponível, informe explicitamente que não há fonte externa verificada."""


def build_tool_definitions(allow_web: bool, allow_local_rag: bool) -> list[dict[str, Any]]:
    tools: list[dict[str, Any]] = []
    if allow_web:
        tools.extend([
            {
                "type": "function",
                "function": {
                    "name": "web_search",
                    "description": "Descoberta na web aberta (Tavily / fallback) com validação HTTP HEAD das URLs.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "query": {"type": "string", "description": "Termo de busca objetivo"},
                            "max_results": {"type": "integer", "minimum": 1, "maximum": 8, "default": 5},
                        },
                        "required": ["query"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "web_fetch",
                    "description": "Extrai conteúdo textual limpo de uma URL específica já descoberta.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "url": {"type": "string", "description": "URL HTTP/HTTPS válida"},
                            "max_chars": {"type": "integer", "minimum": 300, "maximum": 12000, "default": 3500},
                        },
                        "required": ["url"],
                    },
                },
            },
        ])
    if allow_local_rag:
        tools.append({
            "type": "function",
            "function": {
                "name": "local_rag",
                "description": "Consulta a memória própria privada (documentos e arquivos locais do Projeto Noct).",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string", "description": "Consulta sobre documentos internos"},
                        "top_k": {"type": "integer", "minimum": 1, "maximum": 8, "default": 3},
                    },
                    "required": ["query"],
                },
            },
        })
    return tools


def sanitize_turn_citations(answer: str, allowed_urls: set[str]) -> str:
    """Garante no pós-processamento que nenhuma URL alucinada sobreviva na resposta final."""
    def _replace(match: re.Match[str]) -> str:
        raw_url = match.group(0).rstrip(".,;:")
        if raw_url in allowed_urls:
            return match.group(0)
        return "[URL removida: não verificada neste turno]"

    return URL_PATTERN.sub(_replace, answer)


class NoctOrchestrator:
    def __init__(self, cache: HybridDiskCache, rag_index: LocalRagIndex) -> None:
        self.cache = cache
        self.rag_index = rag_index

    async def _call_llama(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": settings.llama_model_name,
            "messages": messages,
            "temperature": 0.15,
            "max_tokens": 1024,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"

        async with httpx.AsyncClient(timeout=settings.llama_timeout_seconds) as client:
            resp = await client.post(settings.llama_server_url, json=payload)
            resp.raise_for_status()
            return resp.json()

    async def _validate_and_execute_tool(
        self,
        step: int,
        raw_name: str,
        raw_arguments: str,
        allow_web: bool,
        allow_local_rag: bool,
        verified_map: dict[str, VerifiedSource],
        local_docs: set[str],
    ) -> tuple[dict[str, Any], ToolExecutionRecord, int]:
        started = time.perf_counter()
        cache_hit_delta = 0

        allowed_names = set()
        if allow_web:
            allowed_names.update({"web_search", "web_fetch"})
        if allow_local_rag:
            allowed_names.add("local_rag")

        if raw_name not in allowed_names:
            latency = (time.perf_counter() - started) * 1000
            err = {"error": f"Ferramenta '{raw_name}' não permitida ou inexistente."}
            rec = ToolExecutionRecord(
                step=step,
                tool_name="local_rag" if raw_name not in {"web_search", "web_fetch", "local_rag"} else raw_name,  # type: ignore[arg-type]
                arguments={},
                status="rejected",
                latency_ms=round(latency, 2),
                summary=err["error"],
            )
            return err, rec, 0

        try:
            parsed_args = json.loads(raw_arguments) if raw_arguments else {}
            if not isinstance(parsed_args, dict):
                raise ValueError("Argumentos JSON devem ser um objeto.")
        except (json.JSONDecodeError, ValueError) as exc:
            latency = (time.perf_counter() - started) * 1000
            err = {"error": f"JSON de argumentos inválido para {raw_name}: {exc}"}
            rec = ToolExecutionRecord(
                step=step,
                tool_name=raw_name,  # type: ignore[arg-type]
                arguments={"raw": raw_arguments},
                status="rejected",
                latency_ms=round(latency, 2),
                summary=err["error"],
            )
            return err, rec, 0

        try:
            if raw_name == "web_search":
                validated = WebSearchArgs(**parsed_args)
                result = await execute_web_search(validated.query, validated.max_results, self.cache)
                if result.get("from_cache"):
                    cache_hit_delta += 1
                for item in result.get("results", []):
                    verified_map[item["url"]] = VerifiedSource(
                        url=item["url"],
                        title=item["title"],
                        http_status=int(item["http_status"]),
                        source_layer="cache_fallback" if item.get("from_cache") else "web_search",
                        from_cache=bool(item.get("from_cache", False)),
                    )
                status = "ok"
                summary = f"{len(result.get('results', []))} URLs validadas via {result.get('provider')}"

            elif raw_name == "web_fetch":
                validated = WebFetchArgs(**parsed_args)
                result = await execute_web_fetch(str(validated.url), validated.max_chars, self.cache)
                if result.get("from_cache"):
                    cache_hit_delta += 1
                if result.get("ok"):
                    verified_map[result["url"]] = VerifiedSource(
                        url=result["url"],
                        title=result.get("title", "Documento Web"),
                        http_status=int(result.get("http_status", 200)),
                        source_layer="cache_fallback" if result.get("cache_fallback") else "web_fetch",
                        from_cache=bool(result.get("from_cache", False)),
                    )
                    status = "cache_fallback" if result.get("cache_fallback") else "ok"
                    summary = f"Conteúdo extraído ({len(result.get('content', ''))} chars)"
                else:
                    status = "error"
                    summary = str(result.get("error", "Falha na leitura"))

            else:  # local_rag
                validated = LocalRagArgs(**parsed_args)
                result = self.rag_index.search(validated.query, validated.top_k)
                for row in result.get("results", []):
                    local_docs.add(row["document"])
                status = "ok"
                summary = f"{len(result.get('results', []))} trechos privados recuperados"

        except ValidationError as exc:
            latency = (time.perf_counter() - started) * 1000
            err = {"error": f"Falha de schema para {raw_name}: {exc.errors()}"}
            rec = ToolExecutionRecord(
                step=step,
                tool_name=raw_name,  # type: ignore[arg-type]
                arguments=parsed_args,
                status="rejected",
                latency_ms=round(latency, 2),
                summary=f"Schema inválido em {raw_name}",
            )
            return err, rec, 0

        latency = (time.perf_counter() - started) * 1000
        rec = ToolExecutionRecord(
            step=step,
            tool_name=raw_name,  # type: ignore[arg-type]
            arguments=parsed_args,
            status=status,  # type: ignore[arg-type]
            latency_ms=round(latency, 2),
            summary=summary,
        )
        return result, rec, cache_hit_delta

    async def run(self, request: AgentRequest) -> AgentResponse:
        tools = build_tool_definitions(request.allow_web, request.allow_local_rag)
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": request.query},
        ]

        verified_map: dict[str, VerifiedSource] = {}
        local_docs: set[str] = set()
        tool_trace: list[ToolExecutionRecord] = []
        cache_hits = 0
        final_answer = ""

        for iteration in range(1, settings.noct_max_tool_iterations + 1):
            completion = await self._call_llama(messages, tools)
            choice = completion["choices"][0]["message"]
            tool_calls = choice.get("tool_calls") or []

            if not tool_calls:
                final_answer = str(choice.get("content") or "").strip()
                break

            messages.append({
                "role": "assistant",
                "content": choice.get("content") or "",
                "tool_calls": tool_calls,
            })

            for call in tool_calls:
                fn_info = call.get("function") or {}
                fn_name = str(fn_info.get("name", ""))
                fn_args = str(fn_info.get("arguments", "{}"))
                tool_result, record, hit_delta = await self._validate_and_execute_tool(
                    step=len(tool_trace) + 1,
                    raw_name=fn_name,
                    raw_arguments=fn_args,
                    allow_web=request.allow_web,
                    allow_local_rag=request.allow_local_rag,
                    verified_map=verified_map,
                    local_docs=local_docs,
                )
                tool_trace.append(record)
                cache_hits += hit_delta

                messages.append({
                    "role": "tool",
                    "tool_call_id": call.get("id", f"call_{iteration}"),
                    "name": fn_name,
                    "content": json.dumps(tool_result, ensure_ascii=False),
                })

        if not final_answer:
            # Chamada final sem tools caso o limite de iterações seja atingido
            completion = await self._call_llama(messages, [])
            final_answer = str(completion["choices"][0]["message"].get("content") or "").strip()

        sanitized_answer = sanitize_turn_citations(final_answer, set(verified_map.keys()))

        return AgentResponse(
            session_id=request.session_id,
            answer=sanitized_answer,
            verified_urls=list(verified_map.values()),
            local_documents=sorted(local_docs),
            tool_trace=tool_trace,
            cache_hits=cache_hits,
            model=settings.llama_model_name,
        )
