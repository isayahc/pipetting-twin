from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from . import models


async def create_job(
    session: AsyncSession,
    request_payload: dict,
    job_type: str,
) -> models.Job:
    job = models.Job(type=job_type, status="pending", request_payload=request_payload)
    session.add(job)
    await session.flush()
    await session.refresh(job)
    return job


async def get_job(session: AsyncSession, job_id: UUID | str) -> models.Job | None:
    result = await session.execute(select(models.Job).where(models.Job.id == job_id))
    return result.scalar_one_or_none()


async def update_job_status(
    session: AsyncSession,
    job_id: UUID | str,
    status: str,
    result_payload: dict | None = None,
    error: str | None = None,
) -> None:
    values: dict[str, Any] = {"status": status}
    now = datetime.now(timezone.utc)
    if status == "running":
        values["started_at"] = now
    if status in ("completed", "failed"):
        values["completed_at"] = now
    if result_payload is not None:
        values["result_payload"] = result_payload
    if error is not None:
        values["error"] = error
    await session.execute(
        update(models.Job).where(models.Job.id == job_id).values(**values)
    )


async def recover_stale_jobs(session: AsyncSession) -> None:
    await session.execute(
        update(models.Job)
        .where(models.Job.status == "running")
        .values(status="failed", error="Server restarted", completed_at=datetime.now(timezone.utc))
    )


async def get_conversation(
    session: AsyncSession, conversation_id: UUID | str
) -> models.Conversation | None:
    result = await session.execute(
        select(models.Conversation).where(models.Conversation.id == conversation_id)
    )
    return result.scalar_one_or_none()


async def get_latest_conversation_snapshot(
    session: AsyncSession, conversation_id: UUID | str
) -> models.ConversationSnapshot | None:
    result = await session.execute(
        select(models.ConversationSnapshot)
        .where(models.ConversationSnapshot.conversation_id == conversation_id)
        .order_by(models.ConversationSnapshot.created_at.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()


async def list_conversations(
    session: AsyncSession, limit: int = 50
) -> list[models.Conversation]:
    result = await session.execute(
        select(models.Conversation)
        .order_by(models.Conversation.updated_at.desc())
        .limit(limit)
    )
    return list(result.scalars().all())


async def save_conversation_snapshot(
    session: AsyncSession,
    conversation_id: UUID | str | None,
    protocol_id: UUID | str | None,
    protocol_version_id: UUID | str | None,
    messages: list[dict],
) -> models.ConversationSnapshot:
    if conversation_id is None:
        convo = models.Conversation(protocol_id=protocol_id)
        session.add(convo)
        await session.flush()
        await session.refresh(convo)
        conversation_id = convo.id
    else:
        await session.execute(
            update(models.Conversation)
            .where(models.Conversation.id == conversation_id)
            .values(updated_at=datetime.now(timezone.utc), protocol_id=protocol_id)
        )

    snapshot = models.ConversationSnapshot(
        conversation_id=conversation_id,
        protocol_id=protocol_id,
        protocol_version_id=protocol_version_id,
        messages=messages,
    )
    session.add(snapshot)
    await session.flush()
    await session.refresh(snapshot)
    return snapshot


async def get_latest_protocol_version(
    session: AsyncSession, protocol_id: UUID | str
) -> models.ProtocolVersion | None:
    result = await session.execute(
        select(models.ProtocolVersion)
        .where(models.ProtocolVersion.protocol_id == protocol_id)
        .order_by(models.ProtocolVersion.version_number.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()


async def save_protocol_version(
    session: AsyncSession,
    protocol_id: UUID | str | None,
    prompt: str,
    payload: dict,
    embedding: list[float],
) -> models.ProtocolVersion:
    if protocol_id is None:
        protocol = models.Protocol()
        session.add(protocol)
        await session.flush()
        await session.refresh(protocol)
        protocol_id = protocol.id
        next_version = 1
    else:
        latest = await get_latest_protocol_version(session, protocol_id)
        next_version = (latest.version_number + 1) if latest else 1

    version = models.ProtocolVersion(
        protocol_id=protocol_id,
        version_number=next_version,
        prompt=prompt,
        payload=payload,
        embedding=embedding,
    )
    session.add(version)
    await session.flush()
    await session.refresh(version)
    return version


async def search_latest_protocol_versions(
    session: AsyncSession, embedding: list[float], limit: int = 5
) -> list[models.ProtocolVersion]:
    """Cosine-distance similarity search over protocol_versions.embedding."""
    stmt = (
        select(models.ProtocolVersion)
        .order_by(models.ProtocolVersion.embedding.cosine_distance(embedding))
        .limit(limit)
    )
    result = await session.execute(stmt)
    return list(result.scalars().all())
