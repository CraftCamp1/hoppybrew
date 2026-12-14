<script setup lang="ts">
/**
 * "Where the wort went" (#457): the brew-day volumes of a batch, the loss
 * between each pair, and the measured efficiency.
 *
 * Where it shows (owner, 9 Dec 2026: "the natural place ... is between the
 * chilling and fermentation, since this is where the transfer actually
 * occurs"): under the fermentation chart, folded (`collapsible`) because the
 * trend is that page's main attraction, and in full in the results at the
 * end (the complete phase, through `BatchMeasuredResults`). Not above every
 * phase, where it used to be. Folded, the header carries a one-line summary;
 * whether it is open is remembered per browser.
 *
 * It renders from the brewing phase on, or earlier if a volume has been
 * recorded: a planning batch has nothing to measure yet.
 *
 * Every number here comes from the batch as the API returns it. The losses
 * are derived by the backend (`batch.brew_losses`) so this card, the API and
 * the equipment profile's "measured over N brews" cannot disagree; the
 * formatting rules -- "not recorded" for a gap, a warning rather than a
 * negative litre count -- are in `composables/brewVolumes.ts`.
 *
 * Round 6 (#457): each volume says when it was recorded ("at 11:05" from
 * the brew day, the packaging date for the keg) and the gravity taken with
 * it; a loss with something measured inside it lists its parts; and
 * "Where it went" lists every litre of the water in as a share of it, down
 * to what reached the keg -- the owner's "then we can see where everything
 * went".
 */
import { computed, ref } from 'vue'
import { Button } from '@/components/ui/button'
import BatchBrewVolumesSheet from '@/components/batch/BatchBrewVolumesSheet.vue'
import {
  WORT_CARD_OPEN_KEY,
  efficiencyRows,
  formatGravity,
  hasAnyVolume,
  lossRows,
  recordedTimes,
  volumeChain,
  whereItWentRows,
  type BatchWithTimes,
  type BrewLosses,
  type SpillStep,
} from '@/composables/brewVolumes'

const props = defineProps<{
  /** The fields this card reads; the batch page passes the whole batch. */
  batch: BatchWithTimes & {
    id?: number | string | null
    status?: string | null
    brew_losses?: BrewLosses | null
    pre_boil_gravity?: number | null
    measured_og?: number | null
    kettle_left_volume_l?: number | null
    fermenter_left_volume_l?: number | null
    spilled_volume_l?: number | null
    spilled_step?: SpillStep | null
  }
  /** Fold behind its header, closed until opened (remembered per browser). */
  collapsible?: boolean
}>()
const emit = defineEmits<{ saved: [] }>()

const sheetOpen = ref(false)

const readOpen = () => {
  try {
    return typeof localStorage !== 'undefined' && localStorage.getItem(WORT_CARD_OPEN_KEY) === '1'
  } catch {
    return false
  }
}
const open = ref(!props.collapsible || readOpen())
const toggle = () => {
  open.value = !open.value
  try {
    localStorage.setItem(WORT_CARD_OPEN_KEY, open.value ? '1' : '0')
  } catch {
    /* private mode: the card still opens, it just is not remembered */
  }
}

const points = computed(() => volumeChain(props.batch))
const losses = computed(() => lossRows(props.batch?.brew_losses))
const efficiency = computed(() => efficiencyRows(props.batch?.brew_losses))
const anyVolume = computed(() => hasAnyVolume(props.batch))
const times = computed(() => recordedTimes(props.batch))
const went = computed(() => whereItWentRows(props.batch?.brew_losses))

/** The gravity measured at a point of the chain, shown beside its volume. */
const gravityAt = (key: string): string | null => {
  if (key === 'pre_boil_volume_l') return formatGravity(props.batch?.pre_boil_gravity)
  if (key === 'fermenter_volume_l') return formatGravity(props.batch?.measured_og)
  return null
}

/** The folded header's one line: into the fermenter, and the efficiency. */
const summary = computed(() => {
  const parts: string[] = []
  const into = points.value.find((p) => p.key === 'fermenter_volume_l')?.value
  if (into) parts.push(`${into} into the fermenter`)
  const brewhouse = efficiency.value.find((r) => r.key === 'brewhouse')?.value
  if (brewhouse) parts.push(`brewhouse efficiency ${brewhouse}`)
  const odd = losses.value.filter((l) => l.status === 'inconsistent').length
  if (odd) parts.push(odd === 1 ? '1 volume to check' : `${odd} volumes to check`)
  if (parts.length) return parts.join(' · ')
  return anyVolume.value ? 'Some volumes recorded' : 'No volumes recorded yet'
})

const visible = computed(
  () => anyVolume.value || (props.batch?.status && props.batch.status !== 'planning')
)
</script>

