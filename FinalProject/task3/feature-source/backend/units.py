"""Convert an ingredient quantity to grams.

USDA FoodData Central reports nutrients per 100 g, so every ingredient has to
reach a gram weight before it can contribute to a recipe total.

Three tiers, in descending order of confidence:

1. Mass units convert exactly. A kilogram is a kilogram everywhere.
2. Volume and count units depend on the food. USDA ships `foodPortions` for
   many records ("1 cup, chopped" -> 123 g), so we look there next.
3. Anything still unresolved is handed to the user, who confirms or corrects
   the gram weight in the dialog. We never guess a density.
"""

from __future__ import annotations

from dataclasses import dataclass

# Exact mass conversions. Keys are lowercased and stripped of trailing periods
# before lookup, so "oz." and "OZ" both land here.
MASS_UNITS_IN_GRAMS: dict[str, float] = {
    "g": 1.0,
    "gram": 1.0,
    "grams": 1.0,
    "gm": 1.0,
    "kg": 1000.0,
    "kilogram": 1000.0,
    "kilograms": 1000.0,
    "mg": 0.001,
    "milligram": 0.001,
    "milligrams": 0.001,
    "oz": 28.349523125,
    "ounce": 28.349523125,
    "ounces": 28.349523125,
    "lb": 453.59237,
    "lbs": 453.59237,
    "pound": 453.59237,
    "pounds": 453.59237,
}


@dataclass(frozen=True)
class GramWeight:
    """A resolved weight, and how much we trust it."""

    grams: float
    source: str
    """One of: mass, portion, unresolved."""

    @property
    def needs_confirmation(self) -> bool:
        return self.source != "mass"


def normalize_unit(unit: str | None) -> str:
    if not unit:
        return ""
    return unit.strip().rstrip(".").lower()


def from_mass_unit(quantity: float, unit: str | None) -> GramWeight | None:
    """Exact conversion, or None when the unit is not a mass."""
    factor = MASS_UNITS_IN_GRAMS.get(normalize_unit(unit))
    if factor is None:
        return None
    return GramWeight(grams=quantity * factor, source="mass")


def from_food_portions(
    quantity: float,
    unit: str | None,
    portions: list[dict],
) -> GramWeight | None:
    """Match an ingredient's unit against a USDA record's `foodPortions`.

    A portion looks roughly like::

        {"amount": 1, "gramWeight": 123.0,
         "measureUnit": {"name": "cup"}, "modifier": "chopped"}

    We match on the measure unit name, then scale by how many the recipe calls
    for relative to the portion's own amount.
    """
    wanted = normalize_unit(unit)
    if not wanted or not portions:
        return None

    for portion in portions:
        measure = portion.get("measureUnit") or {}
        candidates = {
            normalize_unit(measure.get("name")),
            normalize_unit(measure.get("abbreviation")),
            normalize_unit(portion.get("portionDescription")),
            normalize_unit(portion.get("modifier")),
        }
        if wanted not in candidates:
            continue

        gram_weight = portion.get("gramWeight")
        amount = portion.get("amount") or 1.0
        if not gram_weight or not amount:
            continue

        return GramWeight(grams=quantity * (gram_weight / amount), source="portion")

    return None


def resolve_grams(
    quantity: float | None,
    unit: str | None,
    portions: list[dict] | None = None,
) -> GramWeight:
    """Best available gram weight for one ingredient.

    Always returns a value. When nothing resolves, `grams` is 0.0 and `source`
    is "unresolved", which the API surfaces so the user can supply a number.
    """
    if not quantity or quantity <= 0:
        return GramWeight(grams=0.0, source="unresolved")

    exact = from_mass_unit(quantity, unit)
    if exact is not None:
        return exact

    portioned = from_food_portions(quantity, unit, portions or [])
    if portioned is not None:
        return portioned

    return GramWeight(grams=0.0, source="unresolved")
