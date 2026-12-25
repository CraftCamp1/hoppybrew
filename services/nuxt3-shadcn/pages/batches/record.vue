<script setup lang="ts">
/**
 * The yearly record: a sheet to print with every batch of one year and its
 * litres. Some countries ask home brewers for such a list. HoppyBrew gives the
 * figures and does not say what the law wants (lib/brewRecord.ts).
 */
import { computed, onMounted, ref } from 'vue'
import { Button } from '@/components/ui/button'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { useBeverageTypeFilter } from '@/composables/useBeverageTypeFilter'
import { recordRows, recordTotal, recordYears } from '@/lib/brewRecord'
import { BEVERAGE_TYPE_DEFINITIONS } from '@/lib/beverageTypes'
import { formatDate } from '@/lib/dates'
import { plural } from '@/lib/plural'
import { tx, uiLocale } from '@/lib/translate'

const { batches, loading, error, fetchAll } = useBatches()
onMounted(() => fetchAll())

const years = computed(() => recordYears(batches.value))
const chosen = ref<string | null>(null)
const year = computed({
  get: () => (chosen.value && years.value.includes(Number(chosen.value)) ? chosen.value : String(years.value[0])),
  set: (value: string) => {
    chosen.value = value
  },
})

// Beer and cider can fall under different rules, so one can be printed alone.
const inYear = computed(() => {
  const ids = new Set(recordRows(batches.value, Number(year.value)).map((row) => row.id))
  return batches.value.filter((batch) => ids.has(batch.id))
})
const { selected, visible, options, apply } = useBeverageTypeFilter('brew-record', () => inYear.value)

const rows = computed(() => recordRows(apply(inYear.value), Number(year.value)))
const total = computed(() => recordTotal(rows.value))
const mixed = computed(() => new Set(rows.value.map((row) => row.type)).size > 1)
const anyPlanned = computed(() => rows.value.some((row) => row.planned))

const litres = (value: number) =>
  new Intl.NumberFormat(uiLocale(), { minimumFractionDigits: 1, maximumFractionDigits: 1 }).format(value)

const print = () => window.print()
</script>

<template>
  <div class="mx-auto max-w-3xl space-y-6">
    <header class="space-y-4 print:hidden">
      <NuxtLink to="/batches" class="inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground pointer-coarse:min-h-10">
        <Icon name="lucide:chevron-left" class="h-4 w-4" />
        Batches
      </NuxtLink>
      <div>
        <h1 class="text-2xl font-bold">Yearly record</h1>
        <p class="text-muted-foreground">
          What you brewed in a year, in litres, to print and keep. Some countries ask home brewers for a list like
          this. Your customs office can tell you what yours has to show.
        </p>
      </div>
      <div class="flex flex-wrap items-center gap-3">
        <Select v-model="year">
          <SelectTrigger class="w-full sm:w-28" aria-label="Year" data-testid="record-year"><SelectValue /></SelectTrigger>
          <SelectContent>
            <SelectItem v-for="option in years" :key="option" :value="String(option)">{{ option }}</SelectItem>
          </SelectContent>
        </Select>
        <Select v-if="visible" v-model="selected">
          <SelectTrigger class="w-full sm:w-44" aria-label="Beverage" data-testid="record-beverage"><SelectValue /></SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All beverages</SelectItem>
            <SelectItem v-for="option in options" :key="option.value" :value="option.value">{{ option.label }}</SelectItem>
          </SelectContent>
        </Select>
        <Button :disabled="!rows.length" data-testid="record-print" @click="print">
          <Icon name="lucide:printer" class="mr-2 h-4 w-4" />
          Print
        </Button>
      </div>
    </header>

    <p v-if="loading" class="text-muted-foreground print:hidden">Loading batches…</p>
    <p v-else-if="error" class="text-destructive print:hidden" role="alert">{{ error }}</p>
    <p v-else-if="!rows.length" class="text-muted-foreground print:hidden">Nothing was brewed in {{ year }}.</p>

    <!-- On paper: black on white in dark mode too, and nothing but this. -->
    <section
      v-else
      class="space-y-6 rounded-lg border bg-card p-4 text-card-foreground sm:p-8 print:rounded-none print:border-0 print:bg-white print:p-0 print:text-black"
      data-testid="record-sheet"
    >
      <h2 class="text-xl font-semibold">Brewed at home in {{ year }}</h2>
      <dl class="grid grid-cols-[auto_1fr] items-end gap-x-3 gap-y-4 text-sm">
        <dt>{{ tx('Name##person') }}</dt>
        <dd class="border-b border-muted-foreground print:border-black">&nbsp;</dd>
        <dt>Address</dt>
        <dd class="border-b border-muted-foreground print:border-black">&nbsp;</dd>
        <template v-if="!mixed">
          <dt>Beverage</dt>
          <dd data-testid="record-only-beverage">{{ BEVERAGE_TYPE_DEFINITIONS[rows[0]!.type].label }}</dd>
        </template>
      </dl>

      <table class="w-full border-collapse text-sm">
        <thead>
          <tr class="border-b border-current text-left align-bottom">
            <th scope="col" class="py-2 pr-3 font-semibold">{{ tx('No.##number') }}</th>
            <th scope="col" class="py-2 pr-3 font-semibold">{{ tx('Brewed on##date') }}</th>
            <th scope="col" class="py-2 pr-3 font-semibold">Batch</th>
            <th v-if="mixed" scope="col" class="py-2 pr-3 font-semibold">Beverage</th>
            <th scope="col" class="py-2 text-right font-semibold">Litres</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(row, index) in rows" :key="row.id" class="break-inside-avoid border-b">
            <td class="py-2 pr-3 tabular-nums">{{ index + 1 }}</td>
            <td class="whitespace-nowrap py-2 pr-3">{{ formatDate(row.brewedOn) }}</td>
            <td class="break-words py-2 pr-3">{{ row.name }}</td>
            <td v-if="mixed" class="py-2 pr-3">{{ BEVERAGE_TYPE_DEFINITIONS[row.type].label }}</td>
            <td class="whitespace-nowrap py-2 text-right tabular-nums">{{ litres(row.litres) }}{{ row.planned ? ' *' : '' }}</td>
          </tr>
        </tbody>
        <tfoot>
          <tr class="border-t-2 border-current font-semibold">
            <td :colspan="mixed ? 4 : 3" class="py-2 pr-3">Total, {{ plural(rows.length, 'batch', 'batches') }}</td>
            <td class="whitespace-nowrap py-2 text-right tabular-nums" data-testid="record-total">{{ litres(total) }}</td>
          </tr>
        </tfoot>
      </table>

      <p v-if="anyPlanned" class="text-xs">
        * Planned size, not measured.
        <span class="print:hidden">Fill in the volume in the fermenter or the packaged volume on the batch, and it is used here.</span>
      </p>

      <dl class="grid grid-cols-[auto_1fr_auto_1fr] items-end gap-3 pt-6 text-sm">
        <dt>Date</dt>
        <dd class="border-b border-muted-foreground print:border-black">&nbsp;</dd>
        <dt>Signature</dt>
        <dd class="border-b border-muted-foreground print:border-black">&nbsp;</dd>
      </dl>
    </section>
  </div>
</template>
