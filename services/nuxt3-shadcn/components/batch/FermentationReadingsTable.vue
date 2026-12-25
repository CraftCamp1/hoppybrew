<template>
  <!-- Every reading of the batch, in the Readings view instead of a list down
       the page (batch 34, 7 Dec 2026: two iSpindels every 15 minutes make ~200
       rows a day, and the page was mostly that list). This is also where bad
       readings get fixed: edited, hidden from the chart (reversible), or
       deleted -- one at a time, ticked in bulk, or for a stretch of time on
       one fermenter ("A was in my hand from 10:05 to 10:40"). -->
  <div class="space-y-3" data-testid="readings-view">
      <p v-if="!readOnly" class="text-sm text-muted-foreground">
        Edit a reading, hide it from the chart (it stays here and can be put
        back), or delete it for good.
      </p>

      <!-- Filters -->
      <div class="flex flex-wrap items-end gap-3 text-sm">
        <div v-if="!conditioning">
          <label for="readings-source" class="block text-xs text-muted-foreground">Fermenter</label>
          <select
            id="readings-source"
            v-model="sourceFilter"
            data-testid="readings-source-filter"
            class="h-9 rounded-md border border-input bg-card dark:bg-secondary px-2 text-sm"
          >
            <option value="all">All</option>
            <option v-for="s in sourceOptions" :key="s.key" :value="s.key">{{ s.name }}</option>
          </select>
        </div>
        <div>
          <label for="readings-from" class="block text-xs text-muted-foreground">From</label>
          <input
            id="readings-from"
            v-model="fromFilter"
            data-testid="readings-from"
            type="datetime-local"
            class="h-9 rounded-md border border-input bg-card dark:bg-secondary px-2 text-sm"
          />
        </div>
        <div>
          <label for="readings-to" class="block text-xs text-muted-foreground">To</label>
          <input
            id="readings-to"
            v-model="toFilter"
            data-testid="readings-to"
            type="datetime-local"
            class="h-9 rounded-md border border-input bg-card dark:bg-secondary px-2 text-sm"
          />
        </div>
        <label class="flex items-center gap-1 pb-2">
          <input v-model="showExcluded" type="checkbox" data-testid="readings-show-excluded" />
          Show hidden
        </label>
        <Button
          v-if="fromFilter && toFilter && !readOnly"
          size="sm"
          variant="outline"
          data-testid="readings-exclude-window"
          :disabled="busy"
          @click="excludeWindow"
        >
          <Icon name="mdi:eye-off" class="mr-1 h-4 w-4" />
          Hide this time window{{ sourceFilter !== 'all' ? ` for ${sourceName(sourceFilter)}` : '' }}
        </Button>
        <!-- The same, with a note on the timeline saying why (0076). -->
        <Button
          v-if="fromFilter && toFilter && !readOnly"
          size="sm"
          variant="outline"
          data-testid="readings-exclude-window-note"
          :disabled="busy"
          @click="excludeWindowWithNote"
        >
          <Icon name="mdi:note-plus-outline" class="mr-1 h-4 w-4" />
          Hide and add a note
        </Button>
      </div>

      <!-- Bulk actions for ticked rows -->
      <div
        v-if="selected.size > 0 && !readOnly"
        class="flex flex-wrap items-center gap-2 rounded-md border bg-muted/40 p-2 text-sm"
        data-testid="readings-bulk-bar"
      >
        <span class="font-medium">{{ selected.size }} selected</span>
        <Button size="sm" variant="outline" :disabled="busy" data-testid="bulk-exclude" @click="bulkExclude(true)">
          <Icon name="mdi:eye-off" class="mr-1 h-4 w-4" /> Hide from chart
        </Button>
        <Button size="sm" variant="outline" :disabled="busy" data-testid="bulk-exclude-note" @click="bulkExcludeWithNote">
          <Icon name="mdi:note-plus-outline" class="mr-1 h-4 w-4" /> Hide and add a note
        </Button>
        <Button size="sm" variant="outline" :disabled="busy" data-testid="bulk-include" @click="bulkExclude(false)">
          <Icon name="mdi:eye" class="mr-1 h-4 w-4" /> Show on chart
        </Button>
        <Button size="sm" variant="destructive" :disabled="busy" data-testid="bulk-delete" @click="bulkDelete">
          <Icon name="mdi:delete" class="mr-1 h-4 w-4" /> Delete
        </Button>
        <Button size="sm" variant="ghost" @click="selected = new Set()">Clear</Button>
      </div>
      <p v-if="message" class="text-sm text-muted-foreground" data-testid="readings-message">{{ message }}</p>

      <div class="max-h-[70vh] overflow-auto rounded-md border">
        <table class="w-full text-sm" data-testid="readings-table">
          <thead>
            <tr class="sticky top-0 z-10 border-b bg-background text-left text-xs text-muted-foreground">
              <template v-for="column in columns" :key="column">
                <th v-if="column === 'select'" class="p-2 w-8">
                  <input
                    type="checkbox"
                    aria-label="Select all shown"
                    data-testid="readings-select-all"
                    :checked="allShownSelected"
                    @change="toggleAll"
                  />
                </th>
                <th v-else-if="column === 'time'" class="p-2">
                  <button type="button" class="font-medium" data-testid="sort-time" @click="toggleSort('time')">
                    Time {{ sortIndicator('time') }}
                  </button>
                </th>
                <th v-else-if="column === 'fermenter'" class="p-2">Fermenter</th>
                <th v-else-if="column === 'gravity'" class="p-2">
                  <button type="button" class="font-medium" @click="toggleSort('gravity')">
                    Gravity {{ sortIndicator('gravity') }}
                  </button>
                </th>
                <th v-else-if="column === 'temperature'" class="p-2">
                  <button type="button" class="font-medium" @click="toggleSort('temperature')">
                    Temp {{ sortIndicator('temperature') }}
                  </button>
                </th>
                <th v-else-if="column === 'ph'" class="p-2">pH</th>
                <th v-else-if="column === 'pressure'" class="p-2">Pressure</th>
                <th v-else-if="column === 'flags'" class="p-2">Flags</th>
                <th v-else-if="column === 'notes'" class="p-2">Notes</th>
                <th v-else-if="column === 'actions'" class="p-2 text-right">Actions</th>
              </template>
            </tr>
          </thead>
          <tbody>
            <tr v-if="shown.length === 0">
              <td :colspan="columns.length" class="p-6 text-center text-muted-foreground">No readings match.</td>
            </tr>
            <tr
              v-for="r in shown"
              :key="r.id"
              class="border-b align-top"
              :class="r.excluded ? 'opacity-60' : ''"
              :data-reading-id="r.id"
            >
              <template v-for="column in columns" :key="column">
                <td v-if="column === 'select'" class="p-2">
                  <input
                    type="checkbox"
                    :aria-label="`Select reading ${r.id}`"
                    :checked="selected.has(r.id)"
                    @change="toggleOne(r.id)"
                  />
                </td>
                <td v-else-if="column === 'time'" class="p-2 whitespace-nowrap">{{ formatDateTime(r.timestamp) }}</td>
                <td v-else-if="column === 'fermenter'" class="p-2 whitespace-nowrap">
                  <span
                    class="mr-1 inline-block h-2.5 w-2.5 rounded-full align-middle"
                    :style="{ backgroundColor: colorFor(r) }"
                    aria-hidden="true"
                  ></span>
                  {{ sourceName(sourceKey(r)) }}
                  <span v-if="r.source === 'manual'" class="text-xs text-muted-foreground">(by hand)</span>
                </td>
                <td v-else-if="column === 'gravity'" class="p-2 whitespace-nowrap">
                  {{ r.gravity != null ? r.gravity.toFixed(3) : '–' }}
                  <span v-if="deviceValue(r)" class="block text-xs text-muted-foreground" data-testid="device-value">
                    device: {{ deviceValue(r) }}
                  </span>
                </td>
                <td v-else-if="column === 'temperature'" class="p-2 whitespace-nowrap">{{ r.temperature != null ? `${r.temperature.toFixed(1)} °C` : '–' }}</td>
                <td v-else-if="column === 'ph'" class="p-2">{{ r.ph != null ? r.ph.toFixed(2) : '–' }}</td>
                <td v-else-if="column === 'pressure'" class="p-2 whitespace-nowrap" data-testid="reading-pressure-cell">{{ formatPressureFromBar(r.pressure_bar, pressureFirst) ?? '–' }}</td>
                <td v-else-if="column === 'flags'" class="p-2">
                  <div class="flex flex-wrap gap-1">
                    <span v-if="isFlat(r)" class="rounded bg-warn/15 px-1.5 text-xs text-foreground" title="Tilt above 80°: lying flat, not floating. Gravity not charted.">lying flat</span>
                    <span v-if="r.raw?.calibrated" class="rounded bg-neutral/15 px-1.5 text-xs text-foreground" title="Gravity calculated from the tilt with this iSpindel's calibration.">calibrated</span>
                    <span v-if="r.excluded" class="rounded bg-muted px-1.5 text-xs text-foreground" data-testid="flag-excluded">hidden</span>
                  </div>
                </td>
                <td v-else-if="column === 'notes'" class="p-2 max-w-[14rem] text-xs text-muted-foreground">{{ r.notes }}</td>
                <td v-else-if="column === 'actions'" class="p-2">
                  <div class="flex justify-end gap-1">
                    <Button size="sm" variant="ghost" :aria-label="`Edit reading ${r.id}`" data-testid="row-edit" @click="emit('edit', r)">
                      <Icon name="mdi:pencil" class="h-4 w-4" />
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      :aria-label="r.excluded ? `Show reading ${r.id} on the chart` : `Hide reading ${r.id} from the chart`"
                      :title="r.excluded ? 'Show on chart' : 'Hide from chart'"
                      data-testid="row-exclude"
                      :disabled="busy"
                      @click="setExcluded([r.id], !r.excluded)"
                    >
                      <Icon :name="r.excluded ? 'mdi:eye' : 'mdi:eye-off'" class="h-4 w-4" />
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      :aria-label="`Delete reading ${r.id}`"
                      data-testid="row-delete"
                      :disabled="busy"
                      @click="deleteIds([r.id])"
                    >
                      <Icon name="mdi:delete" class="h-4 w-4 text-destructive" />
                    </Button>
                  </div>
                </td>
              </template>
            </tr>
          </tbody>
        </table>
      </div>
  </div>
