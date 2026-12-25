<script setup lang="ts">
import type { WantedItem } from '~/composables/useInventoryLedger'
import type { BatchTask } from '~/composables/useBatches'
// The brew-cycle events live in their own module so the rule about where a
// date may come from (#400) can be tested without mounting this page.
import {
    BREW_STEPS,
    buildBatchEvents,
    toDateStr,
} from '~/composables/useBrewCalendarEvents'
import type { CalendarEvent, EventType } from '~/composables/useBrewCalendarEvents'
import { buildDeliveryEvents } from '~/composables/deliveryCalendarEvents'
import { uiLocale, tx } from '@/lib/translate'

definePageMeta({ layout: 'default' })
const router = useRouter()

// ── Types ──────────────────────────────────────────────────────────────────────

type ViewMode  = 'month' | 'week'

interface DayCell {
    date: Date
    dateStr: string
    isCurrentMonth: boolean
    isToday: boolean
    events: CalendarEvent[]
}

// ── Constants ──────────────────────────────────────────────────────────────────

const WEEKDAYS      = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

const MONTH_NAMES = [
    'January', 'February', 'March', 'April', 'May', 'June',
    'July', 'August', 'September', 'October', 'November', 'December',
]

const EVENT_ICONS: Record<EventType, string> = {
    'brew-day':   'lucide:flask-conical',
    'dry-hop':    'lucide:leaf',
    'cold-crash': 'lucide:snowflake',
    'package':    'lucide:package',
    'ready':      'lucide:beer',
    'delivery':   'lucide:truck',
    'task':       'lucide:calendar-days',
}

// ── State ──────────────────────────────────────────────────────────────────────

const today = new Date()
today.setHours(0, 0, 0, 0)

const viewMode        = ref<ViewMode>('month')
const currentYear     = ref(today.getFullYear())
const currentMonth    = ref(today.getMonth())
const currentWeekStart = ref(getWeekStart(today))
const selectedDateStr  = ref<string | null>(toDateStr(today))

// ── Data fetching ──────────────────────────────────────────────────────────────

const { batches, fetchAll: fetchBatches, fetchAllTasks } = useBatches()
const inventoryLedger = useInventoryLedger()
const deliveries  = ref<WantedItem[]>([])
const taskMap     = ref<Record<string, BatchTask[]>>({})   // batchId → tasks
const loading = ref(true)

onMounted(async () => {
    try {
        // Load batches + deliveries + ALL batch tasks — three requests total.
        // (Previously fired one /batches/{id}/tasks per batch concurrently,
        // which flooded the backend DB pool and deadlocked it.)
        const [, , tasks] = await Promise.all([
            fetchBatches(),
            loadDeliveries(),
            fetchAllTasks(),
        ])
        taskMap.value = tasks
    } finally {
        loading.value = false
    }
})

// Received rows too (#624): a delivery that came in stays on the calendar,
// on the day it came in. See `composables/deliveryCalendarEvents.ts`.
const loadDeliveries = async () => {
    deliveries.value = await inventoryLedger.fetchOrderItems()
}

// ── Helpers ────────────────────────────────────────────────────────────────────


function addDays(d: Date, n: number): Date {
    const r = new Date(d)
    r.setDate(r.getDate() + n)
    r.setHours(0, 0, 0, 0)
    return r
}

function getWeekStart(d: Date): Date {
    const r = new Date(d)
    r.setHours(0, 0, 0, 0)
    const dow = r.getDay()                // 0=Sun … 6=Sat
    const offset = dow === 0 ? 6 : dow - 1 // days since Monday
    r.setDate(r.getDate() - offset)
    return r
}

// ── Event generation ───────────────────────────────────────────────────────────

const allEvents = computed((): CalendarEvent[] => {
    // Brew-cycle events, including the #400 rule about which dates may be
    // shown at all. See `composables/useBrewCalendarEvents.ts`.
    const events: CalendarEvent[] = buildBatchEvents(batches.value, taskMap.value)

    events.push(...buildDeliveryEvents(deliveries.value))

    return events
})

