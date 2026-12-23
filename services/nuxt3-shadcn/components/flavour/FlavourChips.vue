<script setup lang="ts">
/**
 * The flavours of a tasting as chips, each with how strong it was when that
 * was said; tapping one opens its card.
 *
 * A key this version does not know (written by a newer HoppyBrew) is still
 * shown, by its words, but has no card to open.
 */
import { ref } from 'vue'
import { Icon } from '#components'
import FlavourCardDialog from '@/components/flavour/FlavourCardDialog.vue'
import { VERDICTS, flavourByKey, flavourName } from '@/lib/flavours'
import { strengthWord, type TastedFlavour } from '@/lib/flavours/tasted'

defineProps<{ flavours: readonly TastedFlavour[] }>()

const opened = ref<string | null>(null)
/** A fault is marked with the same icon as in the list. */
const markOf = (key: string) => {
  const flavour = flavourByKey(key)
  return flavour && flavour.verdict === 'fault' ? VERDICTS.fault : null
}
</script>

<template>
  <div>
    <ul class="flex flex-wrap gap-2" aria-label="Flavours" data-testid="flavour-chips">
      <li
        v-for="{ key, strength } in flavours"
        :key="key"
        class="inline-flex max-w-full items-center rounded-full border bg-card text-sm"
        :data-testid="`flavour-chip-${key}`"
      >
        <button
          v-if="flavourByKey(key)"
          type="button"
          class="inline-flex min-h-8 min-w-0 items-center gap-1.5 rounded-full px-3 hover:bg-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring pointer-coarse:min-h-10"
          :title="`About ${flavourName(key)}`"
          @click="opened = key"
        >
          <Icon v-if="markOf(key)" :name="markOf(key)!.icon" class="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <span class="truncate">{{ flavourName(key) }}</span>
          <span v-if="strength" class="shrink-0 text-xs text-muted-foreground">{{ strengthWord(strength) }}</span>
          <span v-if="markOf(key)" class="sr-only">{{ markOf(key)!.label }}</span>
        </button>
        <span v-else class="inline-flex min-h-8 min-w-0 items-center gap-1.5 px-3 text-muted-foreground" title="This version of HoppyBrew does not know this flavour">
          <span class="truncate">{{ flavourName(key) }}</span>
          <span v-if="strength" class="shrink-0 text-xs">{{ strengthWord(strength) }}</span>
        </span>
      </li>
    </ul>
    <FlavourCardDialog v-model:flavour="opened" />
  </div>
</template>
