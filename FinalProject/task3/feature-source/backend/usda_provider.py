"""USDA FoodData Central provider.

Chosen over Edamam and Nutritionix for three reasons that matter to this
project: the data is CC0 public domain so there are no caching or
redistribution terms to honour, the API key is free with a 1,000 requests per
hour ceiling, and the Foundation and SR Legacy data types are the reference
measurements for whole ingredients rather than crowd-sourced branded entries.

What it does not do is parse "2 cups flour" into a quantity and a food. Mealie
already does that in `parser_services`, so composing the two gives us the
whole pipeline without a paid natural-language API.
"""

from __future__ import annotations

import httpx
from rapidfuzz import fuzz

from ._base import NutritionCandidate, NutritionProvider
from .nutrient_map import extract_per_100g

BASE_URL = "https://api.nal.usda.gov/fdc/v1"

# Foundation and SR Legacy are laboratory-analysed reference foods. Branded is
# manufacturer-submitted label data, which is right for packaged goods and
# wrong for "2 cups flour".
PREFERRED_DATA_TYPES = ("Foundation", "SR Legacy")

REQUEST_TIMEOUT = 15.0


class USDAProvider(NutritionProvider):
    def __init__(self, api_key: str, client: httpx.AsyncClient | None = None) -> None:
        if not api_key:
            raise ValueError("A USDA FoodData Central API key is required")
        self.api_key = api_key
        self._client = client

    async def _get(self, path: str, params: dict) -> dict | list:
        params = {**params, "api_key": self.api_key}
        if self._client is not None:
            response = await self._client.get(f"{BASE_URL}{path}", params=params)
            response.raise_for_status()
            return response.json()

        async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT) as client:
            response = await client.get(f"{BASE_URL}{path}", params=params)
            response.raise_for_status()
            return response.json()

    async def find_candidates(self, food_name: str, limit: int = 5) -> list[NutritionCandidate]:
        if not food_name or not food_name.strip():
            return []

        payload = await self._get(
            "/foods/search",
            {
                "query": food_name,
                "dataType": ",".join(PREFERRED_DATA_TYPES),
                "pageSize": max(limit * 2, 10),
            },
        )

        foods = payload.get("foods", []) if isinstance(payload, dict) else []
        candidates: list[NutritionCandidate] = []
        for food in foods:
            candidate = self._to_candidate(food, food_name)
            if candidate is not None:
                candidates.append(candidate)

        # USDA's own relevance ranking is keyword based and puts odd records
        # first for short queries ("butter" surfaces whipped and clarified
        # variants above plain). Re-rank on string similarity to what the
        # recipe actually said, which matches what a cook would pick.
        candidates.sort(key=lambda c: c.score, reverse=True)
        return candidates[:limit]

    async def fetch_candidate(self, source_id: str) -> NutritionCandidate | None:
        payload = await self._get(f"/food/{source_id}", {})
        if not isinstance(payload, dict) or not payload.get("fdcId"):
            return None
        return self._to_candidate(payload, payload.get("description", ""))

    @staticmethod
    def _to_candidate(food: dict, query: str) -> NutritionCandidate | None:
        fdc_id = food.get("fdcId")
        if not fdc_id:
            return None

        description = food.get("description", "") or ""
        return NutritionCandidate(
            source_id=str(fdc_id),
            description=description,
            data_type=food.get("dataType"),
            score=fuzz.token_set_ratio(query.lower(), description.lower()),
            per_100g=extract_per_100g(food.get("foodNutrients", [])),
            portions=food.get("foodPortions", []) or [],
        )
