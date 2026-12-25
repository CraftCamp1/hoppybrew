<script setup lang="ts">
/**
 * The tags as chips (#711): the commonest ones under the filters (sizes such
 * as TC 1.5", systems such as Ball lock), each with its count. A chip turns
 * its tag on or off; a product must have every tag that is on. The chosen
 * ones come first and stay even when the list no longer has them.
 */
import { computed, ref } from 'vue'
import type { ProductTaxonomyNode } from '~/composables/useSupplierProducts'
import { humanizeTaxonomyKey } from '~/composables/productTaxonomy'

const props = withDefaults(
  defineProps<{
    tags?: ProductTaxonomyNode[]
    selected: string[]
    /** How many chips show before "More". */
    limit?: number
  }>(),
  { tags: () => [], limit: 12 }
)

const emit = defineEmits<{
  toggle: [tag: string]
  clear: []
}>()

const showAll = ref(false)

const tagsByKey = computed(() => {
  const map = new Map<string, ProductTaxonomyNode>()
  for (const tag of props.tags) {
    if (!map.has(tag.key)) map.set(tag.key, tag)
  }
  return map
})
const selectedSet = computed(() => new Set(props.selected))
const chosen = computed<ProductTaxonomyNode[]>(() =>
  props.selected.map(
    (key) => tagsByKey.value.get(key) ?? { key, label: humanizeTaxonomyKey(key), count: 0 }
  ))
const others = computed(() => props.tags.filter((t) => !selectedSet.value.has(t.key)))
const shown = computed(() => (showAll.value ? others.value : others.value.slice(0, props.limit)))
const hidden = computed(() => others.value.length - shown.value.length)

const chip = 'inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-xs transition-colors pointer-coarse:min-h-9'
</script>

<template>
  <div
    v-if="chosen.length || others.length" class="flex flex-wrap items-center gap-1.5"
    role="group" aria-label="Tags" data-testid="product-tag-chips">
    <button
      v-for="t in chosen" :key="t.key" type="button" :aria-pressed="true"
      :class="[chip, 'border-primary bg-primary text-primary-foreground hover:bg-primary/90']"
      @click="emit('toggle', t.key)">
      {{ t.label }}
      <Icon name="lucide:x" class="h-3 w-3" aria-hidden="true" />
    </button>
    <button
      v-for="t in shown" :key="t.key" type="button" :aria-pressed="false"
      :class="[chip, 'bg-background hover:bg-muted']" @click="emit('toggle', t.key)">
      {{ t.label }}
      <span class="tabular-nums text-muted-foreground">{{ t.count }}</span>
    </button>
    <button
      v-if="hidden > 0" type="button" class="px-1 text-xs text-primary hover:underline"
      @click="showAll = true">
      +{{ hidden }} more
    </button>
    <button
      v-else-if="showAll && others.length > limit" type="button"
      class="px-1 text-xs text-primary hover:underline" @click="showAll = false">
      Fewer
    </button>
    <button
      v-if="chosen.length > 1" type="button" class="px-1 text-xs text-muted-foreground hover:underline"
      @click="emit('clear')">
      Clear tags
    </button>
  </div>
</template>
