import asyncio
from typing import Any
import httpx
from duckduckgo_search import DDGS
from tavily import TavilyClient

from app.cache import HybridDiskCache
from app.config import settings
from app.url_validator import validate_url_head


async def _search_tavily(query: str, max_results: int) -> list[dict[str, str]]:
    if not settings.tavily_api_key:
        return []

    def _run() -> list[dict[str, str]]:
        client = TavilyClient(api_key=settings.tavily_api_key)
        res = client.search(query=query, max_results=max_results, search_depth="basic")
        items: list[dict[str, str]] = []
        for row in res.get("results", []):
            if row.get("url"):
                items.append({
                    "title": str(row.get("title", "Sem título")),
                    "url": str(row["url"]),
                    "snippet": str(row.get("content", ""))[:450],
                    "provider": "tavily",
                })
        return items

    return await asyncio.to_thread(_run)


async def _search_brave(query: str, max_results: int) -> list[dict[str, str]]:
    if not settings.brave_api_key:
        return []

    headers = {
        "Accept": "application/json",
        "X-Subscription-Token": settings.brave_api_key,
    }
    async with httpx.AsyncClient(timeout=8.0) as client:
        resp = await client.get(
            "https://api.search.brave.com/res/v1/web/search",
            params={"q": query, "count": max_results},
            headers=headers,
        )
        resp.raise_for_status()
        data = resp.json()
        items: list[dict[str, str]] = []
        for row in data.get("web", {}).get("results", []):
            if row.get("url"):
                items.append({
                    "title": str(row.get("title", "Sem título")),
                    "url": str(row["url"]),
                    "snippet": str(row.get("description", ""))[:450],
                    "provider": "brave",
                })
        return items


async def _search_duckduckgo(query: str, max_results: int) -> list[dict[str, str]]:
    if not settings.enable_ddg_fallback:
        return []

    def _run() -> list[dict[str, str]]:
        items: list[dict[str, str]] = []
        with DDGS() as ddgs:
            for row in ddgs.text(query, max_results=max_results):
                href = row.get("href")
                if href:
                    items.append({
                        "title": str(row.get("title", "Sem título")),
                        "url": str(href),
                        "snippet": str(row.get("body", ""))[:450],
                        "provider": "duckduckgo",
                    })
        return items

    return await asyncio.to_thread(_run)


async def execute_web_search(
    query: str,
    max_results: int,
    cache: HybridDiskCache,
) -> dict[str, Any]:
    """Camada 1 (Descoberta): Tavily -> Brave -> DuckDuckGo + validação HTTP HEAD obrigatória."""
    cache_key = f"{query.strip().lower()}::{max_results}"
    cached = cache.get("web_search", cache_key)
    if cached is not None:
        return {**cached, "from_cache": True}

    raw_candidates: list[dict[str, str]] = []
    provider_used = "none"

    for name, fn in (
        ("tavily", _search_tavily),
        ("brave", _search_brave),
        ("duckduckgo", _search_duckduckgo),
    ):
        try:
            raw_candidates = await fn(query, max_results)
            if raw_candidates:
                provider_used = name
                break
        except Exception:
            continue

    checks = await asyncio.gather(
        *(validate_url_head(item["url"], settings.noct_head_timeout_seconds) for item in raw_candidates)
    )

    verified_results: list[dict[str, Any]] = []
    rejected_urls: list[dict[str, Any]] = []

    for item, check in zip(raw_candidates, checks):
        if check.ok:
            verified_results.append({
                "title": item["title"],
                "url": check.url,
                "snippet": item["snippet"],
                "http_status": check.status_code,
                "provider": item["provider"],
            })
        else:
            stale_page = cache.get("web_fetch", item["url"], allow_stale=True)
            if stale_page is not None:
                verified_results.append({
                    "title": item["title"],
                    "url": item["url"],
                    "snippet": f"[Cache Fallback] {stale_page.get('excerpt', item['snippet'])}",
                    "http_status": check.status_code or 404,
                    "provider": f"{item['provider']}+cache",
                    "from_cache": True,
                })
            else:
                rejected_urls.append({
                    "url": item["url"],
                    "status": check.status_code,
                    "reason": check.reason,
                })

    payload = {
        "query": query,
        "provider": provider_used,
        "results": verified_results,
        "rejected_count": len(rejected_urls),
        "from_cache": False,
    }
    if verified_results:
        cache.set("web_search", cache_key, payload)
    return payload
