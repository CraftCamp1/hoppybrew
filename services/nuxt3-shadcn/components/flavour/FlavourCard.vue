<script setup lang="ts">
/**
 * What there is to know about one flavour (lib/flavours/data.ts).
 *
 * What it reminds you of first, since that is how somebody checks they have
 * the right one. If it can be unwelcome, "Is it safe?" comes before the
 * causes: it is the first question of anybody with a strange glass in hand.
 *
 * The title is the caller's (a dialog has its own title element), so this
 * starts under it.
 */
import { computed } from 'vue'
import { Icon } from '#components'
import FlavourVerdictBadge from '@/components/flavour/FlavourVerdictBadge.vue'
import { flavourName, type Flavour } from '@/lib/flavours'

const props = defineProps<{ flavour: Flavour }>()
defineEmits<{
  /** Another flavour's card was asked for. */
  open: [key: string]
}>()

const steps = computed(() => {
  const trouble = props.flavour.trouble
  if (!trouble) return []
  return [
    { key: 'causes', title: 'Why it happens', note: 'The most likely reason first.', items: trouble.causes },
    { key: 'now', title: 'What to do now', items: trouble.now },
    { key: 'next', title: 'Next time', items: trouble.next },
  ]
})
</script>

<template>
  <div class="space-y-4 text-sm" data-testid="flavour-card">
    <div class="flex flex-wrap items-center gap-2">
      <FlavourVerdictBadge :verdict="flavour.verdict" />
      <span class="text-xs text-muted-foreground">{{ flavour.sourceName }}: {{ flavour.groupName.toLowerCase() }}</span>
    </div>

    <section>
      <h3 class="font-semibold">Tastes or smells like</h3>
      <p data-testid="flavour-like">{{ flavour.like }}</p>
    </section>

    <p v-if="flavour.term" class="rounded-md bg-muted px-3 py-2" data-testid="flavour-term">
      <strong class="font-semibold">{{ flavour.term.word }}</strong>
      <span class="text-muted-foreground"> (what brewers call it)</span><br >
      {{ flavour.term.meaning }}
    </p>

    <section>
      <h3 class="font-semibold">Where it comes from</h3>
      <p>{{ flavour.from }}</p>
    </section>

    <section>
      <h3 class="font-semibold">Where it belongs</h3>
      <p>{{ flavour.belongs }}</p>
    </section>

    <template v-if="flavour.trouble">
      <section
        :class="flavour.trouble.danger ? 'rounded-md border border-amber-300 bg-amber-50 p-3 text-amber-900 dark:border-amber-800 dark:bg-amber-900/20 dark:text-amber-200' : ''"
        data-testid="flavour-safe"
      >
        <h3 class="flex items-center gap-1.5 font-semibold">
          <Icon v-if="flavour.trouble.danger" name="lucide:triangle-alert" class="h-4 w-4 shrink-0" aria-hidden="true" />
          Is it safe?
        </h3>
        <p>{{ flavour.trouble.safe }}</p>
      </section>
      <section data-testid="flavour-fades">
        <h3 class="font-semibold">Does it go away?</h3>
        <p>{{ flavour.trouble.fades }}</p>
      </section>
      <section v-for="step in steps" :key="step.key" :data-testid="`flavour-${step.key}`">
        <h3 class="font-semibold">{{ step.title }}</h3>
        <p v-if="step.note && step.items.length > 1" class="text-xs text-muted-foreground">{{ step.note }}</p>
        <ol v-if="step.items.length > 1" class="mt-1 list-decimal space-y-1 pl-5 marker:text-muted-foreground">
          <li v-for="item in step.items" :key="item">{{ item }}</li>
        </ol>
        <p v-else>{{ step.items[0] }}</p>
      </section>
    </template>

    <section v-if="flavour.cider" data-testid="flavour-cider">
      <h3 class="font-semibold">In cider</h3>
      <p>{{ flavour.cider }}</p>
    </section>

    <section v-if="flavour.confused?.length" data-testid="flavour-confused">
      <h3 class="font-semibold">Easy to mix up with</h3>
      <ul class="mt-1 space-y-2">
        <li v-for="other in flavour.confused" :key="other.key">
          <button
            type="button"
            class="font-medium text-foreground underline underline-offset-2 hover:no-underline pointer-coarse:min-h-10"
            @click="$emit('open', other.key)"
          >
            {{ flavourName(other.key) }}</button>: {{ other.tell }}
        </li>
      </ul>
    </section>
  </div>
</template>
