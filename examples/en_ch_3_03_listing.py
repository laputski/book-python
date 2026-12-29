from pydantic import BaseModel

class Chunk(BaseModel):
    id: str
    doc_id: str
    text: str
    context: str = ""

class Scored(BaseModel):
    chunk: Chunk           # a model inside a model
    score: float
    source: str
