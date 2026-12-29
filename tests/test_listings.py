"""Execute the listings whose run-time behaviour static checks cannot judge.

Each test guards against a defect once present in the book: it fails on the
listing as it was and passes on the listing as it is. External services are
replaced with fakes. LISTINGS_DIR points the tests at another extraction,
for example one made from an older commit.
"""
from __future__ import annotations

import asyncio
import json
import os
import pathlib
import signal
import sys
import types
from collections.abc import AsyncIterator, Coroutine
from typing import Any

import numpy as np
import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
LISTINGS = pathlib.Path(os.environ.get("LISTINGS_DIR", ROOT / "examples"))
MARK = "# --- the listing ---\n"

sys.path.insert(0, str(ROOT / "examples"))
import stubs  # noqa: E402

pytestmark = pytest.mark.parametrize("locale", ["ru", "en"])


def load(locale: str, chapter: int, name: str, **fakes: Any) -> dict[str, Any]:
    """Run one listing in a namespace of stubs, overridden by the fakes."""
    prefix = "en_" if locale == "en" else ""
    path, = LISTINGS.glob(f"{prefix}ch_{chapter}_[0-9][0-9]_{name}.py")
    source = path.read_text(encoding="utf-8").split(MARK)[-1]
    module = types.ModuleType(name)
    module.__dict__.update({k: v for k, v in vars(stubs).items() if not k.startswith("__")})
    module.__dict__.update(fakes)
    sys.modules[name] = module              # dataclasses look their module up here
    exec(compile(source, str(path), "exec"), module.__dict__)
    return module.__dict__


def run[T](coro: Coroutine[Any, Any, T], limit: float = 2.0) -> T:
    """A hang must fail the test, not stop the suite.

    A listing that swallows cancellation would defeat asyncio.timeout, so a
    signal is used; it repeats to break out of the loop's own cleanup too.
    """
    def give_up(*_: object) -> None:
        raise TimeoutError("the listing hangs")

    previous = signal.signal(signal.SIGALRM, give_up)
    signal.setitimer(signal.ITIMER_REAL, limit, 0.2)
    try:
        return asyncio.run(coro)
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)


async def numbers(count: int, fail_at: int | None = None) -> AsyncIterator[str]:
    for i in range(count):
        if i == fail_at:
            raise ConnectionError("source failed")
        yield str(i)


# --- Chapter 4 ---------------------------------------------------------------

class JoinedChunk:
    @staticmethod
    def from_sentences(sentences: list[stubs.Sentence]) -> tuple[str, ...]:
        return tuple(f"{s.doc_id}{s.text}" for s in sentences)


def test_windows_keep_documents_apart_and_lose_nothing(locale: str) -> None:
    to_windows = load(locale, 4, "pipeline", Chunk=JoinedChunk)["to_windows"]
    sents = [stubs.Sentence("a", str(i)) for i in range(6)]
    sents += [stubs.Sentence("b", str(i)) for i in range(5)]
    windows = list(to_windows(sents, size=5, overlap=1))
    assert windows == [("a0", "a1", "a2", "a3", "a4"), ("a4", "a5"),
                       ("b0", "b1", "b2", "b3", "b4")]


def test_adaptive_batcher_returns_the_remainder(locale: str) -> None:
    batcher = load(locale, 4, "two_way")["adaptive_batcher"](initial=2)
    next(batcher)
    batches = [batcher.send(item) for item in ("a", "b", "c")]
    assert [tuple(b) for b in batches if b] == [("a", "b")]
    with pytest.raises(StopIteration) as stop:
        batcher.send(None)
    assert tuple(stop.value.value) == ("c",)


# --- Chapter 5 ---------------------------------------------------------------

def test_commit_finishes_before_cancellation_propagates(locale: str) -> None:
    commit_safely = load(locale, 5, "shield")["commit_safely"]
    done: list[str] = []

    class Tx:
        async def commit(self) -> None:
            await asyncio.sleep(0.02)
            done.append("committed")

    async def scenario() -> None:
        task = asyncio.create_task(commit_safely(Tx()))
        await asyncio.sleep(0.005)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert done == ["committed"]

    run(scenario())