</template>

<script setup lang="ts">
import { fromServer } from '@/lib/translateServer'
import { formatDateTime as formatAppDateTime } from '@/lib/dates'
import { computed, ref, watch } from 'vue'
import { Button } from '@/components/ui/button'
import { MANUAL_SOURCE_NAME } from '@/composables/useFermentationSeries'
import { onRefused } from '@/composables/useApi'
import { useFermentationReadings, type FermentationReading } from '@/composables/useFermentationReadings'
import { usePressureUnit } from '@/composables/usePressureUnit'
import { formatPressureFromBar } from '~/lib/pressure'
import { plural as countOf } from '@/lib/plural'
import { tx } from '@/lib/translate'

const props = defineProps<{
  batchId: number | string
  /** GET /batches/{id}/fermentation/readings, excluded ones included. */
  readings: FermentationReading[]
  /** Device id (as string) -> name, for readings filed under a fermenter. */
  deviceNames: Record<string, string>
  /** Source key (`device-<id>`, `manual`) -> the chart's colour for it. */
  colors?: Record<string, string>
  /** chart-data's flat_reading_id: readings whose gravity is not charted. */
  flatIds?: number[]
  /**
   * `conditioning`: the conditioning page's table. The readings are a keg's
   * or a bottle's, typed in by hand: temperature and pressure first, no
   * fermenter, and gravity and pH only when a reading has one.
   */
  layout?: 'fermentation' | 'conditioning'
  /** Look, not change: no ticks, no bulk actions, no row buttons. */
  readOnly?: boolean
}>()

