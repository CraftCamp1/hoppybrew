<script setup lang="ts">
/** What the search found, best match first. */
import { computed } from 'vue'
import FlavourRow from '@/components/flavour/FlavourRow.vue'
import { searchFlavours } from '@/lib/flavours'
import type { FlavourStrength, TastedFlavour } from '@/lib/flavours/tasted'

const props = defineProps<{
  query: string
  pick?: boolean
  picked?: readonly TastedFlavour[]
  active?: string | null
}>()
defineEmits<{ open: [key: string]; toggle: [key: string]; strength: [key: string, strength: FlavourStrength | null] }>()

const hits = computed(() => searchFlavours(props.query))
</script>

<template>
  <div data-testid="flavour-results">
    <p class="pb-2 text-sm text-muted-foreground" role="status">
      <template v-if="hits.length">{{ hits.length }} flavour{{ hits.length === 1 ? '' : 's' }} for "{{ query.trim() }}"</template>
      <template v-else>
        Nothing for "{{ query.trim() }}". Try one simple word, such as soap or fruit, or press "I can't name it".
      </template>
    </p>
    <FlavourRow
      v-for="{ flavour, via } in hits"
      :key="flavour.key"
      :flavour="flavour"
      :via="via"
      :pick="pick"
      :picked="picked?.find((one) => one.key === flavour.key)"
      :active="active === flavour.key"
      @open="$emit('open', $event)"
      @toggle="$emit('toggle', $event)"
      @strength="(key, strength) => $emit('strength', key, strength)"
    />
  </div>
</template>
