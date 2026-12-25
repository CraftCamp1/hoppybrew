<script setup lang="ts">
/**
 * The key figures: year to date, next beer ready, hitting the plan, stock.
 *
 * Every figure that rests on measured batches says how many ("1 batch"), and a
 * figure with nothing behind it says "no data yet" instead of 0. Batch 34 is
 * the first batch with measured actuals; an average of one must look like one.
 *
 * Efficiency is the brewhouse efficiency the brews measured (#457: the OG,
 * the litres into the fermenter and the grain bill, derived on read as each
 * batch's `brew_losses`), labelled as the planner's equipment card labels it:
 * "measured over N brews". Until a brew has measured it there is no figure,
 * as before, and the label says what it takes to get one.
 */
import { computed } from 'vue'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import Sparkline from '@/components/dashboard/Sparkline.vue'
import type { Comparison, DashboardFigures, FiguresOfType } from '@/composables/useDashboardSummary'
import { lossSourceLabel } from '@/composables/useBatchEquipmentSelection'
import { beverageNoun, isWortBased } from '@/lib/beverageTypes'
import { formatShortDate } from '@/lib/dates'
import { tx, uiLocale } from '@/lib/translate'

const props = defineProps<{ figures: DashboardFigures }>()
const f = computed(() => props.figures)

const monthPoints = computed(() =>
  f.value.litres_by_month.map((value, month) => ({
    time: Date.UTC(f.value.year, month, 15),
    value,
  }))
)

const sample = (n: number) => tx('{0} batch{1}', [n, n === 1 ? '' : 'es'])

function delta(c: Comparison, digits: number, unit = ''): string {
  if (c.mean_delta == null) return tx('no data yet')
  const sign = c.mean_delta > 0 ? '+' : c.mean_delta < 0 ? '−' : '±'
  return tx('{0}{1}{2} vs plan', [sign, Math.abs(c.mean_delta).toFixed(digits), unit])
}

const measuredEfficiency = computed(() => {
  const { mean_pct: pct, sample_size: brews } = f.value.efficiency
  return pct != null && brews > 0
    ? { pct, label: lossSourceLabel({ source: 'measured', brews }) }
    : null
})

/**
 * The figures per beverage type, once more than one has been brewed
 * (docs/beverage-types.md): a cider's attenuation and its distance from the
 * plan are not a beer's, and one mean over both says nothing about either.
 * Empty for a brewery of one type, whose card is the totals as before.
 */
const byType = computed<FiguresOfType[]>(() => f.value.by_type ?? [])
type TargetFigures = Pick<FiguresOfType, 'og' | 'fg' | 'volume' | 'attenuation'>
const targetGroups = computed<
  { key: string; label: string | null; figures: TargetFigures; efficiency: boolean }[]
>(() =>
  byType.value.length
    ? byType.value.map((type) => ({
        key: type.beverage_type,
        label: type.label,
        figures: type,
        // The brewhouse efficiency is a mash's: with the drink made from wort.
        efficiency: isWortBased(type.beverage_type),
      }))
    : [{ key: '', label: null, figures: f.value, efficiency: true }]
)

/** "Next beer ready", "Next cider ready": the next batch's own drink. */
const nextReadyTitle = computed(() => tx('Next {0} ready', [beverageNoun(f.value.next_ready?.beverage_type)]))

const money = (value: number | null) =>
  value == null ? '—' : value.toLocaleString(uiLocale(), { style: 'currency', currency: 'EUR' })

const readyDate = computed(() =>
  f.value.next_ready ? formatShortDate(f.value.next_ready.date) : null
)
</script>

