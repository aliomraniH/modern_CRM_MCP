"""In-memory cache for MCP agent working memory.

Provides a fast key-value store that agents can use to:
- Store intermediate results (contacts, emails, computed data)
- Batch process data without repeated API calls
- Build workflows that span multiple tool calls
- Avoid Google API rate limits by caching fetched data

Features:
- TTL-based expiration (default 30 minutes)
- Namespaced keys for organized storage
- Bulk operations (put/get multiple keys)
- Stats tracking (hits, misses, evictions)
"""

import logging
import time
import threading
from typing import Any, Optional
from collections import OrderedDict

logger = logging.getLogger(__name__)

DEFAULT_TTL = 1800
MAX_ENTRIES = 10000


class CacheEntry:
    __slots__ = ("value", "created_at", "expires_at", "access_count", "last_accessed")

    def __init__(self, value: Any, ttl: int):
        now = time.time()
        self.value = value
        self.created_at = now
        self.expires_at = now + ttl
        self.access_count = 0
        self.last_accessed = now

    @property
    def is_expired(self) -> bool:
        return time.time() > self.expires_at

    @property
    def ttl_remaining(self) -> int:
        return max(0, int(self.expires_at - time.time()))


class AgentCache:
    def __init__(self, max_entries: int = MAX_ENTRIES, default_ttl: int = DEFAULT_TTL):
        self._store: OrderedDict[str, CacheEntry] = OrderedDict()
        self._lock = threading.Lock()
        self._max_entries = max_entries
        self._default_ttl = default_ttl
        self._hits = 0
        self._misses = 0
        self._evictions = 0
        self._total_puts = 0

    def put(self, key: str, value: Any, ttl: Optional[int] = None) -> dict:
        effective_ttl = ttl if ttl is not None else self._default_ttl
        with self._lock:
            if key in self._store:
                del self._store[key]

            while len(self._store) >= self._max_entries:
                evicted_key, _ = self._store.popitem(last=False)
                self._evictions += 1
                logger.debug(f"Cache evicted: {evicted_key}")

            self._store[key] = CacheEntry(value, effective_ttl)
            self._total_puts += 1

        logger.debug(f"Cache put: {key} (ttl={effective_ttl}s)")
        return {"key": key, "ttl": effective_ttl, "stored": True}

    def get(self, key: str, default: Any = None) -> Any:
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                self._misses += 1
                return default
            if entry.is_expired:
                del self._store[key]
                self._misses += 1
                return default
            entry.access_count += 1
            entry.last_accessed = time.time()
            self._store.move_to_end(key)
            self._hits += 1
            return entry.value

    def delete(self, key: str) -> bool:
        with self._lock:
            if key in self._store:
                del self._store[key]
                return True
            return False

    def exists(self, key: str) -> bool:
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                return False
            if entry.is_expired:
                del self._store[key]
                return False
            return True

    def list_keys(self, prefix: Optional[str] = None) -> list[dict]:
        with self._lock:
            self._cleanup_expired()
            keys = []
            for key, entry in self._store.items():
                if prefix and not key.startswith(prefix):
                    continue
                keys.append({
                    "key": key,
                    "ttl_remaining": entry.ttl_remaining,
                    "access_count": entry.access_count,
                    "type": type(entry.value).__name__,
                })
            return keys

    def put_many(self, items: dict[str, Any], ttl: Optional[int] = None) -> dict:
        results = {}
        for key, value in items.items():
            results[key] = self.put(key, value, ttl)
        return {"stored": len(results), "keys": list(results.keys())}

    def get_many(self, keys: list[str]) -> dict[str, Any]:
        results = {}
        for key in keys:
            val = self.get(key)
            if val is not None:
                results[key] = val
        return results

    def clear(self, prefix: Optional[str] = None) -> int:
        with self._lock:
            if prefix is None:
                count = len(self._store)
                self._store.clear()
                return count
            to_delete = [k for k in self._store if k.startswith(prefix)]
            for k in to_delete:
                del self._store[k]
            return len(to_delete)

    def stats(self) -> dict:
        with self._lock:
            self._cleanup_expired()
            total_requests = self._hits + self._misses
            return {
                "entries": len(self._store),
                "max_entries": self._max_entries,
                "default_ttl": self._default_ttl,
                "hits": self._hits,
                "misses": self._misses,
                "hit_rate": round(self._hits / total_requests * 100, 1) if total_requests > 0 else 0,
                "total_puts": self._total_puts,
                "evictions": self._evictions,
            }

    def _cleanup_expired(self):
        expired = [k for k, v in self._store.items() if v.is_expired]
        for k in expired:
            del self._store[k]

    def get_entry_info(self, key: str) -> Optional[dict]:
        with self._lock:
            entry = self._store.get(key)
            if entry is None or entry.is_expired:
                return None
            return {
                "key": key,
                "ttl_remaining": entry.ttl_remaining,
                "access_count": entry.access_count,
                "created_at": entry.created_at,
                "last_accessed": entry.last_accessed,
                "type": type(entry.value).__name__,
            }


agent_cache = AgentCache()
