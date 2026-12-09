<template>
  <div v-if="valueNotNull || edit">
    <v-card class="mt-2">
      <v-card-title class="pt-2 pb-0">
        {{ $t("recipe.nutrition") }}
      </v-card-title>
      <v-card-subtitle class="pb-1">
        {{ $t("recipe.per-serving") }}
      </v-card-subtitle>

      <!-- At-a-glance totals. Shown in both edit and view mode so the headline
           figures are readable without scanning eleven rows. -->
      <div
        v-if="headlineTotals.length"
        class="d-flex flex-wrap px-4 pt-1 pb-2"
        style="gap: 2px 14px"
      >
        <div
          v-for="total in headlineTotals"
          :key="total.key"
          class="text-caption"
        >
          <span class="font-weight-medium">{{ total.label }}</span>
          <span class="ml-1">{{ total.value }}</span>
          <span class="ml-1 text-medium-emphasis">{{ total.suffix }}</span>
        </div>
      </div>

      <v-divider class="mx-2 my-1" />
      <v-card-text v-if="edit">
        <v-btn
          v-if="ingredientLines.length"
          color="primary"
          variant="tonal"
          size="small"
          class="mb-3"
          @click="calculatorOpen = true"
        >
          {{ $t("recipe.nutrition-calculate") }}
        </v-btn>

        <v-alert
          v-if="lastResult"
          type="info"
          variant="tonal"
          density="compact"
          class="mb-3"
          :text="summaryText"
        />

        <div
          v-for="(item, key, index) in modelValue"
          :key="index"
        >
          <v-number-input
            :model-value="parseNutritionValue(modelValue[key])"
            :label="labels[key].label"
            :suffix="unitFor(key)"
            density="compact"
            autocomplete="off"
            variant="underlined"
            control-variant="hidden"
            inset
            :precision="null"
            :min="0"
            @update:model-value="updateValue(key, $event)"
          />
        </div>
      </v-card-text>
      <!-- Mirrors the stacked layout of the edit fields: label on its own line,
           value and unit beneath, hairline rule between. Full labels stay
           readable in a narrow column without truncating. -->
      <div
        v-if="showViewer"
        class="px-4 pb-3"
      >
        <div
          v-for="(item, key, index) in renderedList"
          :key="index"
          class="mb-2"
        >
          <div class="text-caption text-medium-emphasis">
            {{ item.label }}
          </div>
          <div class="d-flex align-baseline">
            <div>{{ item.value }}</div>
            <div class="ml-auto text-caption text-medium-emphasis">
              {{ item.suffix }}
            </div>
          </div>
          <v-divider class="mt-1" />
        </div>
      </div>
    </v-card>

    <RecipeNutritionCalculator
      v-if="edit && ingredientLines.length"
      v-model="calculatorOpen"
      :ingredients="ingredientLines"
      :servings="servings"
      @applied="onApplied"
    />
  </div>
</template>

<script setup lang="ts">
import { parseNutritionValue, useNutritionLabels } from "~/composables/recipes";
import type { Nutrition, RecipeIngredient } from "~/lib/api/types/recipe";
import type { NutritionLabelType } from "~/composables/recipes/use-recipe-nutrition";
import type { NutritionCalculation } from "~/lib/api/types/nutrition-calculator";
import RecipeNutritionCalculator from "~/components/Domain/Recipe/RecipeNutritionCalculator.vue";

interface Props {
  edit?: boolean;
  /** Supplied by the recipe page so the calculator can read the ingredient list. */
  ingredients?: RecipeIngredient[];
  servings?: number;
}
const props = withDefaults(defineProps<Props>(), {
  edit: true,
  ingredients: () => [],
  servings: 1,
});

const modelValue = defineModel<Nutrition>({ required: true });

const { labels } = useNutritionLabels();
const i18n = useI18n();

const calculatorOpen = ref(false);
const lastResult = ref<NutritionCalculation | null>(null);

/** Abbreviated units. Mealie's own suffixes are spelled out ("milligrams"),
 * which is wider than the value column in the recipe page's narrow aside.
 * Scoped to this card rather than changing the shared i18n strings. */
const MILLIGRAM_FIELDS = new Set(["cholesterolContent", "sodiumContent"]);

function unitFor(key: number | string): string {
  if (key === "calories") {
    return i18n.t("recipe.nutrition-unit-calories");
  }
  return MILLIGRAM_FIELDS.has(String(key))
    ? i18n.t("recipe.nutrition-unit-milligrams")
    : i18n.t("recipe.nutrition-unit-grams");
}

/** The five figures people actually look for first. */
const HEADLINE_KEYS: { key: keyof Nutrition; labelKey: string }[] = [
  { key: "calories", labelKey: "recipe.nutrition-abbr-calories" },
  { key: "fatContent", labelKey: "recipe.nutrition-abbr-fat" },
  { key: "proteinContent", labelKey: "recipe.nutrition-abbr-protein" },
  { key: "carbohydrateContent", labelKey: "recipe.nutrition-abbr-carbs" },
  { key: "fiberContent", labelKey: "recipe.nutrition-abbr-fiber" },
];

const valueNotNull = computed(() => {
  let key: keyof Nutrition;
  for (key in modelValue.value) {
    if (modelValue.value[key] !== null) {
      return true;
    }
  }
  return false;
});

const showViewer = computed(() => !props.edit && valueNotNull.value);

const headlineTotals = computed(() =>
  HEADLINE_KEYS
    .filter(({ key }) => modelValue.value[key]?.trim())
    .map(({ key, labelKey }) => ({
      key,
      label: i18n.t(labelKey),
      value: modelValue.value[key] as string,
      suffix: unitFor(key),
    })),
);

// The calculator works on the rendered ingredient text, which is what the
// backend's parser expects as input.
const ingredientLines = computed(() =>
  props.ingredients
    .map(ingredient => (ingredient.display || ingredient.originalText || "").trim())
    .filter(line => line.length > 0),
);

const summaryText = computed(() => {
  if (!lastResult.value) {
    return "";
  }
  const { coverage, unmatched } = lastResult.value;
  return unmatched.length
    ? `${coverage} — ${i18n.t("recipe.nutrition-skipped")}: ${unmatched.join(", ")}`
    : coverage;
});

function updateValue(key: number | string, value: number | null) {
  modelValue.value = { ...modelValue.value, [key]: value?.toString() ?? null };
}

function onApplied(result: NutritionCalculation) {
  // Merge rather than replace: a field the calculator could not determine must
  // not wipe out a value the user typed by hand.
  const next: Nutrition = { ...modelValue.value };
  for (const [key, value] of Object.entries(result.nutrition)) {
    if (value !== null && value !== undefined && value !== "") {
      next[key as keyof Nutrition] = value;
    }
  }
  modelValue.value = next;
  lastResult.value = result;
}

// Build a new list that only contains nutritional information that has a value
const renderedList = computed(() => {
  return Object.entries(labels).reduce((item: NutritionLabelType, [key, label]) => {
    if (modelValue.value[key]?.trim()) {
      item[key] = {
        ...label,
        suffix: unitFor(key),
        value: modelValue.value[key],
      };
    }
    return item;
  }, {});
});
</script>

<style lang="scss" scoped></style>