<template>
  <div class="grid grid-cols-1 gap-ha-sm sm:grid-cols-2 xl:grid-cols-4" data-testid="key-figures">
    <Card>
      <CardHeader class="pb-1">
        <CardTitle class="text-sm font-medium text-muted-foreground">Brewed in {{ f.year }}</CardTitle>
      </CardHeader>
      <CardContent>
        <p class="text-2xl font-semibold text-good" data-testid="figure-litres">{{ f.litres_ytd }} L</p>
        <p class="text-xs text-muted-foreground">{{ sample(f.batches_ytd) }}</p>
        <p
          v-if="byType.length"
          class="text-xs text-muted-foreground"
          data-testid="figure-litres-by-type"
        >
          <template v-for="(type, at) in byType" :key="type.beverage_type">
            <template v-if="at"> · </template>{{ tx(type.label) }} {{ type.litres_ytd }} L ({{ type.batches_ytd }})
          </template>
        </p>
        <Sparkline
          class="mt-2"
          :points="monthPoints"
          :label="`Litres brewed per month in ${f.year}`"
          :decimals="0"
          unit=" L"
          :height="28"
          color-class="text-[hsl(var(--good))]"
        />
      </CardContent>
    </Card>

    <Card>
      <CardHeader class="pb-1">
        <CardTitle class="text-sm font-medium text-muted-foreground">{{ nextReadyTitle }}</CardTitle>
      </CardHeader>
      <CardContent data-testid="figure-next-ready">
        <template v-if="f.next_ready">
          <p class="text-2xl font-semibold text-stage-conditioning">{{ readyDate }}</p>
          <p class="text-xs text-muted-foreground">
            <NuxtLink :to="`/batches/${f.next_ready.batch_id}`" class="hover:underline">{{ f.next_ready.batch_name }}</NuxtLink>
            · in {{ f.next_ready.days_until }} day{{ f.next_ready.days_until === 1 ? '' : 's' }}
          </p>
        </template>
        <template v-else>
          <p class="text-2xl font-semibold text-muted-foreground">—</p>
          <p class="text-xs text-muted-foreground">No ready date planned</p>
        </template>
      </CardContent>
    </Card>

    <Card>
      <CardHeader class="pb-1">
        <CardTitle class="text-sm font-medium text-muted-foreground">Hitting the plan</CardTitle>
      </CardHeader>
      <CardContent>
        <template v-for="(group, at) in targetGroups" :key="group.key">
          <p
            v-if="group.label"
            class="mb-1 text-xs font-medium uppercase tracking-wide text-muted-foreground"
            :class="at ? 'mt-3' : ''"
          >
            {{ tx(group.label) }}
          </p>
          <dl
            class="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-sm"
            :data-testid="group.key ? `figure-targets-${group.key}` : 'figure-targets'"
          >
            <dt class="text-muted-foreground">OG</dt>
            <dd>{{ delta(group.figures.og, 3) }} <span v-if="group.figures.og.sample_size" class="text-xs text-muted-foreground">· {{ sample(group.figures.og.sample_size) }}</span></dd>
            <dt class="text-muted-foreground">FG</dt>
            <dd>{{ delta(group.figures.fg, 3) }} <span v-if="group.figures.fg.sample_size" class="text-xs text-muted-foreground">· {{ sample(group.figures.fg.sample_size) }}</span></dd>
            <dt class="text-muted-foreground">Volume</dt>
            <dd>{{ delta(group.figures.volume, 1, ' L') }} <span v-if="group.figures.volume.sample_size" class="text-xs text-muted-foreground">· {{ sample(group.figures.volume.sample_size) }}</span></dd>
            <dt class="text-muted-foreground">Attenuation</dt>
            <dd>
              <template v-if="group.figures.attenuation.mean_pct != null">{{ group.figures.attenuation.mean_pct.toFixed(0) }}% <span class="text-xs text-muted-foreground">· {{ sample(group.figures.attenuation.sample_size) }}</span></template>
              <template v-else>no data yet</template>
            </dd>
            <template v-if="group.efficiency">
              <dt class="text-muted-foreground" title="Brewhouse efficiency: grain to fermenter">Efficiency</dt>
              <dd data-testid="figure-efficiency">
                <template v-if="measuredEfficiency">{{ measuredEfficiency.pct.toFixed(0) }}% <span class="text-xs text-muted-foreground">· {{ measuredEfficiency.label }}</span></template>
                <template v-else>no data yet <span class="text-xs text-muted-foreground">· not measured yet: needs a brew's OG and fermenter volume</span></template>
              </dd>
            </template>
          </dl>
        </template>
      </CardContent>
    </Card>

    <Card>
      <CardHeader class="pb-1">
        <CardTitle class="text-sm font-medium text-muted-foreground">Stock</CardTitle>
      </CardHeader>
      <CardContent>
        <dl class="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-sm" data-testid="figure-stock">
          <dt class="text-muted-foreground">Running low</dt>
          <dd>
            <!-- A 40px-high invisible hit area on a touch screen (#180); the row
                 itself keeps its height. -->
            <NuxtLink to="/inventory/manage" class="relative inline-block hover:underline pointer-coarse:after:absolute pointer-coarse:after:-inset-y-3 pointer-coarse:after:inset-x-0">{{ f.stock.low_stock_count ?? '—' }} item{{ f.stock.low_stock_count === 1 ? '' : 's' }}</NuxtLink>
          </dd>
          <dt class="text-muted-foreground">Expiring</dt>
          <dd>{{ f.stock.expiring_soon_count ?? '—' }} within 30 days</dd>
          <dt class="text-muted-foreground">Value</dt>
          <dd>{{ money(f.stock.total_value) }}</dd>
          <dt class="text-muted-foreground">Shopping list</dt>
          <dd>
            {{ f.stock.shopping_count ?? '—' }} item{{ f.stock.shopping_count === 1 ? '' : 's' }}<template v-if="f.stock.shopping_estimated_cost != null"> · ~{{ money(f.stock.shopping_estimated_cost) }}</template>
          </dd>
        </dl>
      </CardContent>
    </Card>
  </div>
</template>
