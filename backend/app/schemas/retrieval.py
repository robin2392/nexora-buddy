from pydantic import BaseModel, Field


class SearchRequest(BaseModel):
    # Only the query and top_k are read. Any role / user id / access fields a client adds are ignored:
    # permissions come exclusively from the authenticated session.
    query: str = Field(min_length=1, max_length=2000)
    top_k: int | None = Field(default=None, ge=1, le=50)


class CitationOut(BaseModel):
    document_id: str
    document_name: str
    page: int | None
    version: str
    department: str
    chunk_index: int


class SearchHit(BaseModel):
    text: str
    score: float = Field(description="Cosine similarity, higher is more relevant")
    distance: float = Field(description="Cosine distance (1 - score)")
    citation: CitationOut


class SearchResponse(BaseModel):
    query: str
    count: int
    results: list[SearchHit]


class DocumentOut(BaseModel):
    document_id: str
    name: str
    file_type: str
    department: str
    version: str
    uploaded_at: str
    chunk_count: int
