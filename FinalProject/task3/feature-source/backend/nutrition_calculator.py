"""Nutrition calculator endpoints.

Deliberately stateless, like the ingredient parser it sits beside. Neither
endpoint writes to the database: the frontend takes the totals and saves them
through the existing recipe update API, into the `recipe_nutrition` fields
that already exist. That keeps the feature's blast radius to two new routes.

File: mealie/routes/nutrition/nutrition_calculator.py
"""

from fastapi import APIRouter, HTTPException, status

from mealie.routes._base import BaseUserController, controller
from mealie.schema.recipe import RegisteredParser
from mealie.schema.recipe.recipe_nutrition import (
    Nutrition,
    NutritionCalculationOut,
    NutritionCalculationRequest,
    NutritionCandidateOut,
    NutritionCandidatesRequest,
    NutritionMatchOut,
)
from mealie.services.nutrition_services import (
    ConfirmedIngredient,
    get_nutrition_provider,
    resolve_grams,
    sum_nutrition,
)
from mealie.services.parser_services import get_parser

router = APIRouter(prefix="/nutrition")


@controller(router)
class NutritionCalculatorController(BaseUserController):
    @router.post("/candidates", response_model=list[NutritionMatchOut])
    async def find_candidates(self, request: NutritionCandidatesRequest):
        """Parse each ingredient line, then look up matching foods.

        Mealie's parser turns "2 cups flour" into quantity, unit and food; the
        provider searches on the food alone. Doing it in that order is what
        lets us use a database that has no natural-language parsing of its own.
        """
        provider = self._provider()
        parser = get_parser(RegisteredParser.nlp, self.group_id, self.session, self.translator)
        parsed = await parser.parse(request.ingredients)

        results: list[NutritionMatchOut] = []
        for line, item in zip(request.ingredients, parsed, strict=False):
            food_name = item.ingredient.food.name if item.ingredient.food else ""
            unit_name = item.ingredient.unit.name if item.ingredient.unit else None
            quantity = item.ingredient.quantity

            candidates = await provider.find_candidates(food_name, limit=request.limit)

            out: list[NutritionCandidateOut] = []
            for candidate in candidates:
                weight = resolve_grams(quantity, unit_name, candidate.portions)
                out.append(
                    NutritionCandidateOut(
                        source_id=candidate.source_id,
                        description=candidate.description,
                        data_type=candidate.data_type,
                        score=candidate.score,
                        suggested_grams=round(weight.grams, 2),
                        grams_source=weight.source,
                    )
                )

            results.append(
                NutritionMatchOut(
                    reference=line,
                    quantity=quantity,
                    unit=unit_name,
                    food=food_name,
                    candidates=out,
                )
            )

        return results

    @router.post("/calculate", response_model=NutritionCalculationOut)
    async def calculate(self, request: NutritionCalculationRequest):
        """Total the confirmed selections into Mealie's nutrition fields."""
        provider = self._provider()

        confirmed: list[ConfirmedIngredient] = []
        for selection in request.selections:
            candidate = await provider.fetch_candidate(selection.source_id)
            confirmed.append(
                ConfirmedIngredient(
                    reference=selection.reference,
                    grams=selection.grams,
                    per_100g=candidate.per_100g if candidate else {},
                    matched=candidate is not None and selection.grams > 0,
                )
            )

        totals = sum_nutrition(confirmed, servings=request.servings)

        return NutritionCalculationOut(
            nutrition=Nutrition(**totals.as_strings()),
            matched=totals.matched,
            unmatched=totals.unmatched,
            coverage=totals.coverage,
        )

    @staticmethod
    def _provider():
        try:
            return get_nutrition_provider()
        except ValueError as exc:
            # No API key configured. A 501 rather than a 500: the server is
            # working, the operator has not enabled the feature.
            raise HTTPException(
                status_code=status.HTTP_501_NOT_IMPLEMENTED,
                detail="Nutrition lookup is not configured. Set USDA_API_KEY.",
            ) from exc
