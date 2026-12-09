"""Unit tests for the nutrition calculator.

Everything here is pure: no HTTP, no database, no app context. The provider's
network calls are the one thing not covered, deliberately — testing that httpx
can perform a GET tests httpx, not us. What is worth testing is the arithmetic
between USDA's response and Mealie's fields, because that is where a quiet
mistake would produce plausible, wrong numbers.

File: tests/unit_tests/services_tests/test_nutrition_calculator.py
"""

import pytest

from mealie.services.nutrition_services.calculator import ConfirmedIngredient, sum_nutrition
from mealie.services.nutrition_services.nutrient_map import extract_per_100g, scale_to_grams
from mealie.services.nutrition_services.units import resolve_grams

# Per-100g values for salted butter, USDA SR Legacy fdcId 173410.
BUTTER_SEARCH_RESPONSE = [
    {"nutrientId": 1008, "value": 717.0},  # kcal
    {"nutrientId": 1062, "value": 2999.0},  # kJ, should be ignored
    {"nutrientId": 1004, "value": 81.11},  # fat
    {"nutrientId": 1258, "value": 51.368},  # saturated
    {"nutrientId": 1292, "value": 21.021},  # monounsaturated
    {"nutrientId": 1293, "value": 3.043},  # polyunsaturated
    {"nutrientId": 1093, "value": 643.0},  # sodium, mg
    {"nutrientId": 1253, "value": 215.0},  # cholesterol, mg
]


class MassUnitsTests:
    """Mass converts exactly and needs no confirmation from the user."""

    @pytest.mark.parametrize(
        ("quantity", "unit", "expected"),
        [
            (1, "lb", 453.59237),
            (8, "oz", 226.796185),
            (250, "g", 250.0),
            (2, "kg", 2000.0),
            (1, "OZ.", 28.349523125),
            (3, "pounds", 1360.77711),
        ],
    )
    def test_converts_exactly(self, quantity, unit, expected):
        assert resolve_grams(quantity, unit).grams == pytest.approx(expected)

    def test_mass_is_trusted(self):
        assert resolve_grams(1, "lb").needs_confirmation is False


class VolumeUnitsTests:
    """Volume depends on the food, so it comes from USDA's own portions."""

    PORTIONS = [
        {"amount": 1, "gramWeight": 125.0, "measureUnit": {"name": "cup"}},
        {"amount": 1, "gramWeight": 14.2, "measureUnit": {"name": "tbsp"}},
    ]

    def test_uses_food_portions(self):
        weight = resolve_grams(2, "cup", self.PORTIONS)
        assert weight.grams == pytest.approx(250.0)
        assert weight.source == "portion"

    def test_portion_asks_for_confirmation(self):
        assert resolve_grams(1, "tbsp", self.PORTIONS).needs_confirmation is True

    def test_unknown_unit_is_not_guessed(self):
        """We would rather return nothing than invent a density."""
        weight = resolve_grams(1, "pinch", self.PORTIONS)
        assert weight.grams == 0.0
        assert weight.source == "unresolved"

    def test_missing_quantity(self):
        assert resolve_grams(None, "g").grams == 0.0


class NutrientMappingTests:
    def test_maps_usda_ids_to_mealie_fields(self):
        values = extract_per_100g(BUTTER_SEARCH_RESPONSE)
        assert values["calories"] == pytest.approx(717.0)
        assert values["fat_content"] == pytest.approx(81.11)
        assert values["sodium_content"] == pytest.approx(643.0)
        assert values["cholesterol_content"] == pytest.approx(215.0)

    def test_prefers_kilocalories_over_kilojoules(self):
        """USDA reports energy twice; taking the wrong one is a 4.2x error."""
        assert extract_per_100g(BUTTER_SEARCH_RESPONSE)["calories"] == pytest.approx(717.0)

    def test_sums_unsaturated_fats(self):
        """Mealie has one unsaturated field; USDA splits mono and poly."""
        values = extract_per_100g(BUTTER_SEARCH_RESPONSE)
        assert values["unsaturated_fat_content"] == pytest.approx(21.021 + 3.043)

    def test_accepts_the_detail_endpoint_shape(self):
        """Search nests under nutrientId/value, detail under nutrient.id/amount."""
        detail = [{"nutrient": {"id": 1003}, "amount": 25.0}]
        assert extract_per_100g(detail)["protein_content"] == pytest.approx(25.0)

    def test_ignores_unmapped_nutrients(self):
        values = extract_per_100g([{"nutrientId": 999999, "value": 42.0}])
        assert values == {}

    def test_scales_from_per_100g(self):
        values = scale_to_grams(extract_per_100g(BUTTER_SEARCH_RESPONSE), 50.0)
        assert values["calories"] == pytest.approx(358.5)

    def test_zero_weight_contributes_nothing(self):
        assert scale_to_grams({"calories": 717.0}, 0.0) == {}


class RecipeTotalsTests:
    INGREDIENTS = [
        ConfirmedIngredient("2 tbsp butter", 28.0, {"calories": 717.0, "fat_content": 81.11}),
        ConfirmedIngredient("1 cup flour", 125.0, {"calories": 364.0, "protein_content": 10.33}),
    ]

    def test_sums_across_ingredients(self):
        totals = sum_nutrition(self.INGREDIENTS)
        assert totals.values["calories"] == pytest.approx(717 * 0.28 + 364 * 1.25)

    def test_fields_present_in_only_one_ingredient_survive(self):
        totals = sum_nutrition(self.INGREDIENTS)
        assert totals.values["protein_content"] == pytest.approx(10.33 * 1.25)

    def test_reports_unmatched_rather_than_counting_zero(self):
        """An unmatched ingredient must not silently understate the recipe."""
        items = [*self.INGREDIENTS, ConfirmedIngredient("a pinch of hope", 0.0, {}, matched=False)]
        totals = sum_nutrition(items)
        assert totals.unmatched == ["a pinch of hope"]
        assert totals.coverage == "2 of 3 ingredients"

    def test_divides_by_servings(self):
        whole = sum_nutrition(self.INGREDIENTS)
        per_serving = sum_nutrition(self.INGREDIENTS, servings=4)
        assert per_serving.values["calories"] == pytest.approx(whole.values["calories"] / 4)

    def test_servings_of_zero_is_treated_as_one(self):
        whole = sum_nutrition(self.INGREDIENTS)
        guarded = sum_nutrition(self.INGREDIENTS, servings=0)
        assert guarded.values["calories"] == pytest.approx(whole.values["calories"])

    def test_calories_round_to_whole_numbers(self):
        """Mealie stores strings; more precision than this is false confidence."""
        strings = sum_nutrition(self.INGREDIENTS).as_strings()
        assert strings["calories"] == "656"
        assert "." not in strings["calories"]

    def test_grams_keep_one_decimal(self):
        strings = sum_nutrition(self.INGREDIENTS).as_strings()
        assert strings["protein_content"] == "12.9"

    def test_empty_recipe(self):
        totals = sum_nutrition([])
        assert totals.values == {}
        assert totals.coverage == "no ingredients"
