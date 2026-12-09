from pydantic import ConfigDict
from pydantic.alias_generators import to_camel

from mealie.schema._mealie import MealieModel


class Nutrition(MealieModel):
    calories: str | None = None
    carbohydrate_content: str | None = None
    cholesterol_content: str | None = None
    fat_content: str | None = None
    fiber_content: str | None = None
    protein_content: str | None = None
    saturated_fat_content: str | None = None
    sodium_content: str | None = None
    sugar_content: str | None = None
    trans_fat_content: str | None = None
    unsaturated_fat_content: str | None = None

    model_config = ConfigDict(
        from_attributes=True,
        coerce_numbers_to_str=True,
        alias_generator=to_camel,
    )


class NutritionCandidateOut(MealieModel):
    """One possible food match for an ingredient."""

    source_id: str
    description: str
    data_type: str | None = None
    score: float = 0.0
    suggested_grams: float = 0.0
    grams_source: str = "unresolved"
    """mass | portion | unresolved. Anything but "mass" wants confirmation."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class NutritionMatchOut(MealieModel):
    """Candidates for a single ingredient, best first."""

    reference: str
    """The ingredient line as written."""

    quantity: float | None = None
    unit: str | None = None
    food: str | None = None
    candidates: list[NutritionCandidateOut] = []

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class NutritionCandidatesRequest(MealieModel):
    """Ask for matches for a recipe's ingredient lines."""

    ingredients: list[str]
    limit: int = 5

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class NutritionSelection(MealieModel):
    """A match the user has accepted, with the weight to use."""

    reference: str
    source_id: str
    grams: float

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class NutritionCalculationRequest(MealieModel):
    selections: list[NutritionSelection]
    servings: float = 1.0

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class NutritionCalculationOut(MealieModel):
    """The totals, plus an honest account of what they cover."""

    nutrition: Nutrition
    matched: list[str] = []
    unmatched: list[str] = []
    coverage: str = ""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)