// shared helper – build event-by-date map
function buildEventMap(): Map<string, CalendarEvent[]> {
    const m = new Map<string, CalendarEvent[]>()
    for (const e of allEvents.value) {
        if (!m.has(e.date)) m.set(e.date, [])
        m.get(e.date)!.push(e)
    }
    return m
}

// ── Month grid ─────────────────────────────────────────────────────────────────

const calendarDays = computed((): DayCell[] => {
    const year  = currentYear.value
    const month = currentMonth.value

    const firstDay = new Date(year, month, 1)
    const lastDay  = new Date(year, month + 1, 0)

    let startOffset = firstDay.getDay() - 1
    if (startOffset < 0) startOffset = 6

    const cells: DayCell[] = []

    for (let i = startOffset - 1; i >= 0; i--) {
        const d = new Date(year, month, -i)
        d.setHours(0, 0, 0, 0)
        cells.push({ date: d, dateStr: toDateStr(d), isCurrentMonth: false, isToday: false, events: [] })
    }
    for (let day = 1; day <= lastDay.getDate(); day++) {
        const d = new Date(year, month, day)
        d.setHours(0, 0, 0, 0)
        cells.push({ date: d, dateStr: toDateStr(d), isCurrentMonth: true, isToday: toDateStr(d) === toDateStr(today), events: [] })
    }
    let next = 1
    while (cells.length < 42) {
        const d = new Date(year, month + 1, next++)
        d.setHours(0, 0, 0, 0)
        cells.push({ date: d, dateStr: toDateStr(d), isCurrentMonth: false, isToday: false, events: [] })
    }

    const byDate = buildEventMap()
    for (const cell of cells) cell.events = byDate.get(cell.dateStr) ?? []
    return cells
})

// ── Week grid ──────────────────────────────────────────────────────────────────

const weekDays = computed((): DayCell[] => {
    const start = currentWeekStart.value
    const byDate = buildEventMap()
    return Array.from({ length: 7 }, (_, i) => {
        const d = addDays(start, i)
        const dateStr = toDateStr(d)
        return {
            date: d,
            dateStr,
            isCurrentMonth: d.getMonth() === currentMonth.value,
            isToday: dateStr === toDateStr(today),
            events: byDate.get(dateStr) ?? [],
        }
    })
})

const weekLabel = computed(() => {
    const start = currentWeekStart.value
    const end   = addDays(start, 6)
    const s = start.getDate()
    const e = end.getDate()
    const sm = start.toLocaleDateString(uiLocale('en-GB'), { month: 'short' })
    const em = end.toLocaleDateString(uiLocale('en-GB'), { month: 'short' })
    const yr = end.getFullYear()
    return start.getMonth() === end.getMonth()
        ? `${s}–${e} ${em} ${yr}`
        : `${s} ${sm} – ${e} ${em} ${yr}`
})

// ── Navigation label ───────────────────────────────────────────────────────────

const periodLabel = computed(() =>
    viewMode.value === 'week'
        ? weekLabel.value
        : `${MONTH_NAMES[currentMonth.value]} ${currentYear.value}`
)

// ── View switching ─────────────────────────────────────────────────────────────

const setViewMode = (mode: ViewMode) => {
    if (mode === viewMode.value) return
    if (mode === 'week') {
        const anchor = selectedDateStr.value ? new Date(selectedDateStr.value + 'T12:00:00') : today
        currentWeekStart.value = getWeekStart(anchor)
    } else {
        const anchor = currentWeekStart.value
        currentYear.value  = anchor.getFullYear()
        currentMonth.value = anchor.getMonth()
    }
    viewMode.value = mode
}

// ── Navigation ─────────────────────────────────────────────────────────────────

const prevPeriod = () => {
    if (viewMode.value === 'week') {
        currentWeekStart.value = addDays(currentWeekStart.value, -7)
    } else if (currentMonth.value === 0) {
        currentMonth.value = 11
        currentYear.value--
    } else {
        currentMonth.value--
    }
}
const nextPeriod = () => {
    if (viewMode.value === 'week') {
        currentWeekStart.value = addDays(currentWeekStart.value, 7)
    } else if (currentMonth.value === 11) {
        currentMonth.value = 0
        currentYear.value++
    } else {
        currentMonth.value++
    }
}
const goToday = () => {
    currentYear.value      = today.getFullYear()
    currentMonth.value     = today.getMonth()
    currentWeekStart.value = getWeekStart(today)
    selectedDateStr.value  = toDateStr(today)
}