type Column =
  | 'select'
  | 'time'
  | 'fermenter'
  | 'gravity'
  | 'temperature'
  | 'ph'
  | 'pressure'
  | 'flags'
  | 'notes'
  | 'actions'

const conditioning = computed(() => props.layout === 'conditioning')

/** The table's columns, in order. */
const columns = computed<Column[]>(() => {
  const any = (key: 'gravity' | 'ph') => props.readings.some((r) => r[key] != null)
  const middle: Column[] = conditioning.value
    ? [
        'time',
        'temperature',
        'pressure',
        ...(any('gravity') ? (['gravity'] as const) : []),
        ...(any('ph') ? (['ph'] as const) : []),
        'flags',
        'notes',
      ]
    : ['time', 'fermenter', 'gravity', 'temperature', 'ph', 'pressure', 'flags', 'notes']
  return props.readOnly ? middle : ['select', ...middle, 'actions']
})

// A gauge reading in psi and bar, the preferred unit first (`lib/pressure`).
const pressureFirst = usePressureUnit()

const emit = defineEmits<{
  edit: [reading: FermentationReading]
  /** Something was hidden, shown or deleted: the page refetches. */
  changed: []
  /**
   * "Hide and add a note": the page asks for the note, then hides the
   * `selection` (an exclude request body) and saves the note in one request.
   * `draft` is what the note covers, for the dialog to show.
   */
  'hide-with-note': [
    request: {
      selection: Record<string, unknown>
      draft: { startsAt: number; endsAt: number | null; deviceId: number | null }
    },
  ]
}>()

