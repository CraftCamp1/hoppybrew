<template>
  <!--
    Sticky under the phone's one-line app bar (48px, `top-12`); on a desktop
    the sidebar is beside it, so it sticks to the very top. Scrolled down it
    folds to one line -- back, name, status, menu -- so it holds about 48px
    of the screen instead of about 100 (owner's request, 9 Dec 2026).
    On a short screen (at most 500px tall: a phone held sideways) it is not
    sticky and scrolls away with the page, as the stock count's filter bar
    does, so the phase under it gets those 49px back (#716). The charts that
    fit themselves under the sticky bars read `--batch-sticky-bars`
    (assets/css/tailwind.css), which drops the header at the same height.
  -->
  <div
    class="bg-background border-b sticky top-12 lg:top-0 [@media(max-height:500px)]:static z-20"
    :data-compact="compact ? 'true' : 'false'"
    :style="batchLight(batch.recipe?.est_color, batch.status)"
    data-testid="batch-header"
  >
    <!-- Main Header Row -->
    <div
      class="flex items-center justify-between px-4 transition-[padding] duration-150"
      :class="compact ? 'py-1' : 'py-3'"
    >
      <!-- Left: Back + Batch Info -->
      <div class="flex items-center gap-4 min-w-0 flex-1">
        <Button
          variant="ghost"
          size="icon"
          class="shrink-0"
          :class="compact ? 'h-8 w-8' : ''"
          aria-label="Back to batches"
          @click="$router.push('/batches')"
        >
          <Icon name="mdi:arrow-left" class="h-5 w-5" />
        </Button>
        <div class="min-w-0 flex-1">
          <div class="flex items-center gap-2 min-w-0">
            <!--
              Not `batch.batch_name` directly: the Brewfather import called 31
              of live's 34 batches "Batch", so that is what this page was
              titled for almost every beer in it. Falls back through the one
              helper the archive confirmation also uses, so "what counts as a
              real batch name" is defined once.
            -->
            <h1
              class="font-bold truncate"
              :class="compact ? 'text-base' : 'text-xl'"
              data-testid="batch-header-title"
            >
              {{ title }}
            </h1>
            <Badge
              :class="getBatchStatusColor(batch.status)"
              class="text-xs shrink-0"
            >
              {{ formatStatus(batch.status) }}
            </Badge>
            <!-- What the batch makes, when it is not a beer (lib/beverageTypes.ts):
                 beside nothing but beer the badge would say nothing. -->
            <BeverageTypeBadge
              v-if="showBeverageType"
              :type="batch.beverage_type"
              class="shrink-0"
            />
          </div>
          <!--
            The recipe is dropped here when the title above already fell back
            to it, rather than printed twice on a 390px-wide line.
          -->
          <p v-if="!compact" class="text-sm text-muted-foreground truncate" data-testid="batch-header-subtitle">
            <span v-if="batch.recipe?.name && !titleIsRecipe">{{ batch.recipe.name }} • </span>
            Batch #{{ batch.batch_number }} • {{ batch.batch_size }}L
          </p>
          <!-- Who brewed it (#444). Not `batch.brewer`, which is free text
               carried over from the import; this is the account. -->
          <div v-if="!compact" class="mt-1 flex flex-wrap items-center gap-2" data-testid="batch-header-owner">
            <OwnerBadge :owner="batch.owner" show-label />
            <OwnerReassign
              v-if="isAdmin"
              kind="batch"
              :owner-id="batch.owner_id"
              :on-assign="assignOwner"
            />
          </div>
        </div>
      </div>

      <!-- Right: Quick Action Buttons + Menu -->
      <div class="flex items-center gap-2 shrink-0">
        <!-- All quick actions live in this single menu (buttons removed to
             de-clutter the header on mobile). -->
        <DropdownMenu>
          <DropdownMenuTrigger as-child>
            <Button
              ref="menuButton"
              variant="ghost"
              size="icon"
              :class="compact ? 'h-8 w-8' : ''"
              aria-label="Batch actions"
            >
              <Icon name="mdi:dots-vertical" class="h-5 w-5" />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" class="w-56" @close-auto-focus="returnFocus">
            <DropdownMenuLabel>Batch Actions</DropdownMenuLabel>
            <DropdownMenuSeparator />
            <DropdownMenuItem @click="$emit('open-schedule')">
              <Icon name="mdi:calendar" class="mr-2 h-4 w-4" />
              Schedule
            </DropdownMenuItem>
            <DropdownMenuItem @click="$emit('open-notes')">
              <Icon name="mdi:note-text" class="mr-2 h-4 w-4" />
              Notes
            </DropdownMenuItem>
            <!-- A viewer takes nothing from stock. -->
            <DropdownMenuItem v-if="canWrite" @click="$emit('open-stock')">
              <Icon name="mdi:package-variant" class="mr-2 h-4 w-4" />
              Stock for this batch
            </DropdownMenuItem>
            <DropdownMenuSeparator />
            <DropdownMenuItem @click="printBrewSheet">
              <Icon name="mdi:printer" class="mr-2 h-4 w-4" />
              Print Brew Sheet
            </DropdownMenuItem>
            <DropdownMenuItem @click="exportData">
              <Icon name="mdi:download" class="mr-2 h-4 w-4" />
              Export Data
            </DropdownMenuItem>
            <DropdownMenuItem @click="$emit('duplicate')">
              <Icon name="mdi:content-copy" class="mr-2 h-4 w-4" />
              Duplicate Batch
            </DropdownMenuItem>
            <DropdownMenuItem @click="$emit('edit')">
              <Icon name="mdi:pencil" class="mr-2 h-4 w-4" />
              Edit Batch Details
            </DropdownMenuItem>
            <!-- Not offered to a viewer, whose delete the API refuses (#497). -->
            <template v-if="canWrite">
              <DropdownMenuSeparator />
              <DropdownMenuItem
                class="text-destructive focus:text-destructive"
                @click="$emit('delete')"
              >
                <Icon name="mdi:delete" class="mr-2 h-4 w-4" />
                Delete Batch
              </DropdownMenuItem>
            </template>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    </div>

  </div>
</template>

<script setup lang="ts">
import { batchLight } from '@/composables/beerLight'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useMediaQuery } from '@vueuse/core'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { Icon } from '#components'
import { batchDisplayName, titleIsRecipeName } from '@/composables/useBatchLabel'
import { nextCompact } from '@/composables/useSidebar'
import type { Batch, BatchStatus } from '@/composables/useBatches'
import BeverageTypeBadge from '@/components/BeverageTypeBadge.vue'
import { DEFAULT_BEVERAGE_TYPE, beverageTypeOf } from '@/lib/beverageTypes'
import { tx } from '@/lib/translate'

const props = defineProps<{
  batch: Batch
  currentPhase: string
}>()

/** See `useBatchLabel`: the brewer's name, else the recipe, else "Batch #N". */
const title = computed(() => batchDisplayName(props.batch) ?? tx('Batch'))
const showBeverageType = computed(
  () => beverageTypeOf(props.batch.beverage_type) !== DEFAULT_BEVERAGE_TYPE
)
const titleIsRecipe = computed(() => titleIsRecipeName(props.batch))

const emit = defineEmits<{
  'phase-change': [phase: BatchStatus]
  'open-schedule': []
  'open-notes': []
  'open-stock': []
  'edit': []
  'duplicate': []
  'delete': []
  /** The owner changed; the page refetches rather than patching locally. */
  'owner-changed': []
}>()

const { getBatchStatusColor } = useStatusColors()

// One line once the page is scrolled; full again near the top. `nextCompact`
// has a gap between the two thresholds so the header's own change in height
// cannot flip it back and forth.
// Not on a short screen, where the header is not sticky (#716): scrolled off
// the top, folding would only shrink it out of sight and pull the page up.
const shortScreen = useMediaQuery('(max-height: 500px)')
const compact = ref(false)
function onScroll() {
  compact.value = !shortScreen.value && nextCompact(compact.value, window.scrollY)
}
// Turning the phone changes the screen's height, not always the scroll.
watch(shortScreen, onScroll)

// Closed, the menu hands focus back to its button, but without scrolling to
// it: on a short screen the header has scrolled away, and the browser
// scrolled back up to it, undoing "Schedule"'s jump to its card (#716).
const menuButton = ref<{ $el: HTMLElement } | null>(null)
function returnFocus(event: Event) {
  event.preventDefault()
  menuButton.value?.$el.focus({ preventScroll: true })
}
onMounted(() => {
  window.addEventListener('scroll', onScroll, { passive: true })
  onScroll()
})
onBeforeUnmount(() => {
  window.removeEventListener('scroll', onScroll)
})

// Who brewed this batch (#444). The reassign control is admin-only here and
// refused again by `require_admin` on the server.
// Delete is for a brewer or an admin (#497); a viewer only reads.
const { isAdmin, canWrite, load: loadCurrentUser } = useCurrentUser()
// Cached after the first call (the sidebar usually made it), so this costs no
// request; it only makes sure the menu is not waiting on another component.
onMounted(() => {
  loadCurrentUser()
})
const { setBatchOwner } = useOwner()

async function assignOwner(ownerId: number | null) {
  await setBatchOwner(props.batch.id, ownerId)
  // Refetch rather than patch: the server also moves the batch's recipe
  // snapshot, so the page holds more stale state than just this one field.
  emit('owner-changed')
}

const formatStatus = (status: string) => {
  if (!status) return 'N/A'
  return tx(status.replace(/_/g, ' ').replace(/\b\w/g, (l) => l.toUpperCase()))
}

const printBrewSheet = () => {
  window.print()
}

const exportData = () => {
  // Export batch data as JSON
  const dataStr = JSON.stringify(props.batch, null, 2)
  const blob = new Blob([dataStr], { type: 'application/json' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = `batch-${props.batch.batch_number}-${props.batch.batch_name}.json`
  link.click()
  URL.revokeObjectURL(url)
}
</script>
