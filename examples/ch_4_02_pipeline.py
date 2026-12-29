# Extracted from the book automatically. Lines above the mark are not part of the listing.
from stubs import Chunk, Sentence, normalize, read_text, split_sentences  # noqa: F401
# --- the listing ---
from collections.abc import Iterable, Iterator
from itertools import batched, groupby
from operator import attrgetter

def read_texts(paths: Iterable[str]) -> Iterator[tuple[str, str]]:
    for path in paths:
        yield path, normalize(read_text(path))

def to_sentences(docs: Iterable[tuple[str, str]]) -> Iterator[Sentence]:
    for doc_id, text in docs:
        yield from split_sentences(doc_id, text)      # делегирование

def to_windows(sents: Iterable[Sentence], size: int = 5,
               overlap: int = 1) -> Iterator[Chunk]:
    for _, doc in groupby(sents, key=attrgetter("doc_id")):
        buffer: list[Sentence] = []
        fresh = 0                       # предложения, ещё не вошедшие ни в одно окно
        for sent in doc:
            buffer.append(sent)
            fresh += 1
            if len(buffer) == size:
                yield Chunk.from_sentences(buffer)
                buffer, fresh = buffer[size - overlap:], 0
        if fresh:
            yield Chunk.from_sentences(buffer)

def build_chunks(paths: Iterable[str], batch: int = 256) -> Iterator[tuple[Chunk, ...]]:
    return batched(to_windows(to_sentences(read_texts(paths))), batch)
