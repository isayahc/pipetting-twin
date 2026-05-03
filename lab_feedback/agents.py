"""Two-agent pipeline for the pipetting robot.

ProtocolAgent   — given a goal, generates a typed transfer protocol.
PredictionAgent — given plate state + protocol, predicts per-well outcomes.
Coordinator     — runs both (protocol first, then prediction in parallel),
                  then returns a combined PipelineResult the backend executes.
"""

from __future__ import annotations

import os
from typing import Annotated

from autogen.beta import Agent
from autogen.beta.config import OpenAIConfig
from pydantic import BaseModel, Field

from .telemetry import agent_telemetry


# ---------------------------------------------------------------------------
# Shared model config helper
# ---------------------------------------------------------------------------

def _cfg(model: str = "gpt-4o-mini", api_key: str | None = None) -> OpenAIConfig:
    return OpenAIConfig(model=model, api_key=api_key or os.getenv("OPENAI_API_KEY"))


# ---------------------------------------------------------------------------
# Typed schemas
# ---------------------------------------------------------------------------

WELL_IDS = [
    "A1", "A2", "A3", "A4", "A5", "A6",
    "B1", "B2", "B3", "B4", "B5", "B6",
]


class TransferStep(BaseModel):
    step: Annotated[int, Field(description="1-based step number")]
    source_id: Annotated[str, Field(description="Source well ID, e.g. A1")]
    target_id: Annotated[str, Field(description="Target well ID, e.g. B3")]
    volume_ul: Annotated[float, Field(ge=1, le=260, description="Volume to transfer in µL")]
    reason: Annotated[str, Field(description="Why this transfer serves the goal (one sentence)")]


class Protocol(BaseModel):
    goal: Annotated[str, Field(description="The goal this protocol fulfils")]
    steps: Annotated[list[TransferStep], Field(description="Ordered list of transfer steps")]
    notes: Annotated[str, Field(description="Any caveats or assumptions made")]


class WellOutcome(BaseModel):
    well_id: Annotated[str, Field(description="Well ID that changes")]
    predicted_concentration_mg_ml: Annotated[
        float, Field(ge=0, description="Expected concentration after all transfers complete")
    ]
    predicted_color_hex: Annotated[
        str, Field(description="Expected color as #RRGGBB after mixing")
    ]
    reaction_summary: Annotated[
        str, Field(description="Short description of the chemistry (1-2 sentences)")
    ]
    confidence: Annotated[
        str, Field(description="low / medium / high confidence in this prediction")
    ]


class Predictions(BaseModel):
    well_outcomes: Annotated[list[WellOutcome], Field(description="One entry per affected well")]
    overall_assessment: Annotated[
        str, Field(description="High-level summary of what the protocol achieves chemically")
    ]


class PipelineResult(BaseModel):
    protocol: Protocol
    predictions: Predictions


# ---------------------------------------------------------------------------
# Agent factories
# ---------------------------------------------------------------------------

_PROTOCOL_PROMPT = """\
You are a lab automation programmer. You write transfer protocols for a
12-well pipetting robot.

Plate layout (2 rows × 6 cols):
  Row A: A1  A2  A3  A4  A5  A6
  Row B: B1  B2  B3  B4  B5  B6

Max well volume: 260 µL. Transfer between 1–260 µL per step.

Given the current plate state and a goal, output a Protocol — a list of
TransferStep objects that achieves the goal efficiently. Each step must
reference real well IDs from the list above. Do not reference wells outside
this list.
"""

_PREDICTION_PROMPT = """\
You are a lab chemistry expert. Given:
  1. The current well states (sample name, volume, concentration)
  2. A planned transfer protocol (ordered steps)

Predict the outcome for every well that changes. Use mass-balance (C1V1 + C2V2)
for concentrations. For color blending, interpolate between the source colors
weighted by transferred volume. Identify any likely chemical reactions
(e.g. enzyme-substrate complex formation, precipitation, indicator colour
change). Return a Predictions object.
"""

_COORDINATOR_PROMPT = """\
You coordinate a two-agent lab automation pipeline:

1. Call task_protocol_agent with the plate state and goal to get a Protocol.
2. Call task_prediction_agent with the same plate state + the generated Protocol
   to get Predictions for every well that will change.
3. Return a combined JSON with both "protocol" and "predictions" keys.

Always call both agents before responding.
"""


def build_pipeline(
    model: str = "gpt-4o-mini",
    api_key: str | None = None,
) -> Agent:
    """Build and return the coordinator agent.

    Call ``coordinator.ask(prompt)`` with a prompt that includes:
      - The current plate state (JSON or text description)
      - The experiment goal

    Await ``reply.content()`` to get a ``PipelineResult``.
    """
    cfg = _cfg(model, api_key)

    protocol_agent = Agent(
        "protocol-agent",
        prompt=_PROTOCOL_PROMPT,
        config=cfg,
        response_schema=Protocol,
        middleware=agent_telemetry("protocol-agent", model),
    )

    prediction_agent = Agent(
        "prediction-agent",
        prompt=_PREDICTION_PROMPT,
        config=cfg,
        response_schema=Predictions,
        middleware=agent_telemetry("prediction-agent", model),
    )

    coordinator = Agent(
        "coordinator",
        prompt=_COORDINATOR_PROMPT,
        config=cfg,
        response_schema=PipelineResult,
        middleware=agent_telemetry("coordinator", model),
        tools=[
            protocol_agent.as_tool(
                description=(
                    "Generate a typed transfer protocol for the robot. "
                    "Pass the plate state and goal in the objective."
                ),
            ),
            prediction_agent.as_tool(
                description=(
                    "Predict per-well outcomes for a planned protocol. "
                    "Pass the plate state and full protocol JSON in the objective."
                ),
            ),
        ],
    )

    return coordinator
