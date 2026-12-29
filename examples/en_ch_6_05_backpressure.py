import asyncio
from collections.abc import AsyncIterator

async def with_backpressure(source: AsyncIterator[str],
                            capacity: int = 8) -> AsyncIterator[str]:
    queue: asyncio.Queue[str] = asyncio.Queue(maxsize=capacity)

    async def pump() -> None:
        try:
            async for part in source:
                await queue.put(part)          # waits when the queue is full
        finally:
            queue.shutdown()                   # no more parts will come

    task = asyncio.create_task(pump())
    try:
        while True:
            try:
                part = await queue.get()
            except asyncio.QueueShutDown:
                break
            yield part
        await task                             # a source failure surfaces here
    finally:
        task.cancel()
        await asyncio.wait({task})
