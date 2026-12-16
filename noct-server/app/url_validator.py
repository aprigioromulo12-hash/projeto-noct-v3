from dataclasses import dataclass
from urllib.parse import urlparse
import httpx


@dataclass(frozen=True)
class UrlCheckResult:
    url: str
    ok: bool
    status_code: int
    reason: str


async def validate_url_head(url: str, timeout_seconds: float = 4.0) -> UrlCheckResult:
    """Executa HTTP HEAD antes de repassar qualquer URL ao modelo (aceita apenas 200-399)."""
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return UrlCheckResult(url=url, ok=False, status_code=0, reason="URL inválida")

    headers = {
        "User-Agent": "NoctOrchestrator/1.0 (+local-verification)"
    }
    try:
        async with httpx.AsyncClient(
            follow_redirects=True,
            timeout=httpx.Timeout(timeout_seconds),
            headers=headers,
        ) as client:
            resp = await client.head(url)
            if resp.status_code == 405:
                # Alguns servidores bloqueiam HEAD; valida cabeçalho com GET sem baixar corpo completo
                async with client.stream("GET", url) as stream_resp:
                    status = stream_resp.status_code
                    return UrlCheckResult(
                        url=str(stream_resp.url),
                        ok=200 <= status <= 399,
                        status_code=status,
                        reason="OK (GET fallback 405)" if 200 <= status <= 399 else f"HTTP {status}",
                    )
            return UrlCheckResult(
                url=str(resp.url),
                ok=200 <= resp.status_code <= 399,
                status_code=resp.status_code,
                reason="OK" if 200 <= resp.status_code <= 399 else f"HTTP {resp.status_code}",
            )
    except httpx.HTTPError as exc:
        return UrlCheckResult(url=url, ok=False, status_code=0, reason=f"Erro de rede: {exc.__class__.__name__}")
