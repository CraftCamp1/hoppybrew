<script setup lang="ts">
/**
 * Library - Flavour Wheel: learn to name what you taste.
 *
 * One set of flavours (lib/flavours), four ways in: the wheel, the same thing
 * as a list, a search box that knows everyday words, and a few questions for
 * "I can't name it". On a wide screen the card opens beside them; on a narrow
 * one it opens over the page.
 *
 * The open card is in the URL (`?flavour=soapy`), so it can be linked to. A
 * phone starts with the list, where every name is readable; the choice is
 * remembered.
 *
 * Nothing here is fetched: the content is part of the app and works offline.
 */
import { computed, ref } from 'vue'
import { useMediaQuery } from '@vueuse/core'
import { Icon } from '#components'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import FlavourCard from '@/components/flavour/FlavourCard.vue'
import FlavourCardDialog from '@/components/flavour/FlavourCardDialog.vue'
import FlavourFinder from '@/components/flavour/FlavourFinder.vue'
import FlavourList from '@/components/flavour/FlavourList.vue'
import FlavourResults from '@/components/flavour/FlavourResults.vue'
import FlavourWheel from '@/components/flavour/FlavourWheel.vue'
import ListPageHeader from '@/components/list/ListPageHeader.vue'
import ListToolbar from '@/components/list/ListToolbar.vue'
import ListViewToggle from '@/components/list/ListViewToggle.vue'
import type { ListViewOption } from '@/components/list/listViewOptions'
import { useViewMode } from '@/composables/useViewMode'
import { FLAVOURS, flavourByKey } from '@/lib/flavours'
import { tx } from '@/lib/translate'

definePageMeta({ layout: 'default' })

type View = 'wheel' | 'list'
const VIEWS: ListViewOption<View>[] = [
  { value: 'wheel', icon: 'lucide:chart-pie', label: tx('Wheel') },
  { value: 'list', icon: 'lucide:list', label: tx('List') },
]

const roomy = useMediaQuery('(min-width: 640px)')
/** Wide enough for the card beside the wheel. */
const wide = useMediaQuery('(min-width: 1024px)')
const view = useViewMode<View>('flavours', roomy.value ? 'wheel' : 'list', ['wheel', 'list'])

const search = ref('')
const finding = ref(false)
const zoom = ref<string | null>(null)

const route = useRoute()
const router = useRouter()
const selected = computed<string | null>({
  get: () => {
    const key = route.query.flavour
    return flavourByKey(Array.isArray(key) ? key[0] : key)?.key ?? null
  },
  set: (key) => {
    const { flavour: _old, ...rest } = route.query
    router.replace({ query: key ? { ...rest, flavour: key } : rest })
  },
})
const flavour = computed(() => flavourByKey(selected.value))
const overlay = computed({
  get: () => (wide.value ? null : selected.value),
  set: (key) => {
    selected.value = key
  },
})
const select = (key: string) => {
  selected.value = key
}
</script>

<template>
  <div class="mx-auto w-full max-w-7xl space-y-4 p-4 sm:p-6">
    <ListPageHeader title="Flavour Wheel" icon="lucide:chart-pie">
      <template #meta>
        <p class="text-sm text-muted-foreground">
          Learn to name what you taste in beer and cider, where it comes from, and what to do if it should not be there.
        </p>
      </template>
    </ListPageHeader>

    <ListToolbar v-model:search="search" placeholder="Butter, soap, nail polish, banana..." search-label="Search flavours">
      <template #end>
        <Button
          type="button"
          variant="outline"
          class="flex-1 sm:flex-none"
          :aria-pressed="finding"
          data-testid="open-finder"
          @click="finding = !finding; search = ''"
        >
          <Icon name="lucide:circle-help" class="mr-2 h-4 w-4" aria-hidden="true" />
          I can't name it
        </Button>
        <ListViewToggle v-model="view" :options="VIEWS" />
      </template>
    </ListToolbar>

    <div class="grid items-start gap-4 lg:grid-cols-[minmax(0,1fr)_22rem] xl:grid-cols-[minmax(0,1fr)_24rem]">
      <Card>
        <CardContent class="p-2 sm:p-4">
          <FlavourResults v-if="search.trim()" :query="search" :active="selected" @open="select" />
          <FlavourFinder v-else-if="finding" :active="selected" @open="select" @close="finding = false" />
          <FlavourWheel v-else-if="view === 'wheel'" v-model:zoom="zoom" :selected="selected" @select="select" />
          <FlavourList v-else :active="selected" @open="select" />
        </CardContent>
      </Card>

      <!-- The card, beside the wheel and always in sight. -->
      <aside v-if="wide" class="sticky top-4 max-h-[calc(100dvh-6rem)] overflow-y-auto" aria-live="polite" data-testid="flavour-panel">
        <Card>
          <template v-if="flavour">
            <CardHeader class="flex-row items-start justify-between gap-2 space-y-0 p-4 pb-2">
              <CardTitle class="text-lg">{{ flavour.name }}</CardTitle>
              <Button type="button" variant="ghost" size="icon" class="-mr-2 -mt-2 h-8 w-8 shrink-0" aria-label="Close this card" @click="selected = null">
                <Icon name="lucide:x" class="h-4 w-4" aria-hidden="true" />
              </Button>
            </CardHeader>
            <CardContent class="p-4 pt-0">
              <FlavourCard :flavour="flavour" @open="select" />
            </CardContent>
          </template>
          <CardContent v-else class="space-y-3 p-4 text-sm" data-testid="flavour-intro">
            <h2 class="text-base font-semibold">How to use it</h2>
            <p>There are {{ FLAVOURS.length }} flavours. Pick one, and its card opens here.</p>
            <ol class="list-decimal space-y-2 pl-5 marker:text-muted-foreground">
              <li>Pour a small glass. Let it warm up for a few minutes: ice-cold beer hides its flavours.</li>
              <li>Smell it first. Most of what we call taste is smell.</li>
              <li>Take a sip, swallow, and breathe out through your nose.</li>
              <li>Start in the middle of the wheel, and move outwards until a word fits.</li>
            </ol>
            <p class="text-muted-foreground">Nobody is born with this. Smelling real butter, cloves or a green apple next to your glass is good practice.</p>
          </CardContent>
        </Card>
      </aside>
    </div>

    <FlavourCardDialog v-model:flavour="overlay" />
  </div>
</template>
