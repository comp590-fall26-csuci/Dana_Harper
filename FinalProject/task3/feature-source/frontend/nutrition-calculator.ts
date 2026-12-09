/** Types for the nutrition calculator endpoints.
 *
 * Hand-written rather than generated. `lib/api/types/recipe.ts` comes from
 * pydantic2ts, and regenerating it would rewrite the entire file, burying this
 * feature's diff in unrelated churn. The shapes below mirror the Pydantic
 * models in `mealie/schema/recipe/recipe_nutrition.py` exactly.
 *
 * File: frontend/app/lib/api/types/nutrition-calculator.ts
 */

import type { Nutrition } from "~/lib/api/types/recipe";

/** How a gram weight was arrived at. Anything but "mass" wants a human's eye. */
export type GramsSource = "mass" | "portion" | "unresolved";

export interface NutritionCandidate {
  sourceId: string;
  description: string;
  dataType: string | null;
  score: number;
  suggestedGrams: number;
  gramsSource: GramsSource;
}

export interface NutritionMatch {
  /** The ingredient line as written on the recipe. */
  reference: string;
  quantity: number | null;
  unit: string | null;
  food: string | null;
  candidates: NutritionCandidate[];
}

export interface NutritionSelection {
  reference: string;
  sourceId: string;
  grams: number;
}

export interface NutritionCalculation {
  nutrition: Nutrition;
  matched: string[];
  unmatched: string[];
  /** Human-readable, e.g. "7 of 9 ingredients". */
  coverage: string;
}
