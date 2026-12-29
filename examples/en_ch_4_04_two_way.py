# Extracted from the book automatically. Lines above the mark are not part of the listing.
from stubs import Chunk  # noqa: F401
# --- the listing ---
from collections.abc import Generator

def adaptive_batcher(initial: int = 64) -> Generator[
        tuple[Chunk, ...], Chunk | int | None, tuple[Chunk, ...]]:
    """Accepts a chunk or a new batch size; yields a ready batch or an empty tuple."""
    size = initial
    buffer: list[Chunk] = []
    ready: tuple[Chunk, ...] = ()
    while True:
        message = yield ready
        ready = ()
        if message is None:               # the stream has ended: hand over the remainder
            return tuple(buffer)
        if isinstance(message, int):      # the caller announced a new size
            size = max(1, message)
        else:
            buffer.append(message)
        if len(buffer) >= size:
            ready = tuple(buffer[:size])
            del buffer[:size]
