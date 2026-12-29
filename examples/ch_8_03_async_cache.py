import asyncio
from collections import OrderedDict
from collections.abc import Awaitable, Callable

class SingleFlightCache[K, V]:
    """Кэш, в котором одновременные промахи по одному ключу ждут одного вычисления."""

    def __init__(self, capacity: int = 4096) -> None:
        self._done: OrderedDict[K, V] = OrderedDict()
        self._running: dict[K, asyncio.Task[V]] = {}
        self._capacity = capacity

    async def get(self, key: K, compute: Callable[[], Awaitable[V]]) -> V:
        if key in self._done:
            self._done.move_to_end(key)
            return self._done[key]
        if key not in self._running:
            self._running[key] = asyncio.create_task(self._fill(key, compute))
        return await asyncio.shield(self._running[key])

    async def _fill(self, key: K, compute: Callable[[], Awaitable[V]]) -> V:
        try:
            value = await compute()
        finally:
            del self._running[key]
        self._done[key] = value
        if len(self._done) > self._capacity:
            self._done.popitem(last=False)
        return value
