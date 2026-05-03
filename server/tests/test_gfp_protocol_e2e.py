"""End-to-end test: POST the GFP prompt, poll the job, validate the result.

This test is an integration test that requires:
  - GEMINI_API_KEY set
  - DATABASE_URL set to a Supabase Postgres URL with pgvector + migrations applied

Run with:
    pytest tests/test_gfp_protocol_e2e.py -s
"""
from __future__ import annotations

import asyncio
import os
from uuid import UUID

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import settings
from app.db import queries
from app.db.session import session_scope
from app.main import app
from app.protocols.models import Protocol


GFP_PROMPT = (
    "generate a genetic engineering protocol that can make yeast express "
    "Green Fluorescent Protein (GFP), including the role of plasmids, "
    "promoters, and gene expression"
)

REQUIRED_FIELDS = [
    "title", "abstract", "equipment", "materialsReagents", "cost",
    "timeline", "energyCost", "waterCost", "wasteByproducts",
    "safetyConsiderations", "procedure", "references",
]


def _env_ready() -> bool:
    return bool(settings.GEMINI_API_KEY) and bool(settings.DATABASE_URL)


@pytest.mark.skipif(not _env_ready(), reason="GEMINI_API_KEY and DATABASE_URL required")
@pytest.mark.asyncio
async def test_gfp_protocol_end_to_end():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        post = await client.post(
            "/api/chat",
            json={
                "messages": [{"role": "user", "content": GFP_PROMPT}],
            },
        )
        assert post.status_code == 202, post.text
        job_id = post.json()["jobId"]
        UUID(job_id)  # valid UUID

        deadline = 180  # seconds
        elapsed = 0
        interval = 2
        result_payload: dict | None = None
        while elapsed < deadline:
            await asyncio.sleep(interval)
            elapsed += interval
            poll = await client.get(f"/api/chat/jobs/{job_id}")
            assert poll.status_code == 200
            body = poll.json()
            if body["status"] == "completed":
                result_payload = body["result"]
                break
            if body["status"] == "failed":
                pytest.fail(f"Job failed: {body.get('error')}")
        assert result_payload is not None, "Job did not complete in time"

    reply = result_payload["reply"]
    for field in REQUIRED_FIELDS:
        assert field in reply, f"missing field {field}"
        value = reply[field]
        assert value not in (None, "", [], {}), f"empty field {field}"

    # Validates against the Pydantic schema (camelCase aliases).
    Protocol.model_validate(reply)

    conversation_id = result_payload["conversationId"]
    protocol_id = result_payload["protocolId"]
    UUID(conversation_id)
    UUID(protocol_id)
    assert result_payload["versionNumber"] == 1

    async with session_scope() as session:
        latest = await queries.get_latest_protocol_version(session, protocol_id)
        assert latest is not None
        # pgvector returns either a list-like or numpy array; coerce.
        embedding = list(latest.embedding) if latest.embedding is not None else []
        assert len(embedding) == 768
        snapshot = await queries.get_latest_conversation_snapshot(session, conversation_id)
        assert snapshot is not None
        assert snapshot.protocol_version_id is not None
