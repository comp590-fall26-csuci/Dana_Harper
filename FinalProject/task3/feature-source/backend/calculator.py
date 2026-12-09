"""Sum confirmed per-ingredient nutrition into a recipe total.

Deliberately honest about coverage: a recipe where two ingredients could not
be matched reports totals for the nine that were, and says so. Silently
treating an unmatched ingredient as zero would understate the recipe, which is
worse than admitting the gap.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .nutrient_map import NUTRITION_FIELDS, scale_to_grams

# Calories to the nearest whole number; grams and milligrams to one decimal.
# More precision than that is false confidence given the inputs.
FIELD_PRECISION: dict[str, int] = dict.fromkeys(NUTRITION_FIELDS, 1)
FIELD_PRECISION["calories"] = 0


@dataclass
class ConfirmedIngredient:
    """One ingredient the user has accepted a match and a weight for."""

    reference: str
    """The ingredient as written, for reporting."""

    grams: float
    per_100g: dict[str, float]
    matched: bool = True


@dataclass
class NutritionTotals:
    values: dict[str, float] = field(default_factory=dict)
    matched: list[str] = field(default_factory=list)
    unmatched: list[str] = field(default_factory=list)
    servings: float = 1.0

    @property
    def coverage(self) -> str:
        total = len(self.matched) + len(self.unmatched)
        if not total:
            return "no ingredients"
        return f"{len(self.matched)} of {total} ingredients"

    def as_strings(self) -> dict[str, str]:
        """Mealie stores nutrition as strings, so round and stringify here."""
        output: dict[str, str] = {}
        for name, value in self.values.items():
            digits = FIELD_PRECISION.get(name, 1)
            rounded = round(value, digits)
            output[name] = str(int(rounded)) if digits == 0 else str(rounded)
        return output


def sum_nutrition(
    ingredients: list[ConfirmedIngredient],
    servings: float = 1.0,
) -> NutritionTotals:
    """Total a recipe's nutrition, optionally divided per serving.

    `servings` of 1 returns the whole-recipe total, which is what Mealie's
    nutrition panel displays by default.
    """
    totals = NutritionTotals(servings=servings if servings and servings > 0 else 1.0)
    accumulated: dict[str, float] = {}

    for item in ingredients:
        if not item.matched or item.grams <= 0 or not item.per_100g:
            totals.unmatched.append(item.reference)
            continue

        totals.matched.append(item.reference)
        for name, value in scale_to_grams(item.per_100g, item.grams).items():
            accumulated[name] = accumulated.get(name, 0.0) + value

    if totals.servings != 1.0:
        accumulated = {name: value / totals.servings for name, value in accumulated.items()}

    totals.values = accumulated
    return totals
