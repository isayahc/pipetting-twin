"""Evidence-backed protocol generation for the pipetting twin."""

from __future__ import annotations

import os
from typing import Annotated, Literal
from urllib.parse import urlparse

import httpx
from autogen.beta import Agent, tool
from autogen.beta.config import OpenAIConfig
from pydantic import BaseModel, Field

from .agents import Predictions, Protocol, TransferStep
from .telemetry import agent_telemetry


PROTOCOL_DOMAINS = (
    "protocols.io",
    "bio-protocol.org",
    "nature.com",
    "jove.com",
    "openwetware.org",
)

WELL_IDS = (
    "A1", "A2", "A3", "A4", "A5", "A6",
    "B1", "B2", "B3", "B4", "B5", "B6",
)

PALETTE = (
    "#67b7dc",
    "#e57a44",
    "#7cdd8c",
    "#b4b4b4",
    "#c28aff",
    "#ff8ac4",
    "#6ad9d2",
    "#ffb347",
    "#8ad0ff",
    "#f4d35e",
    "#e5e5e5",
    "#8af5b2",
)


class ProtocolSearchResult(BaseModel):
    title: str
    url: str
    snippet: str
    source_type: str


class ProtocolSearchResponse(BaseModel):
    query: str
    answer: str | None
    results: list[ProtocolSearchResult]


class ProtocolCost(BaseModel):
    estimate: str
    currency: str
    notes: str
    line_items: list[str] = Field(default_factory=list)


class ProtocolTimeline(BaseModel):
    duration: str
    prep_time: str
    run_time: str


class ScientificProtocol(BaseModel):
    title: str
    abstract: str
    equipment: list[str]
    materials_reagents: list[str]
    cost: ProtocolCost
    timeline: ProtocolTimeline
    waste_byproducts: list[str]
    safety_considerations: list[str]
    procedure: list[str]
    references: list[str]


class DeckWell(BaseModel):
    well_id: Annotated[str, Field(description="One of A1-A6 or B1-B6")]
    sample: Annotated[str, Field(description="Material, reagent, buffer, control, or blank in the well")]
    color_hex: Annotated[str, Field(pattern=r"^#[0-9A-Fa-f]{6}$")]
    volume_ul: Annotated[float, Field(ge=0, le=260)]
    concentration_mg_ml: Annotated[float, Field(ge=0)]
    role: Literal["source", "destination", "control", "blank", "waste", "reserve"]


class ResearchedProtocolPlan(BaseModel):
    scientific_protocol: ScientificProtocol
    deck: Annotated[list[DeckWell], Field(min_length=12, max_length=12)]
    robot_protocol: Protocol
    predictions: Predictions
    evidence: list[ProtocolSearchResult]
    limitations: list[str]


def is_allowed_protocol_url(url: str) -> bool:
    parsed = urlparse(url)
    hostname = parsed.hostname or ""
    hostname = hostname.removeprefix("www.")

    if hostname == "nature.com" or hostname.endswith(".nature.com"):
        return parsed.path.startswith("/nprot")

    return any(hostname == domain or hostname.endswith(f".{domain}") for domain in PROTOCOL_DOMAINS)


def get_source_type(url: str) -> str:
    hostname = (urlparse(url).hostname or "").removeprefix("www.")
    if hostname == "protocols.io" or hostname.endswith(".protocols.io"):
        return "protocols.io"
    if hostname == "bio-protocol.org" or hostname.endswith(".bio-protocol.org"):
        return "bio-protocol"
    if hostname == "jove.com" or hostname.endswith(".jove.com"):
        return "jove"
    if hostname == "openwetware.org" or hostname.endswith(".openwetware.org"):
        return "openwetware"
    if hostname == "nature.com" or hostname.endswith(".nature.com"):
        return "nature-protocols" if "/nprot" in url else "nature"
    return hostname


def build_protocol_query(query: str) -> str:
    return (
        f"{query} (protocol OR methods OR procedure OR workflow) "
        "site:protocols.io OR site:bio-protocol.org OR site:nature.com/nprot "
        "OR site:jove.com OR site:openwetware.org"
    )


