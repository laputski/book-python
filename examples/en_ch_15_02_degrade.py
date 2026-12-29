# Extracted from the book automatically. Lines above the mark are not part of the listing.
from stubs import Answer, RerankerUnavailable, SourceError, compose, fan_out, fuse, rerank, sources  # noqa: F401
# --- the listing ---
async def handle(question: str) -> Answer:
    degraded: list[str] = []
    healthy = dict(sources)
    try:
        found = await fan_out(healthy, question, k=20)
    except* SourceError as group:                  # the source failure of Section 5.3
        for exc in group.exceptions:
            if isinstance(exc, SourceError):
                degraded.append(exc.source)
                healthy.pop(exc.source, None)
        found = await fan_out(healthy, question, k=20)

    candidates = fuse(found)                       # rank fusion from Section 11.2
    try:
        ranked = await rerank(question, candidates)
    except RerankerUnavailable:
        degraded.append("reranker")
        ranked = candidates                        # fusion order as the fallback

    return await compose(question, ranked, degraded=degraded)