# --- Chapter 6 ---------------------------------------------------------------

def test_backpressure_delivers_everything(locale: str) -> None:
    wrap = load(locale, 6, "backpressure")["with_backpressure"]

    async def scenario() -> list[str]:
        return [part async for part in wrap(numbers(20), capacity=2)]

    assert run(scenario()) == [str(i) for i in range(20)]


def test_backpressure_closes_early_without_hanging(locale: str) -> None:
    wrap = load(locale, 6, "backpressure")["with_backpressure"]

    async def scenario() -> None:
        stream = wrap(numbers(1000), capacity=2)
        await anext(stream)
        await asyncio.sleep(0)
        await stream.aclose()
        assert asyncio.all_tasks() == {asyncio.current_task()}

    run(scenario())


def test_backpressure_reports_source_failure(locale: str) -> None:
    wrap = load(locale, 6, "backpressure")["with_backpressure"]
    got: list[str] = []

    async def scenario() -> None:
        async for part in wrap(numbers(5, fail_at=3), capacity=2):
            got.append(part)

    with pytest.raises(ConnectionError):
        run(scenario())
    assert got == ["0", "1", "2"]


def test_keepalive_closes_while_waiting_for_the_source(locale: str) -> None:
    wrap = load(locale, 6, "keepalive")["with_keepalive"]
    closed: list[bool] = []

    async def slow() -> AsyncIterator[str]:
        try:
            await asyncio.sleep(10)
            yield "late"
        finally:
            closed.append(True)

    async def scenario() -> None:
        stream = wrap(slow(), every=0.01)
        assert "ping" in await anext(stream)
        await stream.aclose()

    run(scenario())
    assert closed == [True]


def test_lookahead_ends_with_the_stream_and_searches_between_streams(locale: str) -> None:
    open_streams: list[str] = []
    searched: list[str] = []
    drafts = iter([[("a", 0.9), ("unsure", 0.1)], [("b", 0.9)]])

    async def stream() -> AsyncIterator[tuple[str, float]]:
        open_streams.append("open")
        try:
            for item in next(drafts):
                yield item
        finally:
            open_streams.pop()

    async def retrieve(query: str) -> list[Any]:
        assert not open_streams, "the model keeps generating during the search"
        searched.append(query)
        return []

    async def finish(*_: object) -> AsyncIterator[str]:
        raise AssertionError("the answer was already complete")
        yield ""

    flare = load(locale, 6, "flare", retrieve=retrieve, THRESHOLD=0.7,
                 model=types.SimpleNamespace(stream=lambda prompt: stream()),
                 build_prompt=lambda *_: "", sentences_with_confidence=lambda parts: parts,
                 strip_uncertain_spans=lambda sentence: sentence,
                 attach_citations=lambda sentence, context: sentence,
                 merge=lambda *parts: [], finish_without_lookahead=finish)

    async def scenario() -> list[str]:
        return [s async for s in flare["answer_with_lookahead"]("q")]

    assert run(scenario()) == ["a", "b"]
    assert searched == ["q", "unsure"]


# --- Chapter 7 ---------------------------------------------------------------

class Conn:
    def __init__(self) -> None:
        self.closed = False

    async def aclose(self) -> None:
        self.closed = True


@pytest.mark.parametrize("error", [ConnectionError, asyncio.CancelledError])
def test_pool_survives_broken_connections(locale: str, error: type[BaseException]) -> None:
    pool_class = load(locale, 7, "pool")["Pool"]

    async def scenario() -> None:
        made: list[Conn] = []

        async def factory() -> Conn:
            made.append(Conn())
            return made[-1]

        pool = pool_class(factory, size=1)
        for _ in range(3):
            with pytest.raises(error):
                async with asyncio.timeout(0.5), pool.acquire():
                    raise error
        assert all(c.closed for c in made)
        async with asyncio.timeout(0.5), pool.acquire() as conn:
            assert not conn.closed

    run(scenario())


