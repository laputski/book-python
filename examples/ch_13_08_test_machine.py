# Extracted from the book automatically. Lines above the mark are not part of the listing.
from stubs import Answer, Budget, Classify, Critique, Generate, Groundedness, Retrieve, step  # noqa: F401
# --- the listing ---
from unittest.mock import AsyncMock

import pytest

@pytest.fixture
def fake_services(monkeypatch: pytest.MonkeyPatch) -> None:
    replies = {"route": "multi", "search": [], "generate": ("черновик", 3),
               "grounded": Groundedness(ok=True)}
    for name, reply in replies.items():
        monkeypatch.setattr(f"machine.{name}", AsyncMock(return_value=reply))

@pytest.mark.asyncio
async def test_exhausted_budget_gives_partial_answer() -> None:
    state = Critique(question="вопрос", draft="черновик", context=())

    nxt, _ = await step(state, Budget(steps=4, spent_steps=4))

    assert nxt == Answer(text="черновик", partial=True)

@pytest.mark.asyncio
async def test_no_state_is_terminal_except_answer(fake_services: None) -> None:
    """Из любого состояния, кроме конечного, есть переход."""
    states = (Classify(question="вопрос"), Retrieve(question="вопрос", query="вопрос"),
              Generate(question="вопрос"),
              Critique(question="вопрос", draft="черновик", context=()))
    for state in states:
        nxt, _ = await step(state, Budget())
        assert nxt != state, f"состояние {state.kind} не продвигается"
