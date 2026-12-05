"""Bounded per-process cache for immutable bond contracts."""

from collections import OrderedDict
from threading import RLock


class ContractCache:
    def __init__(self, capacity: int = 10_000):
        if type(capacity) is not int or capacity <= 0:
            raise ValueError("Cache capacity must be a positive integer")
        self.capacity = capacity
        self._items = OrderedDict()
        self._lock = RLock()
        self.hits = 0
        self.misses = 0

    def get_or_build(self, key, build):
        with self._lock:
            if key in self._items:
                self._items.move_to_end(key)
                self.hits += 1
                return self._items[key]
            value = build()
            self._items[key] = value
            self.misses += 1
            if len(self._items) > self.capacity:
                self._items.popitem(last=False)
            return value

    def __len__(self):
        with self._lock:
            return len(self._items)