const { excludeReadings, deleteReadings } = useFermentationReadings()

const FLAT_ANGLE_DEGREES = 80

const sourceFilter = ref<string>('all')
const fromFilter = ref('')
const toFilter = ref('')
const showExcluded = ref(true)
const sortKey = ref<'time' | 'gravity' | 'temperature'>('time')
const sortDesc = ref(true)
const selected = ref<Set<number>>(new Set())
const busy = ref(false)
const message = ref('')

// A selection never outlives the rows it named.
watch(
  () => props.readings,
  (rows) => {
    const ids = new Set(rows.map((r) => r.id))
    selected.value = new Set([...selected.value].filter((id) => ids.has(id)))
  }
)

const sourceKey = (r: FermentationReading) => (r.device_id == null ? 'manual' : `device-${r.device_id}`)

const sourceName = (key: string) => {
  if (key === 'manual') return MANUAL_SOURCE_NAME
  const id = key.replace('device-', '')
  return props.deviceNames[id] || tx('Device {0}', [id])
}

const colorFor = (r: FermentationReading) => props.colors?.[sourceKey(r)] ?? 'hsl(var(--neutral))'

const sourceOptions = computed(() => {
  const keys = new Set(props.readings.map(sourceKey))
  return [...keys]
    .sort((a, b) => {
      if (a === 'manual') return 1
      if (b === 'manual') return -1
      return Number(a.slice(7)) - Number(b.slice(7))
    })
    .map((key) => ({ key, name: sourceName(key) }))
})

/**
 * A device reading sent lying flat (its gravity is not charted). The chart's
 * own list decides for charted readings; the tilt covers hidden ones, which
 * chart-data leaves out entirely.
 */
const isFlat = (r: FermentationReading) => {
  if (props.flatIds?.includes(r.id)) return true
  if (r.source !== 'device') return false
  const angle = Number(r.raw?.angle)
  return Number.isFinite(angle) && angle > FLAT_ANGLE_DEGREES
}

const UNIT_LABEL: Record<string, string> = { plato: '°P', brix: '°Bx', sg: 'SG' }

/**
 * What the device itself sent, when HoppyBrew's value differs from it: after
 * a calibration (#470) the charted gravity is computed from the tilt, and the
 * device's own number (often in °P) is the useful cross-check.
 */
const deviceValue = (r: FermentationReading) => {
  if (!r.raw?.calibrated) return ''
  const received = Number(r.raw?.gravity_received)
  if (!Number.isFinite(received)) return ''
  const unit = String(r.raw?.gravity_unit || '').toLowerCase()
  const digits = unit === 'sg' || received < 2 ? 3 : 2
  return `${received.toFixed(digits)}${UNIT_LABEL[unit] ? ` ${UNIT_LABEL[unit]}` : ''}`
}

const toMs = (value: string) => {
  if (!value) return null
  const t = new Date(value).getTime()
  return Number.isNaN(t) ? null : t
}

const shown = computed(() => {
  const from = toMs(fromFilter.value)
  const to = toMs(toFilter.value)
  const rows = props.readings.filter((r) => {
    if (!showExcluded.value && r.excluded) return false
    if (sourceFilter.value !== 'all' && sourceKey(r) !== sourceFilter.value) return false
    const t = new Date(r.timestamp).getTime()
    if (from != null && t < from) return false
    if (to != null && t > to) return false
    return true
  })
  const value = (r: FermentationReading) =>
    sortKey.value === 'time' ? new Date(r.timestamp).getTime() : r[sortKey.value]
  return [...rows].sort((a, b) => {
    const va = value(a)
    const vb = value(b)
    // Empty values last, whichever way round.
    if (va == null && vb == null) return 0
    if (va == null) return 1
    if (vb == null) return -1
    return sortDesc.value ? vb - va : va - vb
  })
})

const toggleSort = (key: 'time' | 'gravity' | 'temperature') => {
  if (sortKey.value === key) sortDesc.value = !sortDesc.value
  else {
    sortKey.value = key
    sortDesc.value = key === 'time'
  }
}
const sortIndicator = (key: string) => (sortKey.value !== key ? '' : sortDesc.value ? '↓' : '↑')

