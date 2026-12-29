import asyncio
from collections.abc import AsyncIterator, Callable, Awaitable
from contextlib import asynccontextmanager
from typing import Protocol

class Closeable(Protocol):
    async def aclose(self) -> None: ...

class Pool[C: Closeable]:
    def __init__(self, factory: Callable[[], Awaitable[C]], size: int = 8) -> None:
        self._factory = factory
        self._free: list[C] = []                   # healthy connections without an owner
        self._slots = asyncio.Semaphore(size)      # how many may be handed out at once

    @asynccontextmanager
    async def acquire(self) -> AsyncIterator[C]:
        async with self._slots:
            conn = self._free.pop() if self._free else await self._factory()
            broken = False
            try:
                yield conn
            except (ConnectionError, asyncio.CancelledError):
                broken = True
                raise
            finally:
                if broken:
                    await conn.aclose()
                else:
                    self._free.append(conn)
