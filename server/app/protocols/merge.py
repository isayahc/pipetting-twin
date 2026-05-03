from .models import Protocol


PROTOCOL_COMPONENTS = [
    "title", "abstract", "equipment", "materialsReagents", "cost",
    "timeline", "energyCost", "waterCost", "wasteByproducts",
    "safetyConsiderations", "procedure", "references",
]

# Map camelCase component name -> python snake_case attribute name
COMPONENT_ATTR = {
    "title": "title",
    "abstract": "abstract",
    "equipment": "equipment",
    "materialsReagents": "materials_reagents",
    "cost": "cost",
    "timeline": "timeline",
    "energyCost": "energy_cost",
    "waterCost": "water_cost",
    "wasteByproducts": "waste_byproducts",
    "safetyConsiderations": "safety_considerations",
    "procedure": "procedure",
    "references": "references",
}

COMPONENT_MATCHERS = {
    "title": ["title", "rename"],
    "abstract": ["abstract", "summary"],
    "equipment": ["equipment", "instruments", "apparatus"],
    "materialsReagents": ["materials", "reagents", "supplies", "consumables"],
    "cost": ["cost", "price", "pricing", "budget", "line items"],
    "timeline": ["timeline", "duration", "prep time", "run time"],
    "energyCost": ["energy cost", "energy", "power"],
    "waterCost": ["water cost", "water", "water usage"],
    "wasteByproducts": ["waste", "byproducts", "by-products", "disposal"],
    "safetyConsiderations": ["safety", "hazards"],
    "procedure": ["procedure", "steps", "method", "protocol steps"],
    "references": ["references", "citations", "sources"],
}


def detect_requested_components(prompt: str) -> list[str]:
    normalized = prompt.lower()
    matched: list[str] = []
    for component, phrases in COMPONENT_MATCHERS.items():
        if any(phrase in normalized for phrase in phrases):
            matched.append(component)
    return matched


def merge_protocol_update(
    base: Protocol,
    updated: Protocol,
    requested_components: list[str],
) -> Protocol:
    if not requested_components:
        return updated
    merged = base.model_copy(deep=True)
    for component in requested_components:
        attr = COMPONENT_ATTR.get(component)
        if not attr:
            continue
        setattr(merged, attr, getattr(updated, attr))
    return merged
