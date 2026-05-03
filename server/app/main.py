from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import chat, conversations, protocols
from app.core.logging import configure_logging, get_logger
from app.jobs.lifecycle import recover_stale_jobs


configure_logging()
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        await recover_stale_jobs()
    except Exception:
        logger.exception("Failed to recover stale jobs at startup")
    yield


app = FastAPI(title="Pipetting Twin API", lifespan=lifespan)

app.include_router(chat.router)
app.include_router(protocols.router)
app.include_router(conversations.router)


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}
