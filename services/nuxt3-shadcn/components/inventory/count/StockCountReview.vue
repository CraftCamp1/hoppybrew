<script setup lang="ts">
/**
 * The stock count's review step: what will change, the date and the note,
 * why it cannot be saved (a viewer) or why it was not (the API's answer),
 * and Back / Save. The date and note are the page's (v-model). Extracted
 * from pages/inventory/count.vue (#66).
 */
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Label } from '@/components/ui/label'
import { formatCountNumber, localDateInput, type StockCountProgress, type StockCountRow } from '@/composables/stockCount'
import {
  STOCK_COUNT_CONTROL as control,
  STOCK_COUNT_DOWN_TONE as downTone,
  STOCK_COUNT_ROW_TONE as rowTone,
  STOCK_COUNT_UP_TONE as upTone,
  formatCountChange as difference,
  formatCountQuantity as quantity,
} from '@/composables/stockCountView'

defineProps<{
  changedRows: StockCountRow[]
  progress: StockCountProgress
  readOnly: boolean
  saving: boolean
  saveError: string | null
}>()

const countDate = defineModel<string>('countDate', { required: true })
const note = defineModel<string>('note', { required: true })

const emit = defineEmits<{ refresh: []; back: []; save: [] }>()

const today = () => localDateInput(new Date())
</script>

<template>
  <section class="space-y-4" data-testid="count-review-step">
    <div>
      <h2 class="text-lg font-semibold">Review before saving</h2>
      <p class="mt-1 text-sm text-muted-foreground" data-testid="count-review-summary">
        <span class="font-medium text-foreground">{{ changedRows.length }}</span> {{ changedRows.length === 1 ? 'item changes' : 'items change' }}. <span class="font-medium text-foreground">{{ progress.same }}</span> counted and already right. <span class="font-medium text-foreground">{{ progress.uncounted }}</span> not counted, left as
        {{ progress.uncounted === 1 ? 'it is' : 'they are' }}.
      </p>
    </div>

    <Card v-if="changedRows.length === 0">
      <CardContent class="py-6 text-center text-sm">Everything you counted matches the app, so saving changes nothing.</CardContent>
    </Card>
    <ul v-else class="space-y-2">
      <li v-for="row in changedRows" :key="row.id" class="flex items-center justify-between gap-3 rounded-lg border p-3" :class="rowTone[row.status]" :data-testid="`review-row-${row.id}`" :data-status="row.status">
        <div class="min-w-0">
          <p class="break-words font-medium leading-snug">{{ row.name }}</p>
          <p class="text-sm tabular-nums text-muted-foreground">
            {{ formatCountNumber(row.onHand) }} → <span class="font-semibold text-foreground">{{ quantity(row.counted, row.unit) }}</span>
          </p>
        </div>
        <span class="inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-full px-2.5 py-1 text-sm font-semibold tabular-nums" :class="row.status === 'up' ? upTone : downTone">
          <Icon v-if="row.status === 'up'" name="lucide:trending-up" class="h-4 w-4" />
          <Icon v-else name="lucide:trending-down" class="h-4 w-4" />
          {{ difference(row) }}
        </span>
      </li>
    </ul>

    <div class="grid gap-4 sm:grid-cols-[12rem_minmax(0,1fr)]">
      <div>
        <Label for="count-date">Counted on</Label>
        <input id="count-date" v-model="countDate" type="date" :max="today()" :class="[control, 'mt-1 w-full px-3']" data-testid="count-date" />
      </div>
      <div>
        <Label for="count-note">Note (optional)</Label>
        <input id="count-note" v-model="note" type="text" maxlength="500" placeholder="e.g. after the winter clear-out" :class="[control, 'mt-1 w-full px-3']" data-testid="count-note" />
      </div>
    </div>

    <Alert v-if="readOnly">
      <Icon name="lucide:triangle-alert" class="h-4 w-4" />
      <AlertTitle>Read-only account</AlertTitle>
      <AlertDescription>A viewer cannot save a stock count.</AlertDescription>
    </Alert>
    <Alert v-if="saveError" variant="destructive" data-testid="count-save-error">
      <Icon name="lucide:triangle-alert" class="h-4 w-4" />
      <AlertTitle>The count was not saved</AlertTitle>
      <AlertDescription>
        <p>{{ saveError }}</p>
        <p class="mt-1">Nothing was changed, and what you counted is still here.</p>
        <Button variant="outline" class="mt-3 h-11" @click="emit('refresh')">Reload the list and go back</Button>
      </AlertDescription>
    </Alert>
  </section>

  <div class="sticky bottom-0 z-20 -mx-4 mt-4 grid grid-cols-2 gap-2 border-t border-border bg-background px-4 pb-[max(0.75rem,env(safe-area-inset-bottom))] pt-3">
    <Button variant="outline" class="h-11" :disabled="saving" data-testid="count-back-to-count" @click="emit('back')">Back</Button>
    <Button class="h-11" :disabled="saving || readOnly" data-testid="count-save" @click="emit('save')">
      <Icon v-if="saving" name="lucide:loader-circle" class="mr-2 h-4 w-4 animate-spin" />
      {{ saving ? 'Saving' : changedRows.length === 0 ? 'Finish count' : 'Save count' }}
    </Button>
  </div>
</template>
