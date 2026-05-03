"""Helpers for invoking AG2 agents from async code."""
import asyncio
from typing import Type, TypeVar

from autogen import ConversableAgent
from pydantic import BaseModel

from .parsing import parse_structured_json


T = TypeVar("T", bound=BaseModel)


def _generate_reply_sync(agent: ConversableAgent, messages: list[dict]) -> str:
    reply = agent.generate_reply(messages=messages)
    if isinstance(reply, dict):
        return reply.get("content", "") or ""
    if reply is None:
        return ""
    return str(reply)


async def generate_reply(agent: ConversableAgent, messages: list[dict]) -> str:
    return await asyncio.to_thread(_generate_reply_sync, agent, messages)


async def generate_structured(
    agent: ConversableAgent,
    messages: list[dict],
    model: Type[T],
    retries: int = 1,
) -> T:
    last_error: Exception | None = None
    attempt_messages = list(messages)
    for attempt in range(retries + 1):
        raw = await generate_reply(agent, attempt_messages)
        try:
            return parse_structured_json(raw, model)
        except ValueError as exc:
            last_error = exc
            attempt_messages = list(messages) + [
                {"role": "user", "content": (
                    "Your previous response could not be parsed as valid JSON. "
                    "Return ONLY a valid JSON object matching the schema. "
                    "No markdown fences, no commentary."
                )},
            ]
    assert last_error is not None
    raise last_error
