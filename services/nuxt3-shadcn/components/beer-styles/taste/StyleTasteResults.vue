<script setup lang="ts">
/** Where the way ends: the styles with the chosen taste by family, each with its numbers and recipes. */
import { Card } from '@/components/ui/card'
import StyleFamilyGlass from '@/components/beer-styles/chart/StyleFamilyGlass.vue'
import StyleRecipeList from '@/components/beer-styles/chart/StyleRecipeList.vue'
import type { StyleChartGroupData } from '@/composables/styleChart'
import { tx } from '@/lib/translate'

const props = defineProps<{ groups: StyleChartGroupData[] }>()

const families = computed(() =>
  props.groups.map((group) => ({
    ...group,
    // Here a style without numbers is an answer like any other.
    found: [...group.rows, ...group.withoutNumbers.map((style) => ({ style, abv: null, ibu: null, recipes: [] }))].map((row) => ({
      ...row,
      figures: [row.abv && tx('{0} % alcohol', [row.abv.text]), row.ibu && tx('{0} IBU', [row.ibu.text])].filter(Boolean).join(', '),
    })),
  }))
)
</script>

<template>
  <div class="space-y-5">
    <section v-for="group in families" :key="group.family.key" class="space-y-2" data-testid="taste-family">
      <h3 class="flex items-center gap-2 text-sm font-semibold">
        <StyleFamilyGlass :family="group.family" :colour="group.glassColour" />
        {{ group.family.label }}
      </h3>
      <ul class="grid grid-cols-1 gap-2 md:grid-cols-2 xl:grid-cols-3">
        <li v-for="row in group.found" :key="row.style.id">
          <Card class="h-full space-y-1.5 px-4 py-3" data-testid="taste-style">
            <NuxtLink :to="`/beer-styles/${row.style.id}`" class="block break-words font-medium leading-tight hover:underline">{{ row.style.name }}</NuxtLink>
            <p v-if="row.figures" class="text-sm tabular-nums text-muted-foreground">{{ row.figures }}</p>
            <StyleRecipeList v-if="row.recipes.length > 0" :recipes="row.recipes" :limit="3" />
          </Card>
        </li>
      </ul>
    </section>
  </div>
</template>
