from pydantic import BaseModel

from app.core.config import settings


class ProtocolSearchHit(BaseModel):
    title: str
    url: str
    content: str
    score: float | None = None


class ProtocolSearchResult(BaseModel):
    query: str
    answer: str | None = None
    results: list[ProtocolSearchHit] = []


async def search_protocols(
    query: str,
    topic: str | None = None,
    max_results: int = 5,
    time_range: str | None = None,
) -> ProtocolSearchResult:
    if not settings.TAVILY_API_KEY:
        return ProtocolSearchResult(
            query=query,
            answer="Tavily search is not configured. Set TAVILY_API_KEY to enable.",
            results=[],
        )
    # TODO: implement real Tavily search filtered by approved domains.
    return ProtocolSearchResult(query=query, answer=None, results=[])
