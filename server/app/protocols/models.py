from typing import Any

from pydantic import BaseModel, ConfigDict, field_validator
from pydantic.alias_generators import to_camel


class CamelModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
    )


def _to_str(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (int, float)):
        return str(value)
    return str(value)


def _coerce_step(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        for key in ("step", "text", "description", "instruction", "content"):
            if key in value and isinstance(value[key], (str, int, float)):
                return str(value[key])
        # Fallback: numbered "step N: ..." style or join
        parts = []
        for k, v in value.items():
            parts.append(f"{k}: {v}")
        return "; ".join(parts)
    return _to_str(value)


def _coerce_str_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [_coerce_step(item) for item in value]
    return [_to_str(value)]


class ProtocolCostLineItem(CamelModel):
    item: str
    supplier: str
    estimate: str
    source_url: str

    @field_validator("estimate", mode="before")
    @classmethod
    def _coerce_estimate(cls, v: Any) -> str:
        return _to_str(v)


class ProtocolCost(CamelModel):
    estimate: str
    currency: str
    notes: str
    line_items: list[ProtocolCostLineItem] = []

    @field_validator("estimate", mode="before")
    @classmethod
    def _coerce_estimate(cls, v: Any) -> str:
        return _to_str(v)


class ProtocolTimeline(CamelModel):
    duration: str
    prep_time: str
    run_time: str

    @field_validator("duration", "prep_time", "run_time", mode="before")
    @classmethod
    def _coerce_str(cls, v: Any) -> str:
        return _to_str(v)


class ProtocolEnergyCost(CamelModel):
    estimate: float
    units: str
    notes: str

    @field_validator("estimate", mode="before")
    @classmethod
    def _coerce_estimate(cls, v: Any) -> float:
        if isinstance(v, str):
            # Pull first number out of strings like "5 kWh" or "5-10".
            import re
            match = re.search(r"-?\d+(?:\.\d+)?", v)
            if match:
                return float(match.group(0))
            return 0.0
        return float(v) if v is not None else 0.0


class ProtocolWaterCost(CamelModel):
    estimate: float
    units: str
    notes: str

    @field_validator("estimate", mode="before")
    @classmethod
    def _coerce_estimate(cls, v: Any) -> float:
        if isinstance(v, str):
            import re
            match = re.search(r"-?\d+(?:\.\d+)?", v)
            if match:
                return float(match.group(0))
            return 0.0
        return float(v) if v is not None else 0.0


class Protocol(CamelModel):
    title: str
    abstract: str
    equipment: list[str]
    materials_reagents: list[str]
    cost: ProtocolCost
    timeline: ProtocolTimeline
    energy_cost: ProtocolEnergyCost
    water_cost: ProtocolWaterCost
    waste_byproducts: list[str]
    safety_considerations: list[str]
    procedure: list[str]
    references: list[str]

    @field_validator(
        "equipment", "materials_reagents", "waste_byproducts",
        "safety_considerations", "procedure", "references",
        mode="before",
    )
    @classmethod
    def _coerce_list(cls, v: Any) -> list[str]:
        return _coerce_str_list(v)


class ProtocolIteration(CamelModel):
    protocol: Protocol
    iteration_summary: str

    @field_validator("iteration_summary", mode="before")
    @classmethod
    def _coerce_summary(cls, v: Any) -> str:
        return _to_str(v)


class ChatMessage(CamelModel):
    role: str
    content: str | dict


class ChatRequest(CamelModel):
    messages: list[ChatMessage]
    conversation_id: str | None = None
    protocol_id: str | None = None
