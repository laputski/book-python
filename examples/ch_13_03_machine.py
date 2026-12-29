# Extracted from the book automatically. Lines above the mark are not part of the listing.
from stubs import Answer, Budget, Classify, Critique, Generate, Retrieve, State, generate, grounded, route, search, spend  # noqa: F401
# --- the listing ---
from typing import assert_never

async def step(state: State, budget: Budget) -> tuple[State, Budget]:
    match state:
        case Classify(question=q):
            match await route(q):
                case "simple":
                    return Generate(question=q, single_pass=True), budget
                case "single":
                    return Retrieve(question=q, query=q, single_pass=True), budget
                case "multi":
                    return Retrieve(question=q, query=q), budget
                case other:
                    raise ValueError(f"неизвестный класс вопроса {other!r}")

        case Retrieve(question=q, query=text, context=ctx, single_pass=once):
            found = await search(text)
            ready = Generate(question=q, context=ctx + tuple(found), single_pass=once)
            return ready, spend(budget, steps=1)

        case Generate(question=q, context=ctx, single_pass=once):
            draft, tokens = await generate(q, ctx)
            budget = spend(budget, tokens=tokens)
            if once:
                return Answer(text=draft), budget
            return Critique(question=q, draft=draft, context=ctx), budget

        case Critique(draft=d) if budget.exhausted:
            return Answer(text=d, partial=True), budget

        case Critique(question=q, draft=d, context=ctx):
            verdict = await grounded(d, ctx)
            if verdict.ok:
                return Answer(text=d), budget
            return Retrieve(question=q, query=verdict.probe, context=ctx), budget

        case Answer():
            return state, budget

        case _:
            assert_never(state)
