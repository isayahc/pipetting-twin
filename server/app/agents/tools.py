"""Tool functions registered on AG2 agents.

These are also callable directly from server code (e.g., the iterate_protocol
flow uses the iteration agent under the hood).
"""
from __future__ import annotations

import json
from typing import Any
from uuid import UUID

from app.db.queries import (
    get_latest_protocol_version,
    save_protocol_version,
    search_latest_protocol_versions,
)
from app.db.session import session_scope
from app.protocols.merge import merge_protocol_update
from app.protocols.models import Protocol, ProtocolIteration
from app.protocols.ordering import order_protocol_output
from app.search.embeddings import (
    create_protocol_embedding,
    create_search_embedding,
)
from app.search.tavily_client import search_protocols as _search_protocols_impl

from .iteration_agent import build_iteration_agent
from .runner import generate_structured


async def search_protocols_tool(
    query: str,
    topic: str | None = None,
    max_results: int = 5,
    time_range: str | None = None,
) -> dict:
    """STUBBED: returns empty results until TAVILY_API_KEY is set."""
    result = await _search_protocols_impl(query, topic, max_results, time_range)
    return result.model_dump()


async def search_saved_protocols_tool(query: str, limit: int = 5) -> list[dict]:
    """Embed the query and run a pgvector cosine search."""
    embedding = await create_search_embedding(query)
    async with session_scope() as session:
        rows = await search_latest_protocol_versions(session, embedding, limit)
        return [
            {
                "protocolId": str(row.protocol_id),
                "versionId": str(row.id),
                "versionNumber": row.version_number,
                "prompt": row.prompt,
                "protocol": row.payload,
            }
            for row in rows
        ]


async def iterate_protocol_tool(
    feedback: str,
    target_components: list[str] | None = None,
    iterations: int = 1,
    refresh_evidence: bool = False,
    base_protocol: Protocol | None = None,
    protocol_id: str | UUID | None = None,
) -> dict:
    """Run the iteration sub-agent against a base protocol.

    The agent base path expects either ``base_protocol`` or a ``protocol_id``
    pointing at a saved protocol. The tool will load the latest version when
    only an id is provided.
    """
    if base_protocol is None:
        if protocol_id is None:
            raise ValueError("iterate_protocol requires base_protocol or protocol_id")
        async with session_scope() as session:
            latest = await get_latest_protocol_version(session, protocol_id)
            if latest is None:
                raise ValueError(f"No saved protocol found for id={protocol_id}")
            base_protocol = Protocol.model_validate(latest.payload)

    iteration_agent = build_iteration_agent()

    user_payload = {
        "feedback": feedback,
        "targetComponents": target_components or [],
        "iterations": iterations,
        "refreshEvidence": refresh_evidence,
        "currentProtocol": base_protocol.model_dump(by_alias=True),
    }
    messages = [{
        "role": "user",
        "content": json.dumps(user_payload),
    }]

    iteration = await generate_structured(iteration_agent, messages, ProtocolIteration)

    merged = merge_protocol_update(
        base_protocol, iteration.protocol, target_components or []
    )

    return {
        "protocol": order_protocol_output(merged),
        "iterationSummary": iteration.iteration_summary,
    }


def register_tools(agent, *, kind: str) -> None:
    """Register callable tools on an AG2 ConversableAgent.

    ``kind`` selects which tool set: "drafter" or "chat".
    """
    if kind == "drafter":
        agent.register_for_llm(
            name="search_protocols",
            description="Search approved external protocol repositories. Currently stubbed.",
        )(search_protocols_tool)
        agent.register_for_llm(
            name="search_saved_protocols",
            description="Search internally saved protocols by semantic similarity.",
        )(search_saved_protocols_tool)
    elif kind == "chat":
        agent.register_for_llm(
            name="search_saved_protocols",
            description="Search internally saved protocols by semantic similarity.",
        )(search_saved_protocols_tool)
        agent.register_for_llm(
            name="iterate_protocol",
            description="Refine the active protocol given user feedback.",
        )(iterate_protocol_tool)
