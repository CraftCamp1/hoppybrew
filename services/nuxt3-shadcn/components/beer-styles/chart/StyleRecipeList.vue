<script setup lang="ts">
/**
 * The recipes of one style, for a chart row's details and for "Find by taste":
 * the brewer's own by name, then how many shared ones there are, with a link
 * to Shared Recipes for each name the style goes by there. The chart's details
 * (`detailed`) name every recipe with its numbers, because on a phone that is
 * the only place to read them.
 */
import { recipeFigures, sharedStyleLinks, type StyleRecipe } from '@/composables/styleChart'
import { plural } from '@/lib/plural'
import StyleChartMark from './StyleChartMark.vue'

const props = defineProps<{ recipes: StyleRecipe[]; detailed?: boolean }>()

/** How many of the brewer's own to name before "and 3 more". */
const SHORT = 3

const mine = computed(() => props.recipes.filter((recipe) => recipe.mine))
const named = computed(() => (props.detailed ? mine.value : mine.value.slice(0, SHORT)))
const shared = computed(() =>
  sharedStyleLinks(props.recipes).map((link) => ({
    ...link,
    recipes: props.detailed ? props.recipes.filter((recipe) => !recipe.mine && recipe.styleName === link.style) : [],
  }))
)
const figures = (recipe: StyleRecipe) => (props.detailed && recipeFigures(recipe) ? ` (${recipeFigures(recipe)})` : '')
const separator = (index: number, list: unknown[]) => (index < list.length - 1 ? ', ' : '')
const LINK = 'text-foreground underline decoration-muted-foreground/50 underline-offset-2 hover:decoration-foreground'
</script>

<template>
  <div class="space-y-1.5 text-sm text-muted-foreground">
    <div v-if="mine.length > 0" class="flex items-baseline gap-2.5" data-testid="own-recipes">
      <StyleChartMark :mine="true" />
      <p class="min-w-0 break-words">
        {{ plural(mine.length, 'recipe') }} of yours:
        <template v-for="(recipe, i) in named" :key="recipe.key">
          <NuxtLink :to="recipe.to" :class="LINK">{{ recipe.name }}</NuxtLink
          >{{ figures(recipe) }}{{ separator(i, named) }}
        </template>
        <template v-if="mine.length > named.length"> and {{ mine.length - named.length }} more</template>
      </p>
    </div>
    <div v-for="link in shared" :key="link.style" class="flex items-baseline gap-2.5" data-testid="shared-recipes-link">
      <StyleChartMark :mine="false" />
      <p class="min-w-0 break-words">
        <NuxtLink :to="link.to" :class="LINK">{{ plural(link.count, 'shared recipe') }}</NuxtLink
        ><template v-if="link.recipes.length > 0"
          >:
          <template v-for="(recipe, i) in link.recipes" :key="recipe.key">
            <NuxtLink :to="recipe.to" :class="LINK">{{ recipe.name }}</NuxtLink
            >{{ figures(recipe) }}{{ separator(i, link.recipes) }}
          </template>
        </template>
      </p>
    </div>
  </div>
</template>
