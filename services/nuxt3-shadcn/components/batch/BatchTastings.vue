<script setup lang="ts">
/**
 * The dated tastings of a batch, the latest first: the finished batch's
 * Tastings card and part of the conditioning page's Setup view.
 *
 * The latest is open and the others are a line each, so it is easy to see how
 * the drink developed without a wall of text. Tap one to open it. A viewer
 * reads them; `canEdit` adds the buttons.
 */
import { computed, onMounted, ref, watch } from 'vue'
import { Icon } from '#components'
import BatchTasteSheet from '@/components/batch/BatchTasteSheet.vue'
import FlavourChips from '@/components/flavour/FlavourChips.vue'
import { Button } from '@/components/ui/button'
import { useBatchTastings } from '@/composables/useBatchTastings'
import { tastedText } from '@/lib/flavours/tasted'
import { tastingDate, type Tasting } from '@/lib/tastings'

const props = defineProps<{
  batchId: number | string
  canEdit: boolean
  /** A heading above the list, for a place that has none of its own. */
  label?: string
}>()
const emit = defineEmits<{
  /** One was added, changed or deleted: the batch's own `taste_*` changed too. */
  changed: []
}>()

/** Shown before "Show all". */
const FEW = 4

const { tastings, latest, loaded, loadError, load } = useBatchTastings(() => props.batchId)
onMounted(load)
watch(() => props.batchId, load)

const all = ref(false)
const shown = computed(() => (all.value ? tastings.value : tastings.value.slice(0, FEW)))

/** The rows that were tapped: open instead of closed, or the other way round. */
const tapped = ref(new Set<number>())
const isOpen = ({ id }: Tasting) => tapped.value.has(id) !== (id === latest.value?.id)
function toggle({ id }: Tasting) {
  const next = new Set(tapped.value)
  if (!next.delete(id)) next.add(id)
  tapped.value = next
}

const summary = ({ flavours, notes }: Tasting) => flavours.map(tastedText).join(', ') || notes

const sheetOpen = ref(false)
const editing = ref<Tasting | null>(null)
function openSheet(tasting: Tasting | null) {
  editing.value = tasting
  sheetOpen.value = true
}
function onSaved() {
  // The latest is open again, whichever that is now.
  tapped.value = new Set()
  emit('changed')
}
</script>

<template>
  <div class="space-y-3" data-testid="batch-tastings">
    <p v-if="label && tastings.length" class="text-sm text-muted-foreground">{{ label }}</p>

    <ul v-if="tastings.length" class="divide-y divide-border border-y border-border" aria-label="Tastings">
      <li v-for="tasting in shown" :key="tasting.id" :data-testid="`tasting-${tasting.id}`">
        <button
          type="button"
          class="flex min-h-11 w-full items-center gap-3 py-2 text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          :aria-expanded="isOpen(tasting)"
          :aria-controls="`tasting-${tasting.id}-body`"
          data-testid="tasting-toggle"
          @click="toggle(tasting)"
        >
          <span class="min-w-0 flex-1">
            <span class="block text-sm font-medium">{{ tastingDate(tasting) }}</span>
            <span v-if="!isOpen(tasting) && summary(tasting)" class="block truncate text-xs text-muted-foreground">
              {{ summary(tasting) }}
            </span>
          </span>
          <span v-if="tasting.rating !== null" class="shrink-0 text-sm text-muted-foreground">
            <span class="font-semibold text-foreground">{{ tasting.rating }}</span> / 100
          </span>
          <Icon
            name="lucide:chevron-down"
            class="h-4 w-4 shrink-0 text-muted-foreground transition-transform motion-reduce:transition-none"
            :class="isOpen(tasting) ? 'rotate-180' : ''"
            aria-hidden="true"
          />
        </button>
        <div v-if="isOpen(tasting)" :id="`tasting-${tasting.id}-body`" class="space-y-2 pb-3">
          <FlavourChips v-if="tasting.flavours.length" :flavours="tasting.flavours" />
          <p v-if="tasting.notes" class="whitespace-pre-line text-sm" data-testid="tasting-notes">{{ tasting.notes }}</p>
          <Button
            v-if="canEdit"
            variant="ghost"
            size="sm"
            class="-ml-1 pointer-coarse:min-h-11"
            :aria-label="`Edit the tasting: ${tastingDate(tasting)}`"
            data-testid="edit-tasting"
            @click="openSheet(tasting)"
          >
            <Icon name="mdi:pencil" class="mr-2 h-4 w-4" aria-hidden="true" />
            Edit
          </Button>
        </div>
      </li>
    </ul>
    <!-- What to say when there is none; not before that is known. -->
    <slot v-else-if="loaded" name="empty" />

    <p v-if="loadError" class="text-sm text-destructive" role="alert" data-testid="tastings-error">
      {{ loadError }}
      <button type="button" class="underline underline-offset-2" @click="load">Try again</button>
    </p>

    <div v-if="canEdit || (!all && tastings.length > FEW)" class="flex flex-wrap gap-2">
      <Button
        v-if="canEdit"
        variant="outline"
        size="sm"
        class="pointer-coarse:min-h-11"
        data-testid="add-tasting"
        @click="openSheet(null)"
      >
        <Icon name="lucide:chart-pie" class="mr-2 h-4 w-4" aria-hidden="true" />
        Add a tasting
      </Button>
      <Button
        v-if="!all && tastings.length > FEW"
        variant="ghost"
        size="sm"
        class="pointer-coarse:min-h-11"
        data-testid="all-tastings"
        @click="all = true"
      >
        Show all {{ tastings.length }}
      </Button>
    </div>

    <BatchTasteSheet v-model:open="sheetOpen" :batch-id="batchId" :tasting="editing" @saved="onSaved" />
  </div>
</template>
