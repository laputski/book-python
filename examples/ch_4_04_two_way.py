# Extracted from the book automatically. Lines above the mark are not part of the listing.
from stubs import Chunk  # noqa: F401
# --- the listing ---
from collections.abc import Generator

def adaptive_batcher(initial: int = 64) -> Generator[
        tuple[Chunk, ...], Chunk | int | None, tuple[Chunk, ...]]:
    """Принимает фрагмент либо новый размер пакета; отдаёт готовый пакет или пустой кортеж."""
    size = initial
    buffer: list[Chunk] = []
    ready: tuple[Chunk, ...] = ()
    while True:
        message = yield ready
        ready = ()
        if message is None:               # поток исчерпан, отдаём остаток
            return tuple(buffer)
        if isinstance(message, int):      # вызывающий сообщил новый размер
            size = max(1, message)
        else:
            buffer.append(message)
        if len(buffer) >= size:
            ready = tuple(buffer[:size])
            del buffer[:size]
