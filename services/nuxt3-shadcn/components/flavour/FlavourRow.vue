<script setup lang="ts">
/**
 * One flavour in a list: its name, what it is like and its verdict.
 *
 * Browsing, the whole row opens the card. Picking (`pick`), the row is a
 * tick box and a button beside it opens the card; ticked, it also asks how
 * strong the flavour was.
 */
import { computed } from 'vue'
import { Icon } from '#components'
import FlavourStrength from '@/components/flavour/FlavourStrength.vue'
import { VERDICTS, type Flavour } from '@/lib/flavours'
import type { FlavourStrength as Strength, TastedFlavour } from '@/lib/flavours/tasted'

const props = defineProps<{
  flavour: Flavour
  /** The synonym that was searched for, when the name did not match. */
  via?: string | null
  pick?: boolean
  /** What was picked of it, when it is. */
  picked?: TastedFlavour | null
  /** Its card is open beside the list. */
  active?: boolean
}>()
const emit = defineEmits<{ open: [key: string]; toggle: [key: string]; strength: [key: string, strength: Strength | null] }>()

const verdict = computed(() => VERDICTS[props.flavour.verdict])
</script>

<template>
  <div class="rounded-md" :class="active || (pick && picked) ? 'bg-accent' : ''">
    <div class="flex items-stretch">
      <button
        type="button"
        class="flex min-h-11 min-w-0 flex-1 items-start gap-3 rounded-md px-2 py-2 text-left transition-colors hover:bg-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        :role="pick ? 'checkbox' : undefined"
        :aria-checked="pick ? !!picked : undefined"
        :data-testid="`flavour-row-${flavour.key}`"
        @click="pick ? emit('toggle', flavour.key) : emit('open', flavour.key)"
      >
        <Icon
          v-if="pick"
          :name="picked ? 'lucide:square-check-big' : 'lucide:square'"
          class="mt-0.5 h-5 w-5 shrink-0"
          :class="picked ? 'text-foreground' : 'text-muted-foreground'"
          aria-hidden="true"
        />
        <span class="min-w-0 flex-1">
          <span class="text-sm font-medium">{{ flavour.name }}</span>
          <span v-if="via" class="text-sm text-muted-foreground"> ({{ via }})</span>
          <span class="block text-xs text-muted-foreground">{{ flavour.like }}</span>
        </span>
        <Icon
          v-if="flavour.verdict !== 'welcome'"
          :name="verdict.icon"
          class="mt-0.5 h-4 w-4 shrink-0 text-muted-foreground"
          :title="verdict.label"
          aria-hidden="true"
        />
        <span class="sr-only">{{ verdict.label }}</span>
      </button>
      <button
        v-if="pick"
        type="button"
        class="flex w-11 shrink-0 items-center justify-center rounded-md text-muted-foreground transition-colors hover:bg-accent hover:text-accent-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        :aria-label="`About ${flavour.name}`"
        :title="`About ${flavour.name}`"
        :data-testid="`flavour-about-${flavour.key}`"
        @click="emit('open', flavour.key)"
      >
        <Icon name="lucide:info" class="h-4 w-4" aria-hidden="true" />
      </button>
    </div>
    <div v-if="pick && picked" class="pb-2 pl-10">
      <FlavourStrength :tasted="picked" @change="emit('strength', flavour.key, $event)" />
    </div>
  </div>
</template>
