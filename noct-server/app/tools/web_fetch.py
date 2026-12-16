from typing import Any
from bs4 import BeautifulSoup
import httpx

from app.cache import HybridDiskCache
from app.config import settings
from app.url_validator import validate_url_head


def _extract_clean_text(html: str, max_chars: int) -> tuple[str, str]:
    soup = BeautifulSoup(html, "html.parser")
    title = soup.title.string.strip() if soup.title and soup.title.string else "Documento Web"
    for tag in soup(["script", "style", "nav", "footer", "header", "aside", "noscript"]):
        tag.decompose()
    lines = [line.strip() for line in soup.get_text(separator="\n").splitlines()]
    clean = "\n".join(line for line in lines if line)
    return title, clean[:max_chars]


async def execute_web_fetch(
    url: str,
    max_chars: int,
    cache: HybridDiskCache,
) -> dict[str, Any]:
    """Camada 2 (Leitura): extrai texto limpo de URL validada via HEAD com fallback em cache se der 404."""
    fresh_cached = cache.get("web_fetch", url)
    if fresh_cached is not None:
        return {
            **fresh_cached,
            "content": fresh_cached["content"][:max_chars],
            "from_cache": True,
        }

    head_check = await validate_url_head(url, settings.noct_head_timeout_seconds)
    if not head_check.ok:
        stale_cached = cache.get("web_fetch", url, allow_stale=True)
        if stale_cached is not None:
            return {
                **stale_cached,
                "content": stale_cached["content"][:max_chars],
                "http_status": head_check.status_code or 404,
                "from_cache": True,
                "cache_fallback": True,
                "note": f"Link indisponível ({head_check.reason}); conteúdo servido do cache local.",
            }
        return {
            "url": url,
            "ok": False,
            "http_status": head_check.status_code,
            "error": f"URL rejeitada na validação HEAD: {head_check.reason}",
            "from_cache": False,
        }

    try:
        async with httpx.AsyncClient(
            follow_redirects=True,
            timeout=10.0,
            headers={"User-Agent": "NoctOrchestrator/1.0"},
        ) as client:
            resp = await client.get(head_check.url)
            if resp.status_code >= 400:
                stale_cached = cache.get("web_fetch", url, allow_stale=True)
                if stale_cached is not None:
                    return {
                        **stale_cached,
                        "content": stale_cached["content"][:max_chars],
                        "http_status": resp.status_code,
                        "from_cache": True,
                        "cache_fallback": True,
                    }
                return {
                    "url": head_check.url,
                    "ok": False,
                    "http_status": resp.status_code,
                    "error": f"Falha ao baixar URL (HTTP {resp.status_code})",
                    "from_cache": False,
                }

            title, clean_text = _extract_clean_text(resp.text, max_chars=max(max_chars, 6000))
            payload = {
                "url": str(resp.url),
                "ok": True,
                "title": title,
                "http_status": resp.status_code,
                "content": clean_text[:max_chars],
                "excerpt": clean_text[:300],
                "from_cache": False,
                "cache_fallback": False,
            }
            cache.set("web_fetch", url, {**payload, "content": clean_text})
            return payload
    except httpx.HTTPError as exc:
        stale_cached = cache.get("web_fetch", url, allow_stale=True)
        if stale_cached is not None:
            return {
                **stale_cached,
                "content": stale_cached["content"][:max_chars],
                "from_cache": True,
                "cache_fallback": True,
            }
        return {
            "url": url,
            "ok": False,
            "http_status": 0,
            "error": f"Erro ao ler página: {exc.__class__.__name__}",
            "from_cache": False,
        }
