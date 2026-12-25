<script setup lang="ts">
import type { Batch } from '@/composables/useBatches'
import { calendarDay } from '@/composables/calendarDay'
import { tx, uiLocale } from '@/lib/translate'

const props = defineProps<{
    batches: Batch[]
    highlightedBatchId?: string | number | null
}>()

const router = useRouter()

// ── Phase definitions (match calendar colours) ─────────────────────────────────
const PHASES = [
    { key: 'brew',  label: tx('Brew Day'),       startDay: 0,  endDay: 5,  bgClass: 'bg-stage-brewing' },
    { key: 'ferm',  label: tx('Fermentation'),   startDay: 5,  endDay: 14, bgClass: 'bg-stage-fermenting' },
    { key: 'crash', label: tx('Cold Crash'),     startDay: 14, endDay: 16, bgClass: 'bg-stage-conditioning/60' },
    { key: 'cond',  label: tx('Conditioning'),   startDay: 16, endDay: 30, bgClass: 'bg-stage-conditioning' },
    { key: 'ready', label: tx('Ready to Drink'), startDay: 30, endDay: 46, bgClass: 'bg-stage-complete' },
]

// ── Helpers ────────────────────────────────────────────────────────────────────

function toDay(d: Date | string): Date {
    const r = new Date(d)
    r.setHours(0, 0, 0, 0)
    return r
}

function addDays(d: Date, n: number): Date {
    const r = new Date(d)
    r.setDate(r.getDate() + n)
    r.setHours(0, 0, 0, 0)
    return r
}

function daysBetween(a: Date, b: Date): number {
    return Math.round((b.getTime() - a.getTime()) / 86400000)
}

// ── State ──────────────────────────────────────────────────────────────────────

const today = toDay(new Date())

const sortedBatches = computed(() =>
    [...props.batches]
        .filter(b => b.brew_date)
        .sort((a, b) => new Date(b.brew_date!).getTime() - new Date(a.brew_date!).getTime())
)

// ── Date range ─────────────────────────────────────────────────────────────────

const rangeStart = computed((): Date => {
    if (!sortedBatches.value.length) return addDays(today, -7)
    const earliest = toDay(sortedBatches.value[sortedBatches.value.length - 1].brew_date!)
    return addDays(earliest, -7)
})

const rangeEnd = computed((): Date => {
    if (!sortedBatches.value.length) return addDays(today, 46)
    const latest = toDay(sortedBatches.value[0].brew_date!)
    const batchEnd = addDays(latest, 46)
    const todayBuffer = addDays(today, 14)
    return batchEnd > todayBuffer ? batchEnd : todayBuffer
})

const totalDays = computed(() => Math.max(1, daysBetween(rangeStart.value, rangeEnd.value)))

function toPct(date: Date): number {
    const d = daysBetween(rangeStart.value, date)
    return Math.max(0, Math.min(100, (d / totalDays.value) * 100))
}

function durPct(days: number): number {
    return (days / totalDays.value) * 100
}

const todayPct = computed(() => toPct(today))

// ── Month/week axis ticks ──────────────────────────────────────────────────────

/** Months between two labels; from 12 on the label is the year. */
const MONTH_STEPS = [1, 2, 3, 6, 12, 24, 60, 120]
const MAX_MONTH_LABELS = 8

const axisTicks = computed(() => {
    const ticks: { pct: number; label: string; isMajor: boolean }[] = []
    const span = totalDays.value

    if (span <= 60) {
        // weekly ticks
        const d = new Date(rangeStart.value)
        const dow = d.getDay()
        const toMonday = dow === 0 ? 1 : (8 - dow) % 7 || 7
        d.setDate(d.getDate() + toMonday)
        while (d <= rangeEnd.value) {
            ticks.push({
                pct: toPct(d),
                label: d.toLocaleDateString(uiLocale('en-GB'), { day: 'numeric', month: 'short' }),
                isMajor: d.getDate() <= 7,
            })
            d.setDate(d.getDate() + 7)
        }
    } else {
        // Every month, or every 2nd, 3rd, 6th... so that the labels fit beside
        // each other at the narrowest the axis gets (about 400px, on a phone).
        const step = MONTH_STEPS.find(m => span / 30.4 / m <= MAX_MONTH_LABELS)
            ?? MONTH_STEPS[MONTH_STEPS.length - 1]
        const d = new Date(rangeStart.value)
        d.setDate(1)
        while (d < rangeStart.value || (d.getFullYear() * 12 + d.getMonth()) % step !== 0) {
            d.setMonth(d.getMonth() + 1)
        }
        while (d <= rangeEnd.value) {
            ticks.push({
                pct: toPct(d),
                label: d.toLocaleDateString(uiLocale('en-GB'), step >= 12
                    ? { year: 'numeric' }
                    : { month: 'short', year: '2-digit' }),
                isMajor: true,
            })
            d.setMonth(d.getMonth() + step)
        }
    }
    return ticks
})

/** A label is centred on its line, so one at the very end would be cut off. */
const axisLabels = computed(() => axisTicks.value.filter(tick => tick.pct <= 95))

// ── Scroll highlighted batch into view ─────────────────────────────────────────

const rowRefs = ref<Record<string, HTMLElement | null>>({})

onMounted(() => {
    if (props.highlightedBatchId == null) return
    const id = String(props.highlightedBatchId)
    nextTick(() => {
        rowRefs.value[id]?.scrollIntoView({ behavior: 'smooth', block: 'center' })
    })
})

// ── Batch phase info ───────────────────────────────────────────────────────────