<template>
  <Card v-if="visible" data-testid="brew-volumes">
    <CardHeader class="pb-3" :class="collapsible && !open ? 'pb-6' : ''">
      <CardTitle class="text-lg">
        <button
          v-if="collapsible"
          type="button"
          class="flex w-full items-center gap-2 text-left pointer-coarse:min-h-10"
          :aria-expanded="open"
          aria-controls="brew-volumes-body"
          data-testid="brew-volumes-toggle"
          @click="toggle"
        >
          <Icon name="mdi:water-outline" class="h-5 w-5 text-sky-600" />
          Where the wort went
          <Icon
            name="mdi:chevron-down"
            class="ml-auto h-5 w-5 text-muted-foreground transition-transform"
            :class="open ? 'rotate-180' : ''"
          />
        </button>
        <span v-else class="flex items-center gap-2">
          <Icon name="mdi:water-outline" class="h-5 w-5 text-sky-600" />
          Where the wort went
        </span>
      </CardTitle>
      <CardDescription v-if="collapsible && !open" data-testid="brew-volumes-summary">
        {{ summary }}
      </CardDescription>
      <CardDescription v-else>
        <template v-if="anyVolume">
          The volume at each step of the brew day, and what was lost between
          them.
        </template>
        <template v-else>
          Record the volume at each step as you brew, and HoppyBrew works out
          the evaporation, the losses and your real efficiency.
        </template>
      </CardDescription>
    </CardHeader>

    <CardContent v-show="open" id="brew-volumes-body" class="space-y-4">
      <!--
        The chain: a volume, the loss to the next one, the next volume. One
        column on every width, because it reads top to bottom like the day.
      -->
      <ol class="space-y-0" data-testid="brew-volumes-chain">
        <template v-for="(point, i) in points" :key="point.key">
          <li class="flex items-baseline justify-between gap-3 py-1.5">
            <span class="min-w-0 text-sm font-medium">
              {{ point.label }}
              <span
                v-if="point.value && times[point.key]"
                class="block text-xs font-normal text-muted-foreground"
                :data-testid="`brew-volume-time-${point.key}`"
              >{{ times[point.key] }}</span>
            </span>
            <span
              v-if="point.value"
              class="shrink-0 text-right text-sm font-semibold tabular-nums"
              :data-testid="`brew-volume-${point.key}`"
            >
              {{ point.value }}
              <span
                v-if="gravityAt(point.key)"
                class="block text-xs font-normal text-muted-foreground"
              >SG {{ gravityAt(point.key) }}</span>
            </span>
            <span
              v-else
              class="text-sm italic text-muted-foreground"
              :data-testid="`brew-volume-${point.key}`"
            >
              not recorded
            </span>
          </li>

          <li
            v-if="losses[i]"
            class="ml-2 border-l-2 py-1.5 pl-3"
            :class="losses[i].status === 'inconsistent' ? 'border-amber-500' : 'border-border'"
            :data-testid="`brew-loss-${losses[i].key}`"
            :data-status="losses[i].status"
          >
            <div class="flex items-baseline justify-between gap-3">
              <span class="min-w-0 text-xs text-muted-foreground">
                {{ losses[i].what }}
              </span>
              <span
                v-if="losses[i].amount"
                class="shrink-0 text-xs font-semibold tabular-nums"
              >
                {{ losses[i].amount }} lost
              </span>
              <span
                v-else-if="losses[i].status === 'not_recorded'"
                class="shrink-0 text-xs italic text-muted-foreground"
              >
                not recorded
              </span>
            </div>
            <p v-if="losses[i].share" class="text-xs text-muted-foreground">
              {{ losses[i].share }}
            </p>
            <p
              v-if="losses[i].rate"
              class="text-xs font-medium"
              data-testid="brew-loss-evaporation-rate"
            >
              Rate {{ losses[i].rate }}
            </p>
            <!-- What the loss is made of, when something inside it was measured. -->
            <ul
              v-if="losses[i].parts.length"
              class="mt-1 space-y-0.5"
              :data-testid="`brew-loss-parts-${losses[i].key}`"
            >
              <li
                v-for="part in losses[i].parts"
                :key="part.key"
                class="flex items-baseline justify-between gap-3 text-xs"
              >
                <span class="min-w-0 text-muted-foreground">{{ part.label }}</span>
                <span v-if="part.amount" class="shrink-0 tabular-nums">{{ part.amount }}</span>
                <span v-else class="shrink-0 text-amber-800 dark:text-amber-300">check</span>
              </li>
              <li
                v-for="part in losses[i].parts.filter((p) => p.note)"
                :key="`${part.key}-note`"
                class="text-xs text-amber-800 dark:text-amber-300"
                role="alert"
              >
                {{ part.note }}
              </li>
            </ul>
            <p
              v-if="losses[i].status === 'inconsistent'"
              class="mt-1 flex items-start gap-1.5 rounded-md bg-amber-500/10 p-2 text-xs text-amber-800 dark:text-amber-300"
              role="alert"
            >
              <Icon name="mdi:alert-outline" class="mt-0.5 h-3.5 w-3.5 shrink-0" />
              <span>{{ losses[i].note }}</span>
            </p>
            <p v-else-if="losses[i].note" class="text-xs text-muted-foreground">
              {{ losses[i].note }}
            </p>
          </li>
        </template>
      </ol>

      <!--
        Where it went: every litre of the first recorded volume, as a share
        of it. A list with a thin bar per row rather than one stacked bar:
        seven or eight parts would need as many colours, and on a 390 px
        phone the labels would not fit inside the segments. Every row is
        labelled in text, so the two colours (lost / kept) are never the
        only cue.
      -->
      <section v-if="went" class="space-y-2 border-t pt-3" data-testid="brew-where-it-went">
        <h3 class="text-sm font-medium">
          Where it went
          <span class="font-normal text-muted-foreground">· {{ went.start }}</span>
        </h3>
        <ul class="space-y-1.5">
          <li
            v-for="row in went.rows"
            :key="row.key"
            :data-testid="`brew-went-${row.key}`"
            :data-status="row.status"
          >
            <div class="flex items-baseline justify-between gap-3 text-xs">
              <span class="min-w-0">{{ row.label }}</span>
              <span v-if="row.amount" class="shrink-0 tabular-nums">
                {{ row.amount }}<span class="text-muted-foreground"> · {{ row.share }}</span>
              </span>
              <span v-else class="shrink-0 text-amber-800 dark:text-amber-300">check</span>
            </div>
            <div v-if="row.pct != null" class="mt-0.5 h-1.5 w-full rounded-full bg-muted">
              <div
                class="h-1.5 rounded-full bg-sky-500"
                :style="{ width: `${Math.min(100, Math.max(row.pct, 0.5))}%` }"
              />
            </div>
            <p
              v-if="row.note"
              class="text-xs"
              :class="row.status === 'inconsistent' ? 'text-amber-800 dark:text-amber-300' : 'text-muted-foreground'"
            >
              {{ row.note }}
            </p>
          </li>
          <li v-if="went.end" data-testid="brew-went-end">
            <div class="flex items-baseline justify-between gap-3 text-sm font-medium">
              <span>{{ went.end.label }}</span>
              <span class="tabular-nums">
                {{ went.end.amount }}<span class="font-normal text-muted-foreground"> · {{ went.end.share }}</span>
              </span>
            </div>
            <div v-if="went.end.pct != null" class="mt-0.5 h-2 w-full rounded-full bg-muted">
              <div
                class="h-2 rounded-full bg-emerald-600 dark:bg-emerald-500"
                :style="{ width: `${Math.min(100, went.end.pct)}%` }"
              />
            </div>
          </li>
        </ul>
        <p v-if="went.note" class="text-xs text-amber-800 dark:text-amber-300" role="alert">
          {{ went.note }}
        </p>
      </section>

      <div class="grid grid-cols-1 gap-3 sm:grid-cols-2" data-testid="brew-efficiency">
        <div
          v-for="row in efficiency"
          :key="row.key"
          class="rounded-lg border border-border bg-muted/30 p-3"
          :class="row.status === 'inconsistent' ? 'border-amber-500' : ''"
          :data-testid="`brew-efficiency-${row.key}`"
          :data-status="row.status"
        >
          <p class="text-xs text-muted-foreground">{{ row.label }}</p>
          <p v-if="row.value" class="text-xl font-bold tabular-nums">{{ row.value }}</p>
          <p v-else class="text-sm italic text-muted-foreground">not recorded</p>
          <p v-if="row.planned" class="text-xs text-muted-foreground">{{ row.planned }}</p>
          <p v-if="row.basis" class="text-xs text-muted-foreground">{{ row.basis }}</p>
          <p
            v-if="row.note"
            class="text-xs"
            :class="row.status === 'inconsistent' ? 'text-amber-800 dark:text-amber-300' : 'text-muted-foreground'"
          >
            {{ row.note }}
          </p>
        </div>
      </div>

      <Button
        type="button"
        variant="outline"
        class="h-11 w-full sm:w-auto"
        data-testid="brew-volumes-edit"
        @click="sheetOpen = true"
      >
        <Icon name="mdi:pencil-outline" class="mr-2 h-4 w-4" />
        {{ anyVolume ? 'Edit volumes' : 'Record volumes' }}
      </Button>
    </CardContent>

    <BatchBrewVolumesSheet
      v-model:open="sheetOpen"
      :batch="batch"
      @saved="emit('saved')"
    />
  </Card>
</template>
