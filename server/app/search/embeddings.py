"""Local embeddings via sentence-transformers (768 dims, no API key)."""
from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from app.core.config import settings
from app.protocols.models import Protocol

if TYPE_CHECKING:
    from sentence_transformers import SentenceTransformer


_model: "SentenceTransformer | None" = None


def _get_model() -> "SentenceTransformer":
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer
        _model = SentenceTransformer(settings.LOCAL_EMBEDDING_MODEL)
    return _model


def _embed_sync(text: str) -> list[float]:
    model = _get_model()
    vector = model.encode(text, normalize_embeddings=True)
    return [float(x) for x in vector.tolist()]


async def create_protocol_embedding(protocol: Protocol) -> list[float]:
    text = "\n".join([
        f"Title: {protocol.title}",
        f"Abstract: {protocol.abstract}",
        f"Equipment: {', '.join(protocol.equipment)}",
        f"Materials and reagents: {', '.join(protocol.materials_reagents)}",
        f"Procedure: {' '.join(protocol.procedure)}",
        f"Safety considerations: {' '.join(protocol.safety_considerations)}",
        f"Waste and byproducts: {' '.join(protocol.waste_byproducts)}",
        f"References: {' '.join(protocol.references)}",
    ])
    return await asyncio.to_thread(_embed_sync, text)


async def create_search_embedding(query: str) -> list[float]:
    return await asyncio.to_thread(_embed_sync, query)