// ── Selection & detail ─────────────────────────────────────────────────────────

const selectedDayEvents = computed(() => {
    if (!selectedDateStr.value) return []
    const order: EventType[] = ['delivery', 'brew-day', 'dry-hop', 'cold-crash', 'package', 'ready']
    return allEvents.value
        .filter(e => e.date === selectedDateStr.value)
        .sort((a, b) => order.indexOf(a.type) - order.indexOf(b.type))
})

const selectedDateLabel = computed(() => {
    if (!selectedDateStr.value) return ''
    const d = new Date(selectedDateStr.value + 'T12:00:00')
    const isToday = selectedDateStr.value === toDateStr(today)
    const label = d.toLocaleDateString(uiLocale('en-GB'), { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' })
    return isToday ? tx('Today — {0}', [label]) : label
})

const selectDay = (cell: DayCell) => {
    selectedDateStr.value = cell.dateStr
    if (viewMode.value === 'month' && !cell.isCurrentMonth) {
        currentYear.value  = cell.date.getFullYear()
        currentMonth.value = cell.date.getMonth()
    }
}
</script>

<template>
    <div class="w-full py-6 space-y-6">
        <!-- Page header -->
        <div class="flex items-center justify-between flex-wrap gap-3">
            <div>
                <h1 class="text-3xl font-bold tracking-tight flex items-center gap-2">
                    <Icon name="lucide:calendar-days" class="h-8 w-8 text-primary" />
                    Calendar
                </h1>
                <p class="text-muted-foreground">Brew schedule, deliveries, and fermentation timeline</p>
            </div>
            <div class="flex items-center gap-2">
                <!-- Week / Month toggle -->
                <div class="flex rounded-md border border-border overflow-hidden text-sm">
                    <button
                        class="px-3 py-1.5 pointer-coarse:min-h-10 transition-colors"
                        :class="viewMode === 'week' ? 'bg-primary text-primary-foreground' : 'hover:bg-muted'"
                        @click="setViewMode('week')">
                        Week
                    </button>
                    <button
                        class="px-3 py-1.5 pointer-coarse:min-h-10 border-l border-border transition-colors"
                        :class="viewMode === 'month' ? 'bg-primary text-primary-foreground' : 'hover:bg-muted'"
                        @click="setViewMode('month')">
                        Month
                    </button>
                </div>
                <Button variant="outline" size="sm" @click="goToday">Today</Button>
            </div>
        </div>

        <div v-if="loading" class="flex items-center justify-center py-12">
            <div class="animate-spin rounded-full h-8 w-8 border-b-2 border-primary"></div>
        </div>

        <template v-else>
            <!-- Legend -->
            <div class="flex flex-wrap gap-4 text-sm">
                <div v-for="step in BREW_STEPS" :key="step.type" class="flex items-center gap-1.5">
                    <span class="inline-block w-2.5 h-2.5 rounded-full flex-shrink-0" :class="step.dotClass"></span>
                    <span class="text-muted-foreground">{{ step.label }}</span>
                </div>
                <div class="flex items-center gap-1.5">
                    <span class="inline-block w-2.5 h-2.5 rounded-full flex-shrink-0 bg-water"></span>
                    <span class="text-muted-foreground">Delivery</span>
                </div>
            </div>

            <div class="grid grid-cols-1 lg:grid-cols-[1fr_300px] gap-6 items-start">
                <!-- Calendar card -->
                <Card>
                    <!-- Navigation -->
                    <CardHeader class="pb-3">
                        <div class="flex items-center justify-between">
                            <!-- The test ids are how the preview script walks
                                 the calendar back to a month full of archived
                                 batches; there is no month in the URL. -->
                            <Button variant="ghost" size="icon" data-testid="calendar-prev" @click="prevPeriod">
                                <Icon name="lucide:chevron-left" class="w-5 h-5" />
                            </Button>
                            <h2 class="text-lg font-semibold" data-testid="calendar-period">{{ periodLabel }}</h2>
                            <Button variant="ghost" size="icon" data-testid="calendar-next" @click="nextPeriod">
                                <Icon name="lucide:chevron-right" class="w-5 h-5" />
                            </Button>
                        </div>
                    </CardHeader>

                    <CardContent class="px-3 pb-4">
                        <!-- Weekday headers -->
                        <div class="grid grid-cols-7 mb-1">
                            <div
                                v-for="wd in WEEKDAYS" :key="wd"
                                class="text-center text-xs font-medium text-muted-foreground py-1">
                                {{ wd }}
                            </div>
                        </div>

                        <!-- MONTH grid -->
                        <div v-if="viewMode === 'month'" class="grid grid-cols-7 gap-px bg-border rounded-lg overflow-hidden">
                            <button
                                v-for="cell in calendarDays" :key="cell.dateStr"
                                :data-testid="`calendar-day-${cell.dateStr}`"
                                class="bg-background min-h-[72px] p-1.5 text-left transition-colors hover:bg-muted/60 focus:outline-none focus:ring-1 focus:ring-primary/50"
                                :class="{
                                    'bg-primary/5': cell.dateStr === selectedDateStr,
                                    'opacity-40': !cell.isCurrentMonth,
                                }"
                                @click="selectDay(cell)">
                                <span
                                    class="text-xs font-medium block mb-1 w-6 h-6 flex items-center justify-center rounded-full"
                                    :class="{
                                        'bg-primary text-primary-foreground': cell.isToday,
                                        'text-muted-foreground': !cell.isCurrentMonth && !cell.isToday,
                                    }">
                                    {{ cell.date.getDate() }}
                                </span>
                                <div class="space-y-0.5">
                                    <div
                                        v-for="event in cell.events.slice(0, 3)" :key="event.id"
                                        class="flex items-center gap-1 rounded px-1 py-0.5 leading-tight truncate"
                                        :class="`${event.bgClass} bg-opacity-15 dark:bg-opacity-25`">
                                        <span class="w-1.5 h-1.5 rounded-full flex-shrink-0" :class="event.dotClass"></span>
                                        <span class="truncate text-foreground font-medium" style="font-size:10px">{{ event.title }}</span>
                                    </div>
                                    <div
                                        v-if="cell.events.length > 3"
                                        class="text-muted-foreground px-1" style="font-size:10px">
                                        +{{ cell.events.length - 3 }} more
                                    </div>
                                </div>
                            </button>
                        </div>

                        <!-- WEEK grid -->
                        <div v-else class="grid grid-cols-7 gap-px bg-border rounded-lg overflow-hidden">
                            <button
                                v-for="(cell, idx) in weekDays" :key="cell.dateStr"
                                class="bg-background min-h-[180px] p-2 text-left transition-colors hover:bg-muted/60 focus:outline-none focus:ring-1 focus:ring-primary/50 flex flex-col"
                                :class="{
                                    'bg-primary/5': cell.dateStr === selectedDateStr,
                                    'bg-muted/20': idx >= 5,
                                }"
                                @click="selectDay(cell)">
                                <!-- Date header -->
                                <div class="flex flex-col items-center mb-2 w-full">
                                    <span class="text-xs text-muted-foreground">{{ WEEKDAYS[idx] }}</span>
                                    <span
                                        class="text-sm font-semibold w-7 h-7 flex items-center justify-center rounded-full"
                                        :class="cell.isToday ? 'bg-primary text-primary-foreground' : ''">
                                        {{ cell.date.getDate() }}
                                    </span>
                                </div>
                                <!-- All events (no truncation in week view) -->
                                <div class="flex-1 space-y-1 w-full">
                                    <div
                                        v-for="event in cell.events" :key="event.id"
                                        class="flex items-start gap-1 rounded px-1.5 py-1 leading-tight"
                                        :class="`${event.bgClass} bg-opacity-15 dark:bg-opacity-25`">
                                        <span class="w-1.5 h-1.5 rounded-full flex-shrink-0 mt-1" :class="event.dotClass"></span>
                                        <div class="min-w-0">
                                            <div class="text-foreground font-medium truncate" style="font-size:10px">{{ event.title }}</div>
                                            <div class="text-muted-foreground truncate" style="font-size:9px">{{ event.subtitle }}</div>
                                        </div>
                                    </div>
                                    <div
                                        v-if="cell.events.length === 0"
                                        class="text-muted-foreground/40 text-center pt-4" style="font-size:10px">
                                        —
                                    </div>
                                </div>
                            </button>
                        </div>
                    </CardContent>
                </Card>

                <!-- Day detail panel -->
                <div class="space-y-3 sticky top-16 lg:top-4">
                    <Card>
                        <CardHeader class="pb-2">
                            <CardTitle class="text-sm font-semibold">
                                {{ selectedDateLabel || 'Select a day' }}
                            </CardTitle>
                        </CardHeader>
                        <CardContent data-testid="calendar-day-detail">
                            <div
                                v-if="selectedDayEvents.length === 0"
                                class="text-sm text-muted-foreground text-center py-4">
                                No events on this day
                            </div>
                            <div v-else class="space-y-2">
                                <div
                                    v-for="event in selectedDayEvents" :key="event.id"
                                    class="flex items-start gap-3 p-2.5 rounded-lg border hover:bg-muted/40 transition-colors cursor-pointer"
                                    @click="event.link && router.push(event.link)">
                                    <div
                                        class="w-8 h-8 rounded-md flex items-center justify-center flex-shrink-0"
                                        :class="event.bgClass">
                                        <Icon :name="EVENT_ICONS[event.type]" class="w-4 h-4" />
                                    </div>
                                    <div class="flex-1 min-w-0">
                                        <div class="text-sm font-medium truncate">{{ event.title }}</div>
                                        <div class="text-xs text-muted-foreground">{{ event.subtitle }}</div>
                                    </div>
                                    <Icon v-if="event.link" name="lucide:external-link" class="w-3.5 h-3.5 text-muted-foreground flex-shrink-0 mt-0.5" />
                                </div>
                            </div>
                        </CardContent>
                    </Card>

                    <!-- Upcoming events (next 14 days) -->
                    <Card>
                        <CardHeader class="pb-2">
                            <CardTitle class="text-sm font-semibold">Upcoming · next 14 days</CardTitle>
                        </CardHeader>
                        <CardContent>
                            <div class="space-y-1">
                                <template v-for="n in 14" :key="n">
                                    <template v-for="event in allEvents.filter(e => e.date === toDateStr(addDays(today, n - 1)))" :key="event.id">
                                        <div
                                            class="flex items-center gap-2 py-1.5 cursor-pointer hover:bg-muted/40 rounded px-1 transition-colors"
                                            @click="event.link && router.push(event.link)">
                                            <span class="w-2 h-2 rounded-full flex-shrink-0" :class="event.dotClass"></span>
                                            <div class="flex-1 min-w-0">
                                                <div class="text-xs font-medium truncate">{{ event.title }}</div>
                                                <div class="text-xs text-muted-foreground">{{ event.subtitle }}</div>
                                            </div>
                                            <div class="text-xs text-muted-foreground flex-shrink-0">
                                                {{ new Date(event.date + 'T12:00:00').toLocaleDateString(uiLocale('en-GB'), { day:'numeric', month:'short' }) }}
                                            </div>
                                        </div>
                                    </template>
                                </template>
                                <div
                                    v-if="allEvents.filter(e => { const d = new Date(e.date + 'T12:00:00'); const t14 = addDays(today, 14); return d >= today && d <= t14 }).length === 0"
                                    class="text-xs text-muted-foreground text-center py-3">
                                    No upcoming events
                                </div>
                            </div>
                        </CardContent>
                    </Card>
                </div>
            </div>
        </template>
    </div>
</template>
