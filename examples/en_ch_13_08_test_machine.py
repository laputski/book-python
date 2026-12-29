# Extracted from the book automatically. Lines above the mark are not part of the listing.
from stubs import Answer, Budget, Classify, Critique, Generate, Groundedness, Retrieve, step  # noqa: F401
# --- the listing ---
from unittest.mock import AsyncMock

import pytest

@pytest.fixture
def fake_services(monkeypatch: pytest.MonkeyPatch) -> None:
    replies = {"route": "multi", "search": [], "generate": ("draft", 3),
               "grounded": Groundedness(ok=True)}
    for name, reply in replies.items():
        monkeypatch.setattr(f"machine.{name}", AsyncMock(return_value=reply))

@pytest.mark.asyncio
async def test_exhausted_budget_gives_partial_answer() -> None:
    state = Critique(question="question", draft="draft", context=())

    nxt, _ = await step(state, Budget(steps=4, spent_steps=4))

    assert nxt == Answer(text="draft", partial=True)

@pytest.mark.asyncio
async def test_no_state_is_terminal_except_answer(fake_services: None) -> None:
    """Every state but the final one has a transition."""
    states = (Classify(question="question"), Retrieve(question="question", query="question"),
              Generate(question="question"),
              Critique(question="question", draft="draft", context=()))
    for state in states:
        nxt, _ = await step(state, Budget())
        assert nxt != state, f"state {state.kind} makes no progress"