def test_pool_survives_factory_failure(locale: str) -> None:
    pool_class = load(locale, 7, "pool")["Pool"]

    async def scenario() -> None:
        attempts = iter([ConnectionError("refused"), Conn()])

        async def factory() -> Conn:
            outcome = next(attempts)
            if isinstance(outcome, Exception):
                raise outcome
            return outcome

        pool = pool_class(factory, size=1)
        with pytest.raises(ConnectionError):
            async with pool.acquire():
                pass
        async with asyncio.timeout(0.5), pool.acquire() as conn:
            assert isinstance(conn, Conn)

    run(scenario())


# --- Chapter 8 ---------------------------------------------------------------

def test_cancelled_initiator_does_not_cancel_the_others(locale: str) -> None:
    cache_class = load(locale, 8, "async_cache")["SingleFlightCache"]

    async def scenario() -> None:
        cache = cache_class()
        calls: list[int] = []

        async def compute() -> str:
            calls.append(1)
            await asyncio.sleep(0.02)
            return "value"

        first = asyncio.create_task(cache.get("k", compute))
        second = asyncio.create_task(cache.get("k", compute))
        await asyncio.sleep(0.005)
        first.cancel()
        assert await second == "value"
        assert len(calls) == 1

    run(scenario())


# --- Chapter 12 --------------------------------------------------------------

class LineGraph:
    def node(self, node_id: str) -> stubs.Node:
        return stubs.Node(id=node_id, text="", token_cost=40)

    def rank_neighbours(self, node_id: str, limit: int) -> list[tuple[str, float]]:
        return [(str(int(node_id) + 1), 0.9)]


def test_walk_stays_within_the_token_budget(locale: str) -> None:
    walk = load(locale, 12, "traversal")["budgeted_walk"]
    nodes = list(walk(LineGraph(), {"0": 1.0}, depth=10, token_budget=100))
    assert [n.id for n in nodes] == ["0", "1"]


def test_matrix_rank_agrees_with_networkx(locale: str) -> None:
    import networkx as nx
    from scipy.sparse import csr_matrix

    rank = load(locale, 12, "ppr_matrix")["personalized_rank"]
    graph = nx.gnp_random_graph(30, 0.15, seed=4, directed=True)
    graph.add_edges_from((n, (n + 1) % 30) for n in list(graph))     # no dangling nodes
    adjacency = csr_matrix(nx.to_numpy_array(graph, dtype=np.int64))
    seeds = np.zeros(30)
    seeds[0] = 1.0
    expected = nx.pagerank(graph, alpha=0.85, personalization={0: 1.0}, tol=1e-10)
    np.testing.assert_allclose(rank(adjacency, seeds), [expected[n] for n in graph], atol=1e-5)


# --- Chapter 13 --------------------------------------------------------------

def spend(budget: Any, steps: int = 0, tokens: int = 0) -> Any:
    from dataclasses import replace
    return replace(budget, spent_steps=budget.spent_steps + steps,
                   spent_tokens=budget.spent_tokens + tokens)


def test_machine_answers_the_original_question(locale: str) -> None:
    states = load(locale, 13, "states")
    asked: list[str] = []
    searched: list[str] = []
    verdicts = iter([stubs.Groundedness(ok=False, probe="narrower"), stubs.Groundedness(ok=True)])

    async def route(question: str) -> str:
        return "multi"

    async def search(text: str) -> list[Any]:
        searched.append(text)
        return []

    async def generate(question: str, context: Any) -> tuple[str, int]:
        asked.append(question)
        return "draft", 3

    async def grounded(draft: str, context: Any) -> stubs.Groundedness:
        return next(verdicts)

    services = {"route": route, "search": search, "generate": generate, "grounded": grounded}
    machine = load(locale, 13, "machine", **(states | services | {"spend": spend}))

    async def scenario() -> Any:
        state, budget = states["Classify"](question="original"), states["Budget"]()
        while not isinstance(state, states["Answer"]):
            state, budget = await machine["step"](state, budget)
        return state

    assert run(scenario()) == states["Answer"](text="draft")
    assert searched == ["original", "narrower"]
    assert asked == ["original", "original"]


