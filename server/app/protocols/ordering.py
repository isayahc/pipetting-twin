from collections import OrderedDict

from .models import Protocol


PROTOCOL_FIELD_ORDER = [
    "title",
    "abstract",
    "equipment",
    "materialsReagents",
    "cost",
    "timeline",
    "energyCost",
    "waterCost",
    "wasteByproducts",
    "safetyConsiderations",
    "procedure",
    "references",
]


def order_protocol_output(protocol: Protocol) -> dict:
    """Serialize a Protocol to a dict with camelCase keys in canonical order."""
    raw = protocol.model_dump(by_alias=True)
    ordered: OrderedDict[str, object] = OrderedDict()
    for key in PROTOCOL_FIELD_ORDER:
        if key in raw:
            ordered[key] = raw[key]
    for key, value in raw.items():
        if key not in ordered:
            ordered[key] = value
    return dict(ordered)
