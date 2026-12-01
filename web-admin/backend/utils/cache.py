"""
Shared Thread-Safe In-Memory TTL Cache for Backend Services.
Giúp giảm mạnh số lần đọc (reads) Firestore, giảm tải CPU/RAM và đảm bảo
dữ liệu luôn tươi mới bằng cơ chế vô hiệu hóa cache (invalidation) ngay khi ghi (write).
"""

import time
from collections import OrderedDict
from threading import Lock


class TTLCache:
    def __init__(self, max_entries: int = 256, default_ttl: float = 60.0):
        self._max_entries = max(16, int(max_entries))
        self._default_ttl = float(default_ttl)
        self._store = OrderedDict()  # key -> (expires_at, value)
        self._lock = Lock()
        self._hits = 0
        self._misses = 0

    def get(self, key: str):
        now = time.monotonic()
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                self._misses += 1
                return None
            expires_at, value = entry
            if now >= expires_at:
                self._store.pop(key, None)
                self._misses += 1
                return None
            self._store.move_to_end(key)
            self._hits += 1
            return value

    def set(self, key: str, value, ttl: float | None = None):
        ttl_sec = self._default_ttl if ttl is None else float(ttl)
        expires_at = time.monotonic() + max(1.0, ttl_sec)
        with self._lock:
            if key in self._store:
                self._store.move_to_end(key)
            self._store[key] = (expires_at, value)
            while len(self._store) > self._max_entries:
                self._store.popitem(last=False)

    def invalidate(self, *keys: str):
        with self._lock:
            for key in keys:
                self._store.pop(key, None)

    def invalidate_prefix(self, prefix: str):
        with self._lock:
            to_delete = [k for k in self._store if k.startswith(prefix)]
            for k in to_delete:
                self._store.pop(k, None)

    def clear(self):
        with self._lock:
            self._store.clear()

    def stats(self):
        with self._lock:
            return {
                "size": len(self._store),
                "max_entries": self._max_entries,
                "hits": self._hits,
                "misses": self._misses,
            }


# Shared global backend cache instance
app_cache = TTLCache(max_entries=256, default_ttl=60.0)
