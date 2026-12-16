import hashlib
import json
import time
from pathlib import Path
from typing import Any


class HybridDiskCache:
    """Cache em memória e disco para reduzir latência, economizar tokens e prover fallback em 404."""

    def __init__(self, cache_dir: Path, ttl_seconds: int = 3600) -> None:
        self._cache_dir = cache_dir
        self._ttl_seconds = ttl_seconds
        self._memory: dict[str, dict[str, Any]] = {}
        self._cache_dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _key_hash(namespace: str, raw_key: str) -> str:
        digest = hashlib.sha256(f"{namespace}:{raw_key}".encode("utf-8")).hexdigest()
        return digest

    def _file_path(self, key_hash: str) -> Path:
        return self._cache_dir / f"{key_hash}.json"

    def get(self, namespace: str, raw_key: str, allow_stale: bool = False) -> Any | None:
        key_hash = self._key_hash(namespace, raw_key)
        now = time.time()

        entry = self._memory.get(key_hash)
        if entry is None:
            disk_file = self._file_path(key_hash)
            if disk_file.exists():
                try:
                    entry = json.loads(disk_file.read_text(encoding="utf-8"))
                    self._memory[key_hash] = entry
                except (OSError, json.JSONDecodeError):
                    return None

        if entry is None:
            return None

        expired = (now - entry.get("stored_at", 0)) > self._ttl_seconds
        if expired and not allow_stale:
            return None

        return entry.get("payload")

    def set(self, namespace: str, raw_key: str, payload: Any) -> None:
        key_hash = self._key_hash(namespace, raw_key)
        entry = {
            "namespace": namespace,
            "key": raw_key,
            "stored_at": time.time(),
            "payload": payload,
        }
        self._memory[key_hash] = entry
        disk_file = self._file_path(key_hash)
        tmp_file = self._cache_dir / f"{key_hash}.tmp"
        tmp_file.write_text(json.dumps(entry, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp_file.replace(disk_file)

    def stats(self) -> dict[str, int]:
        disk_entries = list(self._cache_dir.glob("*.json"))
        return {
            "memory_entries": len(self._memory),
            "disk_entries": len(disk_entries),
            "ttl_seconds": self._ttl_seconds,
        }
