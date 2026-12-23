<script setup lang="ts">
/**
 * "I taste something but can't name it": two or three questions
 * (lib/flavours/finder.ts) that end in a few flavours to compare.
 *
 * The answers given so far stay on screen as a trail; each one goes back to
 * its own question.
 */
import { computed, nextTick, ref } from 'vue'
import { Icon } from '#components'
import { Button } from '@/components/ui/button'
import FlavourRow from '@/components/flavour/FlavourRow.vue'
import { flavourByKey, type Flavour } from '@/lib/flavours'
import { FLAVOUR_FINDER, isQuestion, type FinderAnswer } from '@/lib/flavours/finder'
import type { FlavourStrength, TastedFlavour } from '@/lib/flavours/tasted'

defineProps<{
  pick?: boolean
  picked?: readonly TastedFlavour[]
  active?: string | null
}>()
defineEmits<{ open: [key: string]; toggle: [key: string]; strength: [key: string, strength: FlavourStrength | null]; close: [] }>()

const trail = ref<FinderAnswer[]>([])
const here = computed(() => trail.value[trail.value.length - 1]?.next ?? FLAVOUR_FINDER)
const question = computed(() => (isQuestion(here.value) ? here.value : null))
const found = computed(() =>
  isQuestion(here.value) ? [] : here.value.map(flavourByKey).filter((flavour): flavour is Flavour => !!flavour)
)

const heading = ref<HTMLElement | null>(null)
/** The new question is read out, and the keyboard goes on from it. */
async function go(next: FinderAnswer[]) {
  trail.value = next
  await nextTick()
  heading.value?.focus()
}
</script>

<template>
  <div class="space-y-3" data-testid="flavour-finder">
    <div class="flex items-start justify-between gap-2">
      <h2 ref="heading" tabindex="-1" class="text-base font-semibold outline-none">
        {{ question ? question.question : found.length === 1 ? 'It is probably this one' : 'It is probably one of these' }}
      </h2>
      <Button type="button" variant="ghost" size="sm" class="-mt-1 shrink-0 pointer-coarse:min-h-10" data-testid="finder-close" @click="$emit('close')">
        Stop
      </Button>
    </div>

    <ol v-if="trail.length" class="flex flex-wrap items-center gap-1.5 text-xs" aria-label="Your answers">
      <li v-for="(answer, i) in trail" :key="answer.label">
        <button
          type="button"
          class="inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-left hover:bg-accent pointer-coarse:min-h-10"
          :title="`Change this answer`"
          @click="go(trail.slice(0, i))"
        >
          <Icon name="lucide:undo-2" class="h-3 w-3 shrink-0" aria-hidden="true" />
          {{ answer.label }}
        </button>
      </li>
    </ol>

    <template v-if="question">
      <p v-if="question.help" class="text-sm text-muted-foreground">{{ question.help }}</p>
      <div class="grid gap-2 sm:grid-cols-2">
        <button
          v-for="answer in question.answers"
          :key="answer.label"
          type="button"
          class="min-h-12 rounded-md border bg-card px-3 py-2 text-left text-sm font-medium transition-colors hover:bg-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          data-testid="finder-answer"
          @click="go([...trail, answer])"
        >
          {{ answer.label }}
          <span v-if="answer.hint" class="block text-xs font-normal text-muted-foreground">{{ answer.hint }}</span>
        </button>
      </div>
    </template>
    <template v-else>
      <p class="text-sm text-muted-foreground">
        The most likely one is on top. {{ pick ? 'Tick what fits, or open one to read more.' : 'Open one, and compare it with your glass.' }}
      </p>
      <div>
        <FlavourRow
          v-for="flavour in found"
          :key="flavour.key"
          :flavour="flavour"
          :pick="pick"
          :picked="picked?.find((one) => one.key === flavour.key)"
          :active="active === flavour.key"
          @open="$emit('open', $event)"
          @toggle="$emit('toggle', $event)"
          @strength="(key, strength) => $emit('strength', key, strength)"
        />
      </div>
      <Button type="button" variant="outline" size="sm" class="pointer-coarse:min-h-11" data-testid="finder-again" @click="go([])">Start again</Button>
    </template>
  </div>
</template>
