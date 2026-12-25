<script setup lang="ts">
/**
 * The beer as brewed, against the recipe: OG, FG, ABV, attenuation,
 * bitterness, colour and BU:GU, each with what the recipe planned and how far
 * the brew day moved it (owner, 9 Dec 2026: "expected abv, bitterness and
 * more based on how it actually went with the brew").
 *
 * The figures are derived by the backend (`batch.as_brewed`,
 * `modules/as_brewed.py`); `composables/asBrewed.ts` formats them. A figure
 * is "measured" (the batch's own number), "expected" (the recipe's, re-worked
 * from the measurements) or "not recorded" -- never the recipe's number
 * standing in for a result. The brewhouse efficiency row is the measured one
 * from `batch.brew_losses`, against the recipe's planned efficiency (#457).
 * Part of the results at the end of a batch; the
 * fermentation page carries the same figures as one line above its chart.
 *
 * A cider adds what was done to it after fermentation (`batch.finishing`):
 * a back-sweetened one has a "Fermented ABV" and a "Final ABV" row, which
 * the backend sends like any other figure, and the line under the table says
 * whether it was stabilised and what it was sweetened with.
 */
import { computed } from 'vue'
import { hasAsBrewed, resultRows, type AsBrewed } from '@/composables/asBrewed'
import type { BrewLosses } from '@/composables/brewVolumes'
import { formatStepMoment } from '@/lib/batchSteps'
import type { BatchFinishing } from '@/lib/finishing'
import { tx } from '@/lib/translate'

const props = defineProps<{
  asBrewed: AsBrewed | null | undefined
  /**
   * `batch.brew_losses`, for the measured brewhouse efficiency against the
   * recipe's planned one (#457), right after the OG it explains.
   */
  brewLosses?: BrewLosses | null
  /** `batch.finishing`: a cider's stabilising and back-sweetening; null for a beer. */
  finishing?: BatchFinishing | null
}>()

/** "no", or when: and "without sorbate" where the batch shows it was left out. */
const stabilisedText = computed(() => {
  const given = props.finishing
  if (!given?.stabilised) return 'no'
  const when = formatStepMoment(given.stabilised_at) ?? 'yes'
  return given.sorbate === false ? tx('{0}, without sorbate', [when]) : when
})
const sweetenedWith = computed(() =>
  (props.finishing?.sweeteners ?? [])
    .map((row) => `${row.amount ?? ''} ${row.unit} ${row.name}`.trim())
    .join(', ')
)

const rows = computed(() => resultRows(props.asBrewed, props.brewLosses))
const visible = computed(() => hasAsBrewed(props.asBrewed))
</script>

<template>
  <Card v-if="visible" data-testid="as-brewed">
    <CardHeader class="pb-3">
      <CardTitle class="flex items-center gap-2 text-lg">
        <Icon name="mdi:beer-outline" class="h-5 w-5 text-primary" />
        As brewed
      </CardTitle>
      <CardDescription>
        The recipe's figures, re-worked from what was measured on brew day.
        ≈ marks a figure expected from those measurements rather than measured
        itself.
      </CardDescription>
    </CardHeader>
    <CardContent>
      <div class="overflow-x-auto">
        <table class="w-full text-sm">
          <thead>
            <tr class="border-b text-left text-xs text-muted-foreground">
              <th class="py-2 pr-3 font-medium"></th>
              <th class="py-2 pr-3 text-right font-medium">Recipe</th>
              <th class="py-2 pr-3 text-right font-medium">As brewed</th>
              <th class="py-2 text-right font-medium">{{ tx('Change##difference') }}</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="row in rows"
              :key="row.key"
              class="border-b last:border-0 align-top"
              :data-testid="`as-brewed-${row.key}`"
              :data-status="row.status"
            >
              <td class="py-2 pr-3">
                <span class="font-medium">{{ row.label }}</span>
                <p v-if="row.note" class="text-xs text-muted-foreground">{{ row.note }}</p>
              </td>
              <td class="py-2 pr-3 text-right tabular-nums text-muted-foreground">
                {{ row.planned ?? '—' }}
              </td>
              <td class="py-2 pr-3 text-right tabular-nums">
                <template v-if="row.value">
                  <span v-if="row.status === 'expected'" class="text-muted-foreground">≈ </span>
                  <span class="font-semibold">{{ row.value }}</span>
                </template>
                <span v-else class="italic text-muted-foreground">not recorded</span>
              </td>
              <td class="py-2 text-right tabular-nums text-xs text-muted-foreground">
                {{ row.change ?? '' }}
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <dl
        v-if="finishing"
        class="mt-3 flex flex-wrap gap-x-6 gap-y-1 border-t pt-3 text-sm"
        data-testid="as-brewed-finishing"
      >
        <div class="flex gap-2" data-testid="as-brewed-stabilised">
          <dt class="text-muted-foreground">Stabilised</dt>
          <dd class="font-medium">
            {{ stabilisedText }}
          </dd>
        </div>
        <div class="flex gap-2" data-testid="as-brewed-back-sweetened">
          <dt class="text-muted-foreground">Back-sweetened</dt>
          <dd class="font-medium">
            {{ finishing.back_sweetened || sweetenedWith ? sweetenedWith || 'yes' : 'no' }}
          </dd>
        </div>
      </dl>
    </CardContent>
  </Card>
</template>
