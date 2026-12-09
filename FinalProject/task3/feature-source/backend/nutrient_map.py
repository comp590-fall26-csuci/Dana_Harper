"""Map USDA FoodData Central nutrients onto Mealie's eleven nutrition fields.

USDA identifies nutrients by a stable numeric id and reports every value per
100 g of food. Mealie stores strings on the recipe, with units fixed by the
frontend: calories in kcal, sodium and cholesterol in milligrams, everything
else in grams.

Two wrinkles worth knowing:

- Energy appears twice, as kilocalories and kilojoules, under different ids.
  We take the kcal one.
- Mealie has a single "unsaturated fat" field. USDA has no such nutrient; it
  reports monounsaturated and polyunsaturated separately, so we sum them.
"""

from __future__ import annotations

# USDA nutrient id -> (Mealie field, multiplier applied to the per-100g value)
#
# USDA reports fats, carbohydrate, fibre, sugar and protein in grams, and
# sodium and cholesterol in milligrams, which is already what Mealie wants.
# The multiplier exists for the cases where that stops being true.
USDA_NUTRIENT_IDS: dict[int, tuple[str, float]] = {
    1008: ("calories", 1.0),  # Energy, kcal
    1003: ("protein_content", 1.0),  # Protein, g
    1004: ("fat_content", 1.0),  # Total lipid (fat), g
    1005: ("carbohydrate_content", 1.0),  # Carbohydrate, by difference, g
    1079: ("fiber_content", 1.0),  # Fiber, total dietary, g
    2000: ("sugar_content", 1.0),  # Sugars, total, g
    1093: ("sodium_content", 1.0),  # Sodium, Na, mg
    1253: ("cholesterol_content", 1.0),  # Cholesterol, mg
    1258: ("saturated_fat_content", 1.0),  # Fatty acids, total saturated, g
    1257: ("trans_fat_content", 1.0),  # Fatty acids, total trans, g
}

# Summed into Mealie's single unsaturated fat field.
UNSATURATED_FAT_IDS: tuple[int, ...] = (
    1292,  # Fatty acids, total monounsaturated, g
    1293,  # Fatty acids, total polyunsaturated, g
)

NUTRITION_FIELDS: tuple[str, ...] = (
    "calories",
    "carbohydrate_content",
    "cholesterol_content",
    "fat_content",
    "fiber_content",
    "protein_content",
    "saturated_fat_content",
    "sodium_content",
    "sugar_content",
    "trans_fat_content",
    "unsaturated_fat_content",
)

# Energy in kilojoules. Present on most records; ignored in favour of kcal.
ENERGY_KJ_ID = 1062


def extract_per_100g(food_nutrients: list[dict]) -> dict[str, float]:
    """Reduce a USDA record's nutrient list to Mealie's fields, per 100 g.

    Accepts both shapes FoodData Central returns: the search endpoint nests
    values under `nutrientId`/`value`, while the detail endpoint nests them
    under `nutrient: {id: ...}` with `amount`.
    """
    totals: dict[str, float] = {}
    unsaturated = 0.0
    saw_unsaturated = False

    for entry in food_nutrients or []:
        nutrient_id = entry.get("nutrientId")
        amount = entry.get("value")

        if nutrient_id is None:
            nested = entry.get("nutrient") or {}
            nutrient_id = nested.get("id")
            amount = entry.get("amount")

        if nutrient_id is None or amount is None:
            continue

        if nutrient_id in UNSATURATED_FAT_IDS:
            unsaturated += float(amount)
            saw_unsaturated = True
            continue

        mapping = USDA_NUTRIENT_IDS.get(nutrient_id)
        if mapping is None:
            continue

        field, multiplier = mapping
        totals[field] = float(amount) * multiplier

    if saw_unsaturated:
        totals["unsaturated_fat_content"] = unsaturated

    return totals


def scale_to_grams(per_100g: dict[str, float], grams: float) -> dict[str, float]:
    """Scale per-100g values to an actual weight."""
    if grams <= 0:
        return {}
    factor = grams / 100.0
    return {field: value * factor for field, value in per_100g.items()}
