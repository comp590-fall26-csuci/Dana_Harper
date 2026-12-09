"""Provider interface for nutrition lookups.

Mirrors `parser_services`, which abstracts over brute/nlp/openai strategies.
We ship one provider (USDA FoodData Central) but keep the seam so a second
source could be added without touching the calculator.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass
class NutritionCandidate:
    """One possible match for an ingredient, with its per-100g nutrients."""

    source_id: str
    """Identifier within the provider, e.g. a USDA fdcId."""

    description: str
    data_type: str | None = None
    score: float = 0.0
    """Similarity to the parsed food name, 0-100."""

    per_100g: dict[str, float] = field(default_factory=dict)
    portions: list[dict] = field(default_factory=list)
    """Provider-supplied household measures, used to resolve volume units."""


class NutritionProvider(ABC):
    @abstractmethod
    async def find_candidates(self, food_name: str, limit: int = 5) -> list[NutritionCandidate]:
        """Ranked matches for a food name, best first."""

    @abstractmethod
    async def fetch_candidate(self, source_id: str) -> NutritionCandidate | None:
        """Full detail for one match, including household portions."""
