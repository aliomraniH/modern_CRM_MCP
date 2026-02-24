"""MCP cache/memory tools for agent working memory.

Cache tools (5): put, get, list, delete, stats.
Agents use these to store intermediate results, batch data, and avoid repeated API calls.
"""

import logging
import time
from typing import Optional, Any

from services.cache import agent_cache
from services.audit_logger import (
    new_request_id, log_request_received, log_result_delivered,
)

logger = logging.getLogger(__name__)


def register_cache_tools(mcp):
    """Register cache/memory tools on the MCP server."""

    @mcp.tool(
        annotations={
            "title": "Cache Store",
            "readOnlyHint": False,
            "destructiveHint": False,
        }
    )
    def cache_put(
        key: str,
        value: Any,
        ttl: Optional[int] = None,
        namespace: Optional[str] = None,
    ) -> dict:
        """Store a value in agent working memory for later retrieval.

        Use this to cache contacts, email data, computed results, or any data
        you want to reuse across multiple tool calls without hitting Google APIs again.

        Args:
            key: Unique key for this data (e.g., 'contact_5', 'search_results', 'batch_emails').
            value: Any JSON-serializable value (string, number, dict, list).
            ttl: Time-to-live in seconds (default: 1800 = 30 minutes). Set higher for long workflows.
            namespace: Optional prefix to organize keys (e.g., 'contacts', 'emails'). Key becomes 'namespace:key'.
        """
        rid = new_request_id()
        log_request_received(rid, "cache_put", {"key": key, "ttl": ttl, "namespace": namespace})
        full_key = f"{namespace}:{key}" if namespace else key
        result = agent_cache.put(full_key, value, ttl)
        result["request_id"] = rid
        log_result_delivered(rid, True, result)
        return result

    @mcp.tool(
        annotations={
            "title": "Cache Retrieve",
            "readOnlyHint": True,
            "destructiveHint": False,
        }
    )
    def cache_get(
        key: str,
        namespace: Optional[str] = None,
        keys: Optional[list[str]] = None,
    ) -> dict:
        """Retrieve a value from agent working memory.

        Use this to recall previously cached contacts, search results, or any stored data.
        Supports fetching a single key or multiple keys at once for batch operations.

        Args:
            key: The key to retrieve. Ignored if 'keys' is provided.
            namespace: Optional namespace prefix (must match what was used in cache_put).
            keys: Optional list of keys to retrieve in bulk. Returns all found values.
        """
        rid = new_request_id()
        log_request_received(rid, "cache_get", {"key": key, "namespace": namespace, "keys": keys})

        if keys:
            full_keys = [f"{namespace}:{k}" if namespace else k for k in keys]
            values = agent_cache.get_many(full_keys)
            result = {
                "request_id": rid,
                "found": len(values),
                "requested": len(keys),
                "values": values,
            }
        else:
            full_key = f"{namespace}:{key}" if namespace else key
            value = agent_cache.get(full_key)
            result = {
                "request_id": rid,
                "key": full_key,
                "found": value is not None,
                "value": value,
            }

        log_result_delivered(rid, True, {"found": result.get("found")})
        return result

    @mcp.tool(
        annotations={
            "title": "Cache List Keys",
            "readOnlyHint": True,
            "destructiveHint": False,
        }
    )
    def cache_list(
        prefix: Optional[str] = None,
        namespace: Optional[str] = None,
    ) -> dict:
        """List all keys currently stored in agent working memory.

        Use this to see what data is cached, check TTL remaining, and plan batch operations.

        Args:
            prefix: Optional filter — only return keys starting with this prefix.
            namespace: Optional namespace filter (equivalent to prefix='namespace:').
        """
        rid = new_request_id()
        log_request_received(rid, "cache_list", {"prefix": prefix, "namespace": namespace})

        effective_prefix = f"{namespace}:" if namespace else prefix
        keys = agent_cache.list_keys(prefix=effective_prefix)
        stats = agent_cache.stats()
        result = {
            "request_id": rid,
            "keys": keys,
            "count": len(keys),
            "cache_stats": stats,
        }
        log_result_delivered(rid, True, {"count": len(keys)})
        return result

    @mcp.tool(
        annotations={
            "title": "Cache Delete",
            "readOnlyHint": False,
            "destructiveHint": True,
        }
    )
    def cache_delete(
        key: Optional[str] = None,
        namespace: Optional[str] = None,
        clear_all: bool = False,
    ) -> dict:
        """Delete entries from agent working memory.

        Use to clean up after batch operations or free memory.

        Args:
            key: Specific key to delete. If namespace is set, deletes 'namespace:key'.
            namespace: Delete all keys in this namespace (e.g., namespace='contacts' deletes all 'contacts:*' keys).
            clear_all: If True, clears the entire cache. Use with caution.
        """
        rid = new_request_id()
        log_request_received(rid, "cache_delete", {"key": key, "namespace": namespace, "clear_all": clear_all})

        if clear_all:
            count = agent_cache.clear()
            result = {"request_id": rid, "deleted": count, "action": "cleared_all"}
        elif namespace and not key:
            count = agent_cache.clear(prefix=f"{namespace}:")
            result = {"request_id": rid, "deleted": count, "action": f"cleared_namespace:{namespace}"}
        elif key:
            full_key = f"{namespace}:{key}" if namespace else key
            deleted = agent_cache.delete(full_key)
            result = {"request_id": rid, "key": full_key, "deleted": deleted}
        else:
            result = {"request_id": rid, "error": "Provide key, namespace, or clear_all=True"}

        log_result_delivered(rid, True, result)
        return result

    @mcp.tool(
        annotations={
            "title": "Cache Stats",
            "readOnlyHint": True,
            "destructiveHint": False,
        }
    )
    def cache_stats() -> dict:
        """Get cache performance statistics.

        Returns hit/miss rates, entry count, eviction count, and memory usage.
        Use to monitor cache effectiveness during batch operations.
        """
        rid = new_request_id()
        log_request_received(rid, "cache_stats", {})
        stats = agent_cache.stats()
        stats["request_id"] = rid
        log_result_delivered(rid, True, stats)
        return stats

    logger.info("Cache tools registered: cache_put, cache_get, cache_list, cache_delete, cache_stats")
