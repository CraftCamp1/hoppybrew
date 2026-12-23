<script setup lang="ts">
/**
 * Choosing the flavours of a tasting: search, the list or the questions, with
 * a tick box on each flavour. Used inside the tasting sheet.
 *
 * `v-model` is the list of flavours, in the order they were picked, each with
 * how strong it was. A key this version does not know stays in it untouched.
 */
import { ref } from 'vue'
import { Icon } from '#components'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import FlavourCardDialog from '@/components/flavour/FlavourCardDialog.vue'
import FlavourFinder from '@/components/flavour/FlavourFinder.vue'
import FlavourList from '@/components/flavour/FlavourList.vue'
import FlavourResults from '@/components/flavour/FlavourResults.vue'
import type { FlavourStrength, TastedFlavour } from '@/lib/flavours/tasted'

const picked = defineModel<TastedFlavour[]>({ required: true })

const search = ref('')
const finding = ref(false)
const opened = ref<string | null>(null)

const toggle = (key: string) => {
  picked.value = picked.value.some((one) => one.key === key)
    ? picked.value.filter((one) => one.key !== key)
    : [...picked.value, { key, strength: null }]
}
const setStrength = (key: string, strength: FlavourStrength | null) => {
  picked.value = picked.value.map((one) => (one.key === key ? { key, strength } : one))
}
</script>

<template>
  <div class="space-y-4" data-testid="flavour-picker">
    <div class="flex flex-col gap-2 sm:flex-row">
      <div class="relative flex-1">
        <Icon name="lucide:search" class="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" aria-hidden="true" />
        <Input
          v-model="search"
          type="search"
          class="h-11 pl-10"
          placeholder="Butter, soap, banana..."
          aria-label="Search flavours"
          data-testid="flavour-search"
        />
      </div>
      <Button v-if="!finding" type="button" variant="outline" class="h-11" data-testid="open-finder" @click="finding = true; search = ''">
        <Icon name="lucide:circle-help" class="mr-2 h-4 w-4" aria-hidden="true" />
        I can't name it
      </Button>
    </div>

    <FlavourResults v-if="search.trim()" :query="search" pick :picked="picked" @open="opened = $event" @toggle="toggle" @strength="setStrength" />
    <FlavourFinder v-else-if="finding" pick :picked="picked" @open="opened = $event" @toggle="toggle" @strength="setStrength" @close="finding = false" />
    <FlavourList v-else pick :picked="picked" @open="opened = $event" @toggle="toggle" @strength="setStrength" />

    <FlavourCardDialog v-model:flavour="opened" />
  </div>
</template>
