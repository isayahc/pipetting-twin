from uuid import UUID

from app.db import queries
from app.db.session import session_scope


async def create_job(request_payload: dict, job_type: str) -> dict:
    async with session_scope() as session:
        job = await queries.create_job(session, request_payload, job_type)
        return {"id": str(job.id), "status": job.status, "type": job.type}


async def update_job_status(
    job_id: UUID | str,
    status: str,
    result_payload: dict | None = None,
    error: str | None = None,
) -> None:
    async with session_scope() as session:
        await queries.update_job_status(session, job_id, status, result_payload, error)


async def recover_stale_jobs() -> None:
    async with session_scope() as session:
        await queries.recover_stale_jobs(session)


async def get_job(job_id: UUID | str) -> dict | None:
    async with session_scope() as session:
        job = await queries.get_job(session, job_id)
        if job is None:
            return None
        return {
            "id": str(job.id),
            "type": job.type,
            "status": job.status,
            "request_payload": job.request_payload,
            "result_payload": job.result_payload,
            "error": job.error,
        }
