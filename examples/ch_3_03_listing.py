from pydantic import BaseModel

class Chunk(BaseModel):
    id: str
    doc_id: str
    text: str
    context: str = ""

class Scored(BaseModel):
    chunk: Chunk           # модель внутри модели
    score: float
    source: str
