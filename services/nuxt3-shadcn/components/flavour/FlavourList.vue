<script setup lang="ts">
/**
 * Every flavour as a list: the same content as the wheel, for a phone, a
 * screen reader or somebody who would rather read. One foldable part for each
 * source, the faults first and open: that is what most people come for.
 */
import { ref } from 'vue'
import { Icon } from '#components'
import FlavourRow from '@/components/flavour/FlavourRow.vue'
import { FLAVOURS, FLAVOUR_SOURCES, type Flavour } from '@/lib/flavours'
import type { FlavourStrength, TastedFlavour } from '@/lib/flavours/tasted'
import { SOURCE_HUES } from '@/lib/flavours/palette'
import { useDarkMode } from '@/composables/useDarkMode'

defineProps<{
  /** Tick flavours instead of opening them. */
  pick?: boolean
  picked?: readonly TastedFlavour[]
  active?: string | null
}>()
defineEmits<{ open: [key: string]; toggle: [key: string]; strength: [key: string, strength: FlavourStrength | null] }>()

const { isDark } = useDarkMode()

const FAULTS = 'faults'
const sources = [...FLAVOUR_SOURCES].sort((a, b) => Number(b.key === FAULTS) - Number(a.key === FAULTS))
const inGroup = (source: string, group: string): Flavour[] => FLAVOURS.filter((f) => f.sourceKey === source && f.groupKey === group)
const count = (source: string) => FLAVOURS.filter((f) => f.sourceKey === source).length

const open = ref(new Set([FAULTS]))
function toggle(key: string) {
  const next = new Set(open.value)
  if (!next.delete(key)) next.add(key)
  open.value = next
}
</script>

<template>
  <div class="divide-y divide-border" data-testid="flavour-list">
    <section v-for="source in sources" :key="source.key">
      <h2>
        <button
          type="button"
          class="flex min-h-12 w-full items-center gap-3 py-2 text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          :aria-expanded="open.has(source.key)"
          :aria-controls="`flavours-${source.key}`"
          :data-testid="`flavour-source-${source.key}`"
          @click="toggle(source.key)"
        >
          <span
            class="h-6 w-1.5 shrink-0 rounded-full"
            :style="{ backgroundColor: SOURCE_HUES[source.key][isDark ? 'dark' : 'light'] }"
            aria-hidden="true"
          />
          <Icon :name="source.icon" class="h-5 w-5 shrink-0 text-muted-foreground" aria-hidden="true" />
          <span class="min-w-0 flex-1 font-semibold">{{ source.name }}</span>
          <span class="text-xs tabular-nums text-muted-foreground">{{ count(source.key) }}</span>
          <Icon
            name="lucide:chevron-down"
            class="h-4 w-4 shrink-0 text-muted-foreground transition-transform motion-reduce:transition-none"
            :class="open.has(source.key) ? 'rotate-180' : ''"
            aria-hidden="true"
          />
        </button>
      </h2>
      <div v-show="open.has(source.key)" :id="`flavours-${source.key}`" class="space-y-4 pb-4">
        <p class="text-sm text-muted-foreground">{{ source.about }}</p>
        <div v-for="group in source.groups" :key="group.key">
          <h3 class="px-2 text-xs font-semibold uppercase tracking-wide text-muted-foreground">{{ group.name }}</h3>
          <div class="grid gap-x-4 sm:grid-cols-2">
            <FlavourRow
              v-for="flavour in inGroup(source.key, group.key)"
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
        </div>
      </div>
    </section>
  </div>
</template>