def test_checkpoint_round_trip(locale: str) -> None:
    states = load(locale, 13, "states")
    checkpoint = load(locale, 13, "checkpoint", **states)
    hit = stubs.Scored(stubs.Chunk("c1", "d1", "text"), 0.5, "dense")
    state = states["Critique"](question="q", draft="d", context=(hit,))
    budget = states["Budget"](spent_steps=2)
    restored = checkpoint["load"](checkpoint["dump"](state, budget))
    assert restored == (state, budget)
    assert restored[0].context[0].chunk.id == "c1"


def test_the_books_own_machine_tests_pass(locale: str, monkeypatch: pytest.MonkeyPatch) -> None:
    states = load(locale, 13, "states")
    machine = load(locale, 13, "machine", **(states | {"spend": spend}))
    plain = types.SimpleNamespace(fixture=lambda f: f, MonkeyPatch=pytest.MonkeyPatch,
                                  mark=types.SimpleNamespace(asyncio=lambda f: f))
    monkeypatch.setitem(sys.modules, "pytest", plain)      # the decorators become no-ops
    tests = load(locale, 13, "test_machine", **(states | {"step": machine["step"]}))
    tests["fake_services"](monkeypatch)
    run(tests["test_exhausted_budget_gives_partial_answer"]())
    run(tests["test_no_state_is_terminal_except_answer"](None))


# --- Chapter 14 --------------------------------------------------------------

def test_partial_scores_emit_every_element(locale: str) -> None:
    partial = load(locale, 14, "partial")["partial_scores"]
    items = [{"draft_index": i, "problem": "a \"b\" [", "supported": True, "score": 0.5}
             for i in range(3)]
    document = json.dumps({"scores": items, "chosen": 1})

    async def parts() -> AsyncIterator[str]:
        for i in range(0, len(document), 7):
            yield document[i:i + 7]

    async def scenario() -> list[int]:
        return [score.draft_index async for score in partial(parts())]

    assert run(scenario()) == [0, 1, 2]


# --- Chapter 15 --------------------------------------------------------------

def test_degraded_search_uses_the_healthy_sources(locale: str) -> None:
    async def fan_out(sources: dict[str, str], question: str, k: int) -> list[list[str]]:
        if "graph" in sources:
            raise ExceptionGroup("sources", [stubs.SourceError("graph", OSError())])
        return [[name] for name in sources]

    async def rerank(question: str, hits: list[str]) -> list[str]:
        raise stubs.RerankerUnavailable

    async def compose(question: str, hits: list[str], degraded: list[str]) -> Any:
        return hits, degraded

    handle = load(locale, 15, "degrade", fan_out=fan_out, rerank=rerank, compose=compose,
                  fuse=lambda rankings: [hit for ranking in rankings for hit in ranking],
                  sources={"dense": "", "graph": "", "lexical": ""})["handle"]
    assert run(handle("q")) == (["dense", "lexical"], ["graph", "reranker"])


def test_closing_tag_cannot_be_forged(locale: str) -> None:
    render = load(locale, 15, "fencing")["render_context"]
    tag = "</source>" if locale == "en" else "</источник>"
    nested = tag[:5] + tag + tag[5:]
    for text in (tag, nested, "plain"):
        assert render([stubs.Chunk("c1", "d1", text)]).count(tag) == 1


def test_calculator_accepts_only_bounded_arithmetic(locale: str) -> None:
    safe_number = load(locale, 15, "fencing")["safe_number"]
    assert safe_number("-(2 + 3) * 4 / 8") == -2.5
    for expression in ("9 ** 9 ** 2", "'a' * 3", "True + 1", "__import__('os')", "(1).real"):
        with pytest.raises(ValueError):
            safe_number(expression)
