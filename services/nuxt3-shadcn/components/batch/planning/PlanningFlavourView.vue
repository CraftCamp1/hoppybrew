<script setup lang="ts">
/**
 * The expected flavours while a batch is planned. A batch of a recipe made
 * with "Make it mine" is first shown next to the original, with what the plan
 * says now: a malt swapped here moves it. Any other batch, or one whose
 * original is gone, has its own flavours only.
 */
import { computed, defineAsyncComponent, ref, watch } from 'vue'
import BatchFlavourView from '@/components/batch/BatchFlavourView.vue'
import { Button } from '@/components/ui/button'
import { requestApiJson } from '@/composables/useApi'
import type { Batch } from '@/composables/useBatches'
import { batchFlavourInput } from '@/lib/flavours/expected'
import type { Recipe } from '@/types/recipe'

const FlavourComparison = defineAsyncComponent(() => import('@/components/flavour/FlavourComparison.vue'))

const props = defineProps<{ batch: Partial<Batch> }>()
const { buildUrl } = useApiConfig()

const original = ref<Recipe | null>(null)
const alone = ref(false)
/** The recipe the batch's own copy was taken from. */
const planned = computed(() => props.batch.recipe?.origin_recipe_id ?? null)

watch(
  planned,
  async (id) => {
    original.value = null
    if (id === null) return
    try {
      const { made_from } = await requestApiJson<Recipe>(buildUrl(`/recipes/${id}`))
      const found = made_from ? await requestApiJson<Recipe>(buildUrl(`/recipes/${made_from.id}`)) : null
      if (planned.value === id) original.value = found
    } catch {
      // The batch's own flavours need neither.
    }
  },
  { immediate: true }
)

const yours = computed(() => batchFlavourInput(props.batch))
</script>

<template>
  <div class="space-y-4">
    <div v-if="original" class="flex flex-wrap gap-2" role="group" aria-label="What to show">
      <Button
        type="button" size="sm" :variant="alone ? 'outline' : 'default'" class="pointer-coarse:min-h-10" :aria-pressed="!alone"
        data-testid="planning-flavours-compare" @click="alone = false">
        Next to the original
      </Button>
      <Button
        type="button" size="sm" :variant="alone ? 'default' : 'outline'" class="pointer-coarse:min-h-10" :aria-pressed="alone"
        data-testid="planning-flavours-alone" @click="alone = true">
        This beer
      </Button>
    </div>
    <template v-if="original && !alone">
      <p class="text-sm text-muted-foreground">
        The original is
        <NuxtLink :to="`/recipes/${original.id}`" class="text-foreground underline underline-offset-4">{{ original.name }}</NuxtLink>.
      </p>
      <FlavourComparison :original="original" :yours="yours" ready />
    </template>
    <BatchFlavourView v-else :batch="batch" />
  </div>
</template>
