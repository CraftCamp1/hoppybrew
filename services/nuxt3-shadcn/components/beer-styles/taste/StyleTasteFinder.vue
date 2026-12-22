<script setup lang="ts">
/**
 * "Find by taste": pick a main taste, then a finer one, and see the styles.
 *
 * Every answer stays on the page above the next question, so another one is
 * one click away. The answers are links to addresses (`useStyleTaste`); on a
 * phone, where the next question can be below the fold, following one brings
 * it into view.
 */
import { tasteLink, useStyleTaste } from '@/composables/useStyleTaste'
import type { StyleRecipe } from '@/composables/styleChart'
import type { RecipesState } from '@/composables/useStyleRecipes'
import { plural } from '@/lib/plural'
import type { BeerStyle } from '~/types/beer-style'
import StyleTasteLink from './StyleTasteLink.vue'
import StyleTasteResults from './StyleTasteResults.vue'

const props = defineProps<{ styles: BeerStyle[]; recipes: StyleRecipe[]; ownState: RecipesState; sharedState: RecipesState }>()

const { tastes, taste, choice, count, groups } = useStyleTaste(
  () => props.styles,
  () => props.recipes
)

const kinds = ref<HTMLElement | null>(null)
const results = ref<HTMLElement | null>(null)
watch([taste, choice], async ([nowTaste, nowChoice], [, choiceBefore]) => {
  if (!nowTaste || window.innerWidth >= 768) return
  await nextTick()
  if (nowChoice && nowChoice !== choiceBefore) results.value?.scrollIntoView()
  else if (!nowChoice) kinds.value?.scrollIntoView()
})
</script>

<template>
  <div class="space-y-8" data-testid="taste-finder">
    <!-- Always there, because a live region that appears with its text is not read out. -->
    <p class="sr-only" aria-live="polite">{{ choice ? `${plural(count(choice), 'style')} found` : '' }}</p>
    <nav class="space-y-3" aria-labelledby="taste-question">
      <h2 id="taste-question" class="text-lg font-semibold">What do you want to taste?</h2>
      <ul class="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-4 2xl:grid-cols-7">
        <li v-for="each in tastes" :key="each.key">
          <StyleTasteLink :to="tasteLink(each.key)" :chosen="each.key === taste?.key" class="h-full items-center gap-3" :data-testid="`taste-${each.key}`">
            <Icon :name="each.icon" class="h-5 w-5 shrink-0 text-muted-foreground" aria-hidden="true" />
            <span class="font-medium leading-tight">{{ each.label }}</span>
          </StyleTasteLink>
        </li>
      </ul>
    </nav>

    <nav v-if="taste" ref="kinds" class="scroll-mt-16 space-y-3" aria-labelledby="kind-question">
      <h2 id="kind-question" class="text-lg font-semibold">{{ taste.label }}: which kind?</h2>
      <ul class="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
        <li v-for="each in taste.choices" :key="each.key">
          <StyleTasteLink :to="tasteLink(taste.key, each.key)" :chosen="each.key === choice?.key" class="h-full items-start justify-between gap-3" :data-testid="`kind-${each.key}`">
            <span class="min-w-0">
              <span class="block font-medium leading-tight">{{ each.label }}</span>
              <span class="mt-1 block text-sm text-muted-foreground">{{ each.hint }}</span>
            </span>
            <span class="shrink-0 text-sm text-muted-foreground">{{ plural(count(each), 'style') }}</span>
          </StyleTasteLink>
        </li>
      </ul>
    </nav>

    <section v-if="taste && choice" ref="results" class="scroll-mt-16 space-y-4" aria-labelledby="taste-answer" data-testid="taste-results">
      <div>
        <h2 id="taste-answer" class="text-lg font-semibold">{{ taste.label }}: {{ choice.label.toLowerCase() }}</h2>
        <p v-if="ownState === 'failed'" class="text-sm text-muted-foreground">Your recipes could not be loaded.</p>
        <p v-if="sharedState === 'failed'" class="text-sm text-muted-foreground">Shared recipes could not be loaded.</p>
      </div>
      <StyleTasteResults :groups="groups" />
    </section>
  </div>
</template>
