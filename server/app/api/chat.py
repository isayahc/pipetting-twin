from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, HTTPException, status

from app.jobs import lifecycle
from app.jobs.runner import run_chat_job
from app.protocols.models import ChatRequest


router = APIRouter(prefix="/api/chat", tags=["chat"])


@router.post("", status_code=status.HTTP_202_ACCEPTED)
async def post_chat(request: ChatRequest, background_tasks: BackgroundTasks) -> dict:
    job = await lifecycle.create_job(
        request_payload=request.model_dump(by_alias=True),
        job_type="chat",
    )
    background_tasks.add_task(run_chat_job, job["id"])
    return {"jobId": job["id"]}


@router.get("/jobs/{job_id}")
async def get_chat_job(job_id: UUID) -> dict:
    job = await lifecycle.get_job(str(job_id))
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")

    response: dict = {"jobId": job["id"], "status": job["status"]}
    if job["status"] == "completed":
        response["result"] = job["result_payload"]
    elif job["status"] == "failed":
        response["error"] = job["error"]
    return response
