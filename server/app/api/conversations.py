from uuid import UUID

from fastapi import APIRouter, HTTPException, Query

from app.db import queries
from app.db.session import session_scope


router = APIRouter(prefix="/api/conversations", tags=["conversations"])


@router.get("")
async def list_conversations(limit: int = Query(50, ge=1, le=200)) -> dict:
    async with session_scope() as session:
        rows = await queries.list_conversations(session, limit)
        return {
            "conversations": [
                {
                    "id": str(row.id),
                    "protocolId": str(row.protocol_id) if row.protocol_id else None,
                    "createdAt": row.created_at.isoformat() if row.created_at else None,
                    "updatedAt": row.updated_at.isoformat() if row.updated_at else None,
                }
                for row in rows
            ]
        }


@router.get("/{conversation_id}")
async def get_conversation(conversation_id: UUID) -> dict:
    async with session_scope() as session:
        convo = await queries.get_conversation(session, str(conversation_id))
        if convo is None:
            raise HTTPException(status_code=404, detail="Conversation not found")
        snapshot = await queries.get_latest_conversation_snapshot(
            session, str(conversation_id)
        )
        return {
            "id": str(convo.id),
            "protocolId": str(convo.protocol_id) if convo.protocol_id else None,
            "createdAt": convo.created_at.isoformat() if convo.created_at else None,
            "updatedAt": convo.updated_at.isoformat() if convo.updated_at else None,
            "messages": snapshot.messages if snapshot else [],
            "protocolVersionId": str(snapshot.protocol_version_id)
                if (snapshot and snapshot.protocol_version_id) else None,
        }
