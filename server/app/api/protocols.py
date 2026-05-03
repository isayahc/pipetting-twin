from uuid import UUID

from fastapi import APIRouter, HTTPException, Query

from app.db import queries
from app.db.session import session_scope
from app.search.embeddings import create_search_embedding


router = APIRouter(prefix="/api/protocols", tags=["protocols"])


@router.get("/search")
async def search_protocols(
    q: str = Query(..., min_length=1),
    limit: int = Query(5, ge=1, le=50),
) -> dict:
    embedding = await create_search_embedding(q)
    async with session_scope() as session:
        rows = await queries.search_latest_protocol_versions(session, embedding, limit)
        results = [
            {
                "protocolId": str(row.protocol_id),
                "versionId": str(row.id),
                "versionNumber": row.version_number,
                "prompt": row.prompt,
                "protocol": row.payload,
            }
            for row in rows
        ]
    return {"query": q, "results": results}


@router.get("/{protocol_id}")
async def get_protocol(protocol_id: UUID) -> dict:
    async with session_scope() as session:
        latest = await queries.get_latest_protocol_version(session, str(protocol_id))
    if latest is None:
        raise HTTPException(status_code=404, detail="Protocol not found")
    return {
        "protocolId": str(latest.protocol_id),
        "versionId": str(latest.id),
        "versionNumber": latest.version_number,
        "prompt": latest.prompt,
        "protocol": latest.payload,
    }
