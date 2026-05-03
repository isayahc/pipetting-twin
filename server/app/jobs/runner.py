from __future__ import annotations

import json
from uuid import UUID

from app.agents.chat_agent import build_chat_agent
from app.agents.protocol_drafter import build_protocol_drafter
from app.agents.runner import generate_reply, generate_structured
from app.core.logging import get_logger
from app.db import queries
from app.db.session import session_scope
from app.protocols.classify import is_protocol_prompt
from app.protocols.merge import detect_requested_components, merge_protocol_update
from app.protocols.models import ChatRequest, Protocol
from app.protocols.ordering import order_protocol_output
from app.search.embeddings import create_protocol_embedding

from . import lifecycle


logger = get_logger(__name__)


def _last_user_message(request: ChatRequest) -> str:
    for msg in reversed(request.messages):
        if msg.role == "user":
            content = msg.content
            if isinstance(content, dict):
                return content.get("text", "") or json.dumps(content)
            return str(content)
    return ""


def _messages_for_agent(request: ChatRequest) -> list[dict]:
    out: list[dict] = []
    for msg in request.messages:
        content = msg.content
        if isinstance(content, dict):
            content = json.dumps(content)
        out.append({"role": msg.role, "content": content})
    return out


async def _load_base_protocol(protocol_id: str | None) -> tuple[Protocol | None, str | None]:
    if not protocol_id:
        return None, None
    async with session_scope() as session:
        latest = await queries.get_latest_protocol_version(session, protocol_id)
    if latest is None:
        return None, None
    return Protocol.model_validate(latest.payload), str(latest.id)


async def _save_snapshot(
    conversation_id: str | None,
    protocol_id: str | None,
    protocol_version_id: str | None,
    messages: list[dict],
) -> str:
    async with session_scope() as session:
        snap = await queries.save_conversation_snapshot(
            session,
            conversation_id=conversation_id,
            protocol_id=protocol_id,
            protocol_version_id=protocol_version_id,
            messages=messages,
        )
        return str(snap.conversation_id)


async def _save_protocol_version(
    protocol_id: str | None,
    prompt: str,
    payload: dict,
    embedding: list[float],
) -> tuple[str, str, int]:
    async with session_scope() as session:
        version = await queries.save_protocol_version(
            session,
            protocol_id=protocol_id,
            prompt=prompt,
            payload=payload,
            embedding=embedding,
        )
        return str(version.protocol_id), str(version.id), version.version_number


async def _run_protocol_flow(request: ChatRequest, prompt: str) -> dict:
    base_protocol, _ = await _load_base_protocol(request.protocol_id)

    drafter = build_protocol_drafter()
    messages = _messages_for_agent(request)
    drafted = await generate_structured(drafter, messages, Protocol)

    if base_protocol is not None:
        components = detect_requested_components(prompt)
        final_protocol = merge_protocol_update(base_protocol, drafted, components)
    else:
        final_protocol = drafted

    embedding = await create_protocol_embedding(final_protocol)
    payload = order_protocol_output(final_protocol)

    protocol_id, version_id, version_number = await _save_protocol_version(
        protocol_id=request.protocol_id,
        prompt=prompt,
        payload=payload,
        embedding=embedding,
    )

    snapshot_messages = [m.model_dump(by_alias=True) for m in request.messages]
    snapshot_messages.append({"role": "assistant", "content": payload})

    conversation_id = await _save_snapshot(
        conversation_id=request.conversation_id,
        protocol_id=protocol_id,
        protocol_version_id=version_id,
        messages=snapshot_messages,
    )

    return {
        "reply": payload,
        "conversationId": conversation_id,
        "protocolId": protocol_id,
        "versionId": version_id,
        "versionNumber": version_number,
    }


async def _run_chat_flow(request: ChatRequest) -> dict:
    base_protocol, version_id = await _load_base_protocol(request.protocol_id)

    chat = build_chat_agent()
    messages = _messages_for_agent(request)

    if base_protocol is not None:
        messages = [{
            "role": "system",
            "content": "Active protocol context:\n" + json.dumps(
                order_protocol_output(base_protocol)
            ),
        }] + messages

    reply_text = await generate_reply(chat, messages)

    snapshot_messages = [m.model_dump(by_alias=True) for m in request.messages]
    snapshot_messages.append({"role": "assistant", "content": reply_text})

    conversation_id = await _save_snapshot(
        conversation_id=request.conversation_id,
        protocol_id=request.protocol_id,
        protocol_version_id=version_id,
        messages=snapshot_messages,
    )

    result: dict = {
        "reply": reply_text,
        "conversationId": conversation_id,
    }
    if request.protocol_id:
        result["protocolId"] = request.protocol_id
    return result


async def run_chat_job(job_id: UUID | str) -> None:
    try:
        await lifecycle.update_job_status(job_id, "running")
        job = await lifecycle.get_job(job_id)
        if job is None:
            return
        request = ChatRequest.model_validate(job["request_payload"])
        prompt = _last_user_message(request)

        if is_protocol_prompt(prompt):
            result = await _run_protocol_flow(request, prompt)
        else:
            result = await _run_chat_flow(request)

        await lifecycle.update_job_status(job_id, "completed", result_payload=result)
    except Exception as exc:
        logger.exception("run_chat_job failed", extra={"job_id": str(job_id)})
        await lifecycle.update_job_status(job_id, "failed", error=str(exc))