@tool
def search_protocol_sources(
    query: Annotated[str, Field(description="Protocol, assay, or workflow to search for.")],
    max_results: Annotated[int, Field(ge=1, le=10)] = 5,
) -> dict:
    """Search approved scientific protocol repositories and return evidence snippets.

    Approved sources are protocols.io, bio-protocol.org, Nature Protocols,
    JoVE, and OpenWetWare. Use this before generating a real protocol.
    """
    api_key = os.getenv("TAVILY_API_KEY")
    clean_query = query.strip()
    if not api_key:
        return ProtocolSearchResponse(
            query=clean_query,
            answer="Tavily search is unavailable because TAVILY_API_KEY is not configured.",
            results=[],
        ).model_dump()

    response = httpx.post(
        "https://api.tavily.com/search",
        json={
            "api_key": api_key,
            "query": build_protocol_query(clean_query),
            "topic": "general",
            "max_results": max_results,
            "search_depth": "advanced",
            "include_answer": True,
            "include_domains": list(PROTOCOL_DOMAINS),
        },
        timeout=30.0,
    )
    response.raise_for_status()
    payload = response.json()
    results = []
    for result in payload.get("results", []):
        url = str(result.get("url", ""))
        if not url:
            continue
        try:
            allowed = is_allowed_protocol_url(url)
        except Exception:
            allowed = False
        if not allowed:
            continue
        results.append(
            ProtocolSearchResult(
                title=str(result.get("title", "")),
                url=url,
                snippet=str(result.get("content", "")),
                source_type=get_source_type(url),
            )
        )

    return ProtocolSearchResponse(
        query=clean_query,
        answer=payload.get("answer"),
        results=results[:max_results],
    ).model_dump()


_PROMPT = """\
You are an evidence-backed lab automation protocol designer for a 12-well
pipetting robot digital twin.

Always call search_protocol_sources first. Use retrieved protocol evidence as
the primary source for protocol content. If search is unavailable or sparse,
say so in limitations and keep the plan conservative.

Create a ResearchedProtocolPlan with:
1. scientific_protocol: a concise real lab protocol grounded in the evidence.
2. deck: exactly 12 wells, one for each A1-A6 and B1-B6. Do not use dummy names
   like Sample A or Unknown. Use actual buffers, enzymes, substrates, standards,
   blanks, controls, washes, or reserves implied by the protocol. Volumes must
   be 0-260 uL. Pick visually distinct color_hex values.
3. robot_protocol: executable transfer steps using only the 12 well IDs.
   Keep transfer volumes realistic and <= available source volume. The protocol
   should demonstrate the protocol's core liquid-handling operation in the twin.
4. predictions: per-well outcomes after the robot protocol. Use mass-balance
   where possible and describe expected chemistry cautiously.
5. evidence: include the actual search results used.
6. limitations: name gaps, assumptions, and safety caveats.

The simulator is educational and not a substitute for a validated wet-lab SOP.
"""


def build_researched_protocol_agent(
    model: str = "gpt-4o-mini",
    api_key: str | None = None,
) -> Agent:
    config_kwargs: dict = {"model": model}
    if api_key:
        config_kwargs["api_key"] = api_key

    return Agent(
        "researched-protocol-agent",
        prompt=_PROMPT,
        config=OpenAIConfig(**config_kwargs),
        response_schema=ResearchedProtocolPlan,
        tools=[search_protocol_sources],
        middleware=agent_telemetry("researched-protocol-agent", model),
    )


def normalize_deck(deck: list[DeckWell]) -> list[DeckWell]:
    by_id = {well.well_id.upper(): well for well in deck}
    normalized = []
    for index, well_id in enumerate(WELL_IDS):
        well = by_id.get(well_id)
        if well is None:
            well = DeckWell(
                well_id=well_id,
                sample="Empty",
                color_hex="#e5e5e5",
                volume_ul=0,
                concentration_mg_ml=0,
                role="reserve",
            )
        normalized.append(
            DeckWell(
                well_id=well_id,
                sample=well.sample,
                color_hex=well.color_hex or PALETTE[index],
                volume_ul=min(max(well.volume_ul, 0), 260),
                concentration_mg_ml=max(well.concentration_mg_ml, 0),
                role=well.role,
            )
        )
    return normalized

