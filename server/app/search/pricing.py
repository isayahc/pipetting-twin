import re

from pydantic import BaseModel

from app.core.config import settings


PRICE_REGEX = re.compile(
    r"(?:USD|US\$|\$|€|£)\s?\d{1,3}(?:,\d{3})*(?:\.\d{1,2})?"
    r"|\d{1,3}(?:,\d{3})*(?:\.\d{1,2})?\s?(?:USD|EUR|GBP)",
    re.IGNORECASE,
)


class SupplyPriceHit(BaseModel):
    item: str
    supplier: str
    estimate: str
    source_url: str


def extract_price_snippet(text: str) -> str | None:
    if not text:
        return None
    match = PRICE_REGEX.search(text)
    return match.group(0) if match else None


async def search_supply_pricing(supplies: list[str]) -> list[SupplyPriceHit]:
    if not settings.TAVILY_API_KEY:
        return []
    # TODO: implement real pricing search via Tavily.
    return []