const allShownSelected = computed(
  () => shown.value.length > 0 && shown.value.every((r) => selected.value.has(r.id))
)
const toggleAll = () => {
  if (allShownSelected.value) {
    const next = new Set(selected.value)
    for (const r of shown.value) next.delete(r.id)
    selected.value = next
  } else {
    selected.value = new Set([...selected.value, ...shown.value.map((r) => r.id)])
  }
}
const toggleOne = (id: number) => {
  const next = new Set(selected.value)
  if (next.has(id)) next.delete(id)
  else next.add(id)
  selected.value = next
}

/** The server's sentence for a refused change, or a plain one. */
function saved<T>(request: Promise<T>): Promise<T> {
  return request.catch(
    onRefused((error): never => {
      const detail = (error.body as { detail?: unknown } | null)?.detail
      throw new Error(typeof detail === 'string' ? fromServer(detail) : tx('The change was not saved'))
    })
  )
}

const run = async (work: () => Promise<string>) => {
  busy.value = true
  message.value = ''
  try {
    message.value = await work()
    emit('changed')
  } catch (err) {
    message.value = tx('Error: {0}', [(err as Error).message])
  } finally {
    busy.value = false
  }
}

const plural = (n: number) => countOf(n, 'reading')

const setExcluded = (ids: number[], excluded: boolean) =>
  run(async () => {
    const result = await saved(
      excludeReadings(props.batchId, {
        reading_ids: ids,
        excluded,
      })
    )
    return excluded
      ? tx('{0} hidden from the chart.', [plural(result.count)])
      : tx('{0} back on the chart.', [plural(result.count)])
  })

const deleteIds = (ids: number[]) => {
  if (!confirm(tx('Delete {0} permanently? Hiding them from the chart can be undone; this cannot.', [plural(ids.length)]))) return
  return run(async () => {
    const result = await saved(
      deleteReadings(props.batchId, {
        reading_ids: ids,
      })
    )
    selected.value = new Set()
    return tx('{0} deleted.', [plural(result.count)])
  })
}

const bulkExclude = async (excluded: boolean) => {
  await setExcluded([...selected.value], excluded)
  selected.value = new Set()
}
const bulkDelete = () => deleteIds([...selected.value])

/** The exclude request for the From..To window, for the chosen fermenter or all. */
const windowSelection = () => {
  const start = toMs(fromFilter.value)
  const end = toMs(toFilter.value)
  if (start == null || end == null) return null
  const body: Record<string, unknown> = {
    start: new Date(start).toISOString(),
    end: new Date(end).toISOString(),
    excluded: true,
  }
  // The conditioning page lists hand readings only, and hides only those: a
  // hydrometer's readings from the same hours are the fermentation page's.
  if (sourceFilter.value === 'manual' || conditioning.value) body.manual_only = true
  else if (sourceFilter.value !== 'all') body.device_id = Number(sourceFilter.value.slice(7))
  return { body, start, end }
}

const excludeWindowWithNote = () => {
  const selection = windowSelection()
  if (!selection) return
  // The page sends it with `excluded: true` and the note's words.
  const body = { ...selection.body }
  delete body.excluded
  emit('hide-with-note', {
    selection: body,
    draft: {
      startsAt: selection.start,
      endsAt: selection.end,
      deviceId: typeof body.device_id === 'number' ? body.device_id : null,
    },
  })
}

/** Ticked rows: the note spans the first to the last of them. */
const bulkExcludeWithNote = () => {
  const rows = props.readings.filter((r) => selected.value.has(r.id))
  if (rows.length === 0) return
  const times = rows.map((r) => new Date(r.timestamp).getTime()).filter((t) => !Number.isNaN(t))
  const devices = new Set(rows.map((r) => r.device_id ?? null))
  const start = Math.min(...times)
  const end = Math.max(...times)
  emit('hide-with-note', {
    selection: { reading_ids: rows.map((r) => r.id) },
    draft: {
      startsAt: start,
      endsAt: end > start ? end : null,
      deviceId: devices.size === 1 ? [...devices][0] : null,
    },
  })
  selected.value = new Set()
}

/** Hide every reading in the From..To window, for the chosen fermenter or all. */
const excludeWindow = () => {
  const selection = windowSelection()
  if (!selection) return
  const body = selection.body
  return run(async () => {
    const result = await saved(excludeReadings(props.batchId, body))
    return tx('{0} hidden from the chart.', [plural(result.count)])
  })
}

const formatDateTime = (value: string) => formatAppDateTime(value)
</script>
