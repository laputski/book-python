# Extracted from the book automatically. Lines above the mark are not part of the listing.
from stubs import Answer, Budget, Chunk, Classify, Critique, Generate, Retrieve, Scored, State  # noqa: F401
# --- the listing ---
import json
from dataclasses import asdict
from typing import Any

STATES: dict[str, type[State]] = {
    "classify": Classify, "retrieve": Retrieve, "generate": Generate,
    "critique": Critique, "answer": Answer,
}

def dump(state: State, budget: Budget) -> str:
    return json.dumps({"state": asdict(state), "budget": asdict(budget)},
                      ensure_ascii=False)

def restore_hit(item: dict[str, Any]) -> Scored:
    chunk = Chunk(**item.pop("chunk"))
    return Scored(chunk=chunk, **item)

def load(raw: str) -> tuple[State, Budget]:
    data = json.loads(raw)
    payload = data["state"]
    if "context" in payload:
        payload["context"] = tuple(map(restore_hit, payload["context"]))
    cls = STATES[payload["kind"]]           # the discriminator picks the class
    return cls(**payload), Budget(**data["budget"])