const STATUS_PHASE_MAP: Record<string, number> = {
    planning: -1, brewing: 0, fermenting: 1, conditioning: 2,
    packaging: 3, complete: 4, archived: 4,
}

function currentPhaseIndex(batch: Batch): number {
    return STATUS_PHASE_MAP[batch.status] ?? -1
}

function phaseOpacity(phaseIdx: number, batchPhaseIdx: number): string {
    if (batchPhaseIdx < 0) return 'opacity-30'
    if (phaseIdx > batchPhaseIdx) return 'opacity-20'
    if (phaseIdx === batchPhaseIdx) return 'opacity-100'
    return 'opacity-60'
}
</script>

<template>
    <Card>
        <CardHeader>
            <div class="flex items-center justify-between flex-wrap gap-3">
                <div>
                    <!-- Not "Batch Timeline": that is the page's own h1, and two
                         headings of one name made the e2e locator ambiguous. -->
                    <CardTitle>Batches by phase</CardTitle>
                    <CardDescription>
                        Gantt-style view · {{ batches.length }} batch{{ batches.length !== 1 ? 'es' : '' }}
                    </CardDescription>
                </div>
                <!-- Phase legend -->
                <div class="flex flex-wrap gap-3">
                    <div v-for="phase in PHASES" :key="phase.key" class="flex items-center gap-1.5 text-xs">
                        <span class="inline-block w-3 h-3 rounded-sm" :class="phase.bgClass"></span>
                        <span class="text-muted-foreground">{{ phase.label }}</span>
                    </div>
                </div>
            </div>
        </CardHeader>

        <CardContent>
            <div v-if="sortedBatches.length === 0"
                class="text-center py-12 text-muted-foreground">
                No batches with a brew date to display
            </div>

            <div v-else class="overflow-x-auto">
                <div class="min-w-[600px]">
                    <!-- Date axis -->
                    <div class="flex ml-48 mb-1 relative h-6 select-none">
                        <div v-for="tick in axisLabels" :key="tick.pct" data-testid="axis-label"
                            class="absolute whitespace-nowrap text-xs text-muted-foreground -translate-x-1/2"
                            :style="{ left: tick.pct + '%' }">
                            {{ tick.label }}
                        </div>
                    </div>

                    <!-- Batch rows -->
                    <div class="space-y-1.5">
                        <div v-for="batch in sortedBatches" :key="batch.id"
                            :ref="el => rowRefs[String(batch.id)] = el as HTMLElement"
                            class="flex items-center gap-0 group cursor-pointer rounded-md transition-colors hover:bg-muted/40"
                            :class="{
                                'ring-2 ring-primary ring-offset-1': String(batch.id) === String(highlightedBatchId),
                            }"
                            @click="router.push(`/batches/${batch.id}`)">

                            <!-- Left label -->
                            <div class="w-48 flex-shrink-0 px-2 py-1">
                                <div class="flex items-center gap-1.5 min-w-0">
                                    <span class="text-sm font-medium truncate">{{ batch.batch_name }}</span>
                                    <Icon name="lucide:external-link" class="w-3 h-3 text-muted-foreground opacity-0 group-hover:opacity-100 flex-shrink-0" />
                                </div>
                                <div class="flex items-center gap-1.5 mt-0.5">
                                    <span class="text-xs text-muted-foreground capitalize">{{ batch.status }}</span>
                                    <span v-if="batch.brew_date" class="text-xs text-muted-foreground/60 dark:text-muted-foreground">
                                        · {{ new Date(calendarDay(batch.brew_date) + 'T12:00:00').toLocaleDateString(uiLocale('en-GB'), { day: 'numeric', month: 'short', year: 'numeric' }) }}
                                    </span>
                                </div>
                            </div>

                            <!-- Gantt bar area -->
                            <div class="flex-1 relative h-9 py-1">
                                <!-- Vertical grid lines. border-border/30 is 1.07:1 on the
                                     dark card, so dark mode has its own colour (#694). -->
                                <div v-for="tick in axisTicks" :key="tick.pct"
                                    class="absolute top-0 bottom-0 border-l border-border/30 dark:border-muted-foreground/30"
                                    :style="{ left: tick.pct + '%' }"></div>

                                <!-- Phase bands -->
                                <template v-if="batch.brew_date">
                                    <div v-for="(phase, i) in PHASES" :key="phase.key"
                                        class="absolute top-1 bottom-1 rounded-sm transition-opacity"
                                        :class="[phase.bgClass, phaseOpacity(i, currentPhaseIndex(batch))]"
                                        :style="{
                                            left: toPct(addDays(toDay(batch.brew_date), phase.startDay)) + '%',
                                            width: durPct(phase.endDay - phase.startDay) + '%',
                                        }"
                                        :title="phase.label"></div>
                                </template>

                                <!-- Today line -->
                                <div class="absolute top-0 bottom-0 w-px bg-bad/80 z-10"
                                    :style="{ left: todayPct + '%' }">
                                    <div class="absolute -top-0 left-0.5 text-destructive leading-none"
                                        style="font-size:8px">▼</div>
                                </div>
                            </div>
                        </div>
                    </div>

                    <!-- Today label below axis -->
                    <div class="flex ml-48 mt-1 relative h-4 select-none pointer-events-none">
                        <div class="absolute text-xs text-destructive -translate-x-1/2"
                            :style="{ left: todayPct + '%' }">
                            Today
                        </div>
                    </div>
                </div>
            </div>
        </CardContent>
    </Card>
</template>
