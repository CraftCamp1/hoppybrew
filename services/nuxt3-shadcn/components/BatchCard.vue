<script setup lang="ts">
import { plural } from '~/lib/plural'
import { computed } from 'vue'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import type { Batch } from '@/composables/useBatches'
import { batchLight } from '@/composables/beerLight'
import { daysInCurrentPhase } from '@/composables/useBatchPhase'
import BeverageTypeBadge from '@/components/BeverageTypeBadge.vue'
import { batchStatusWord } from '@/composables/useStatusColors'

const props = defineProps<{
  batch: Batch
  /**
   * Show what the batch makes (Beer, Cider, ...). The list turns it on only
   * while it holds more than one beverage type.
   */
  showBeverageType?: boolean
}>()

const emit = defineEmits(['edit', 'delete', 'filter-status'])

const { getBatchStatusColor } = useStatusColors()
const { formatDate } = useFormatters()

/**
 * Days in the current stage, on the one definition the app now has
 * (`composables/useBatchPhase.ts`), or null when there is no record of when
 * the stage started.
 *
 * What this replaced read `fermentation_start_date` -- a column that has never
 * existed -- and then fell through to `brew_date || created_at`, so the badge
 * printed the age of the *beer* rather than the time in the stage: 1,800-odd
 * "days in stage" on a batch archived in 2021, and the same number on a batch
 * in planning as on one in packaging. Null here, and the row is hidden rather
 * than showing 0 (found in the conditioning review).
 *
 * This card gets no workflow history -- the batch list loads 34 batches and
 * will not make 34 extra requests for a badge -- so a phase with no date
 * column shows nothing. That is the honest answer: the detail page, which does
 * load the history, is where the date comes from.
 */
const daysInStage = computed(() => daysInCurrentPhase(props.batch))

/**
 * The glass's colour: the batch's own recipe copy's colour, which the list
 * sends as `recipe.est_color` (`BatchRecipeRef`), on the SRM scale every
 * writer stores since #557 -- the scale `BeerGlass` takes, as on the recipe
 * pages. The card used to read `srm_color`, a field the API has never sent, so
 * every glass fell back to the pale default, a stout's too (#768).
 */
const glassSrm = computed(() => props.batch.recipe?.est_color ?? null)

// Format brew date
const formattedBrewDate = computed(() => {
  const dateString = props.batch.brew_date || props.batch.created_at
  return formatDate(dateString)
})

function handleEdit() {
  emit('edit', props.batch)
}

function handleStatusClick() {
  if (props.batch.status) emit('filter-status', props.batch.status)
}

function handleDelete() {
  emit('delete', props.batch)
}
</script>

<template>
  <Card class="flex flex-col h-full">
    <CardHeader class="rounded-t-lg px-4 pt-4 pb-2" :style="batchLight(glassSrm, batch.status)">
      <div class="flex items-start justify-between gap-2 min-w-0">
        <div class="flex items-center gap-2 flex-1 min-w-0">
          <BeerGlass :srm="glassSrm" :size="40" class="shrink-0" />
          <div class="min-w-0 flex-1">
            <CardTitle class="text-base line-clamp-2">{{
              batch.batch_name
            }}</CardTitle>
            <CardDescription class="text-xs space-y-0.5">
              <span v-if="batch.recipe?.name" class="block truncate">
                {{ batch.recipe.name
                }}<span v-if="batch.recipe?.style_name" class="text-muted-foreground/70">
                  · {{ batch.recipe.style_name }}</span>
              </span>
              <span v-if="batch.batch_number" class="block">
                Batch #{{ batch.batch_number }}
              </span>
              <!-- Who brewed it on this install (#444). -->
              <OwnerBadge :owner="batch.owner" class="text-xs" />
            </CardDescription>
          </div>
        </div>
      </div>
      <div class="flex items-center gap-2 mt-2">
        <Badge
          :class="getBatchStatusColor(batch.status)"
          class="text-xs cursor-pointer hover:opacity-80 transition-opacity"
          :title="batch.status ? `Filter by ${batchStatusWord(batch.status)}` : undefined"
          @click.stop="handleStatusClick"
        >
          {{ batch.status ? batchStatusWord(batch.status) : 'N/A' }}
        </Badge>
        <BeverageTypeBadge v-if="showBeverageType" :type="batch.beverage_type" />
        <span class="text-xs text-muted-foreground">
          {{ batch.batch_size }} L
        </span>
      </div>
    </CardHeader>

    <CardContent class="px-4 py-3 flex-1">
      <div class="space-y-2 text-sm">
        <div class="flex justify-between">
          <span class="text-muted-foreground">Brew Date:</span>
          <span class="font-medium">{{ formattedBrewDate }}</span>
        </div>
        <!-- Hidden rather than "0 days": a batch whose stage has no recorded
             start has not been in it for no days. -->
        <div v-if="daysInStage !== null" class="flex justify-between">
          <span class="text-muted-foreground">Days in Stage:</span>
          <span class="font-medium" data-testid="batch-card-days">
            {{ plural(daysInStage, 'day') }}
          </span>
        </div>
        <div v-if="batch.og" class="flex justify-between">
          <span class="text-muted-foreground">OG:</span>
          <span class="font-medium">{{ batch.og.toFixed(3) }}</span>
        </div>
        <div v-if="batch.fg" class="flex justify-between">
          <span class="text-muted-foreground">FG:</span>
          <span class="font-medium">{{ batch.fg.toFixed(3) }}</span>
        </div>
        <div v-if="batch.abv" class="flex justify-between">
          <span class="text-muted-foreground">ABV:</span>
          <span class="font-medium">{{ batch.abv.toFixed(1) }}%</span>
        </div>
        <div v-if="batch.ibu" class="flex justify-between">
          <span class="text-muted-foreground">IBU:</span>
          <span class="font-medium">{{ batch.ibu.toFixed(0) }}</span>
        </div>
      </div>
    </CardContent>

    <CardFooter class="flex gap-2 py-3 px-4 border-t">
      <Button variant="ghost" size="sm" class="flex-1" @click="handleEdit">
        <Icon name="mdi:eye" class="mr-1 h-4 w-4" />
        View Details
      </Button>
      <Button
        variant="outline"
        size="sm"
        class="text-destructive hover:text-destructive"
        @click="handleDelete"
      >
        <Icon name="mdi:delete" class="h-4 w-4" />
      </Button>
    </CardFooter>
  </Card>
</template>
