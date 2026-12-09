<template>
  <v-dialog
    v-model="dialog"
    max-width="700"
    scrollable
  >
    <v-card>
      <v-card-title class="pb-1">
        {{ $t("recipe.nutrition-calculator") }}
      </v-card-title>
      <v-card-subtitle class="text-wrap pb-3">
        {{ $t("recipe.nutrition-calculator-description") }}
      </v-card-subtitle>
      <v-divider />

      <v-card-text style="max-height: 60vh">
        <div
          v-if="loading"
          class="d-flex justify-center py-8"
        >
          <v-progress-circular indeterminate />
        </div>

        <v-alert
          v-else-if="errorMessage"
          type="warning"
          variant="tonal"
          density="compact"
          class="mb-0"
        >
          {{ errorMessage }}
        </v-alert>

        <div v-else>
          <div
            v-for="(row, index) in rows"
            :key="index"
            class="mb-5"
          >
            <div class="text-subtitle-2 mb-1">
              {{ row.reference }}
            </div>

            <v-alert
              v-if="!row.candidates.length"
              type="info"
              variant="tonal"
              density="compact"
            >
              {{ $t("recipe.nutrition-no-match") }}
            </v-alert>

            <template v-else>
              <v-select
                v-model="row.sourceId"
                :items="row.candidates"
                item-title="label"
                item-value="sourceId"
                density="compact"
                variant="underlined"
                hide-details
                @update:model-value="onCandidateChange(row)"
              />
              <v-number-input
                v-model="row.grams"
                :label="$t('recipe.nutrition-grams')"
                :hint="row.needsConfirmation ? $t('recipe.nutrition-confirm-weight') : undefined"
                :persistent-hint="row.needsConfirmation"
                density="compact"
                variant="underlined"
                autocomplete="off"
                :precision="1"
                :min="0"
              />
            </template>
          </div>
        </div>
      </v-card-text>

      <v-divider />
      <v-card-actions>
        <v-spacer />
        <v-btn
          variant="text"
          @click="dialog = false"
        >
          {{ $t("recipe.nutrition-cancel") }}
        </v-btn>
        <v-btn
          color="primary"
          variant="tonal"
          :disabled="!canApply"
          :loading="applying"
          @click="apply"
        >
          {{ $t("recipe.nutrition-apply") }}
        </v-btn>
      </v-card-actions>
    </v-card>
  </v-dialog>
</template>

<script setup lang="ts">
import { useUserApi } from "~/composables/api";
import type { NutritionCalculation, NutritionMatch } from "~/lib/api/types/nutrition-calculator";

interface Props {
  /** Ingredient lines as displayed on the recipe. */
  ingredients: string[];
  servings?: number;
}
const props = withDefaults(defineProps<Props>(), {
  servings: 1,
});

const dialog = defineModel<boolean>({ required: true });

const emit = defineEmits<{
  applied: [NutritionCalculation];
}>();

interface CandidateOption {
  sourceId: string;
  label: string;
  suggestedGrams: number;
  gramsSource: string;
}

interface Row {
  reference: string;
  candidates: CandidateOption[];
  sourceId: string | null;
  grams: number;
  /** True when the weight was inferred from a portion rather than a mass unit. */
  needsConfirmation: boolean;
}

const api = useUserApi();
const i18n = useI18n();

const loading = ref(false);
const applying = ref(false);
const errorMessage = ref<string | null>(null);
const rows = ref<Row[]>([]);

const canApply = computed(() => rows.value.some(row => row.sourceId && row.grams > 0));

// Look up only when the dialog opens. Each open is a fresh lookup, since the
// ingredient list may have changed since the last one.
watch(dialog, (open) => {
  if (open) {
    load();
  }
});

function toRow(match: NutritionMatch): Row {
  const candidates: CandidateOption[] = match.candidates.map(candidate => ({
    sourceId: candidate.sourceId,
    label: candidate.dataType ? `${candidate.description} (${candidate.dataType})` : candidate.description,
    suggestedGrams: candidate.suggestedGrams,
    gramsSource: candidate.gramsSource,
  }));

  const first = candidates[0];

  return {
    reference: match.reference,
    candidates,
    sourceId: first?.sourceId ?? null,
    grams: first?.suggestedGrams ?? 0,
    needsConfirmation: first ? first.gramsSource !== "mass" : false,
  };
}

function onCandidateChange(row: Row) {
  const chosen = row.candidates.find(candidate => candidate.sourceId === row.sourceId);
  if (!chosen) {
    return;
  }
  // A different food means a different portion table, so the suggested weight
  // changes with the selection.
  row.grams = chosen.suggestedGrams;
  row.needsConfirmation = chosen.gramsSource !== "mass";
}

function describeError(error: unknown): string {
  const status = (error as { response?: { status?: number } })?.response?.status;
  return status === 501
    ? i18n.t("recipe.nutrition-not-configured")
    : i18n.t("recipe.nutrition-lookup-failed");
}

async function load() {
  loading.value = true;
  errorMessage.value = null;
  rows.value = [];

  const { data, error } = await api.recipes.nutritionCandidates(props.ingredients);

  if (error || !data) {
    errorMessage.value = describeError(error);
    loading.value = false;
    return;
  }

  rows.value = data.map(toRow);
  loading.value = false;
}

async function apply() {
  applying.value = true;

  const selections = rows.value
    .filter(row => row.sourceId && row.grams > 0)
    .map(row => ({
      reference: row.reference,
      sourceId: row.sourceId as string,
      grams: row.grams,
    }));

  const { data, error } = await api.recipes.nutritionCalculate(selections, props.servings);
  applying.value = false;

  if (error || !data) {
    errorMessage.value = describeError(error);
    return;
  }

  emit("applied", data);
  dialog.value = false;
}
</script>

<style lang="scss" scoped></style>
