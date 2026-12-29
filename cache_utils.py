"""
Response caching system to reduce API calls and token usage.
Supports TTL-based expiration and multiple cache strategies.
"""

import time
import json
import hashlib
import logging
from typing import Any, Optional, Dict, Callable
from datetime import datetime, timedelta
from timezone_utils import get_now_brasilia

logger = logging.getLogger(__name__)


class CacheEntry:
    """Single cache entry with metadata."""
    
    def __init__(self, key: str, value: Any, ttl: int = 3600):
        self.key = key
        self.value = value
        self.ttl = ttl  # seconds
        self.created_at = time.time()
        self.accessed_at = self.created_at
        self.hit_count = 0
    
    def is_expired(self) -> bool:
        """Check if cache entry has expired."""
        return time.time() - self.created_at > self.ttl
    
    def access(self):
        """Record a cache hit."""
        self.accessed_at = time.time()
        self.hit_count += 1


class ResponseCache:
    """
    LRU cache with TTL support.
    Automatically evicts old or expired entries.
    """
    
    def __init__(self, max_size: int = 1000):
        self.cache: Dict[str, CacheEntry] = {}
        self.max_size = max_size
        self.stats = {
            'hits': 0,
            'misses': 0,
            'evictions': 0,
            'total_size_bytes': 0
        }
    
    def _make_key(self, prefix: str, *args, **kwargs) -> str:
        """Generate cache key from arguments, ignoring non-serializable context objects."""
        clean_args = []
        for a in args:
            if hasattr(a, '__class__') and 'RunContext' in a.__class__.__name__:
                continue
            clean_args.append(str(a) if not isinstance(a, (int, float, bool, str, list, dict)) else a)
        
        clean_kwargs = {
            k: (str(v) if not isinstance(v, (int, float, bool, str, list, dict)) else v)
            for k, v in kwargs.items()
            if not (hasattr(v, '__class__') and 'RunContext' in v.__class__.__name__)
        }

        try:
            key_data = f"{prefix}:{json.dumps(clean_args, sort_keys=True)}:{json.dumps(clean_kwargs, sort_keys=True)}"
        except Exception:
            key_data = f"{prefix}:{str(clean_args)}:{str(clean_kwargs)}"
        return hashlib.md5(key_data.encode()).hexdigest()
    
    def get(self, key: str) -> Optional[Any]:
        """Retrieve from cache if not expired."""
        if key not in self.cache:
            self.stats['misses'] += 1
            return None
        
        entry = self.cache[key]
        if entry.is_expired():
            del self.cache[key]
            self.stats['misses'] += 1
            logger.debug(f"Cache entry expired: {key}")
            return None
        
        entry.access()
        self.stats['hits'] += 1
        return entry.value
    
    def set(self, key: str, value: Any, ttl: int = 3600):
        """Store in cache with TTL."""
        # Evict expired entries first
        self._evict_expired()
        
        # If cache is full, evict LRU
        if len(self.cache) >= self.max_size:
            self._evict_lru()
        
        entry = CacheEntry(key, value, ttl)
        self.cache[key] = entry
        logger.info(f"Cache set: {key} (TTL: {ttl}s)")
    
    def _evict_expired(self):
        """Remove all expired entries."""
        expired_keys = [k for k, v in self.cache.items() if v.is_expired()]
        for key in expired_keys:
            del self.cache[key]
            self.stats['evictions'] += 1
    
    def _evict_lru(self):
        """Evict least recently used entry."""
        if not self.cache:
            return
        lru_key = min(self.cache.keys(), key=lambda k: self.cache[k].accessed_at)
        del self.cache[lru_key]
        self.stats['evictions'] += 1
        logger.info(f"LRU eviction: {lru_key}")
    
    def clear(self):
        """Clear entire cache."""
        self.cache.clear()
        logger.info("Cache cleared")
    
    def stats_summary(self) -> Dict:
        """Get cache statistics."""
        total_entries = len(self.cache)
        hit_rate = self.stats['hits'] / (self.stats['hits'] + self.stats['misses']) if (self.stats['hits'] + self.stats['misses']) > 0 else 0
        
        return {
            'total_entries': total_entries,
            'max_size': self.max_size,
            'hits': self.stats['hits'],
            'misses': self.stats['misses'],
            'hit_rate': f"{hit_rate * 100:.1f}%",
            'evictions': self.stats['evictions'],
            'memory_usage_mb': sum(len(json.dumps(v.value)) for v in self.cache.values()) / (1024 * 1024)
        }


import functools

# Global cache instance
_response_cache = ResponseCache()


def cache_response(ttl: int = 3600):
    """
    Decorator to cache function responses while preserving original function metadata.
    
    Args:
        ttl: Time to live in seconds (default 1 hour)
    """
    def decorator(func: Callable):
        @functools.wraps(func)
        async def wrapper(*args, **kwargs):
            # Generate cache key from function name and arguments
            cache_key = _response_cache._make_key(func.__name__, *args, **kwargs)
            
            # Try to get from cache
            cached = _response_cache.get(cache_key)
            if cached is not None:
                logger.debug(f"Cache hit for {func.__name__}")
                return cached
            
            # Execute function and cache result
            result = await func(*args, **kwargs)
            _response_cache.set(cache_key, result, ttl)
            return result
        
        return wrapper
    return decorator


def invalidate_cache(prefix: str = None):
    """
    Invalidate cache entries matching a prefix or clear all.
    
    Args:
        prefix: If provided, only clear keys matching this prefix
    """
    if prefix is None:
        _response_cache.clear()
    else:
        keys_to_delete = [k for k in _response_cache.cache.keys() if k.startswith(prefix)]
        for key in keys_to_delete:
            del _response_cache.cache[key]
        logger.info(f"Invalidated {len(keys_to_delete)} cache entries matching '{prefix}'")


def get_cache_stats() -> Dict:
    """Get current cache statistics."""
    return _response_cache.stats_summary()


class CacheContext:
    """Context manager for cache invalidation on success/failure."""
    
    def __init__(self, cache_key: str, ttl: int = 3600):
        self.cache_key = cache_key
        self.ttl = ttl
        self.result = None
    
    def __enter__(self):
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        if exc_type is None:
            # Success: cache the result if set
            if self.result is not None:
                _response_cache.set(self.cache_key, self.result, self.ttl)
    
    def set_result(self, value: Any):
        """Set result to be cached."""
        self.result = value


if __name__ == "__main__":
    print("Testing cache...")
    
    # Test basic caching
    cache = ResponseCache()
    cache.set("test_key", {"data": "example"}, ttl=10)
    print("Cached value:", cache.get("test_key"))
    print("Cache stats:", cache.stats_summary())
