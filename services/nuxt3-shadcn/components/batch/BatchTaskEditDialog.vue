<template>
  <Dialog :open="open" @update:open="$emit('update:open', $event)">
    <!-- `sm:max-w-…`, not a bare `max-w-3xl`: the shared dialog's own
         `max-w-lg` comes later in the stylesheet than `max-w-2xl` and wider,
         so the bare class had no effect and the form and its calendar shared
         512px. See test/components/DialogDesktopWidth.spec.ts. -->
    <DialogContent class="sm:max-w-[min(48rem,calc(100vw-2rem))] w-full">
      <DialogHeader>
        <DialogTitle>{{ task ? 'Edit Task' : 'New Task' }}</DialogTitle>
      </DialogHeader>

      <div class="grid grid-cols-1 md:grid-cols-2 gap-6">
        <!-- ── Left: form fields ── -->
        <div class="space-y-4">
          <!-- Title -->
          <div class="space-y-1.5">
            <Label for="task-title">Title</Label>
            <Input id="task-title" v-model="form.title" placeholder="Task name" @keydown.enter="save" />
          </div>

          <!-- Date + Duration -->
          <div class="grid grid-cols-2 gap-3">
            <div class="space-y-1.5">
              <Label for="task-date">Scheduled Date</Label>
              <Input
                id="task-date" v-model="form.scheduled_date" type="date" class="h-9"
                @change="syncCalendarToDate" />
            </div>
            <div class="space-y-1.5">
              <Label for="task-duration">Duration (days)</Label>
              <Input
                id="task-duration" v-model.number="form.duration_days" type="number"
                min="0.5" step="0.5" placeholder="e.g. 1" class="h-9" />
            </div>
          </div>

          <!-- Milestone type -->
          <div class="space-y-2">
            <Label>Milestone Type</Label>
            <div class="flex flex-wrap gap-2">
              <button
                class="flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border text-sm transition-colors"
                :class="!form.is_milestone
                  ? 'border-primary bg-muted text-foreground'
                  : 'border-border text-muted-foreground hover:bg-muted/50'"
                @click="form.is_milestone = false; form.milestone_type = null"
              >
                <Icon name="mdi:checkbox-blank-circle-outline" class="w-4 h-4" />
                None
              </button>
              <button
                v-for="mt in MILESTONE_TYPES" :key="mt.key"
                class="flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border text-sm transition-colors"
                :class="form.is_milestone && form.milestone_type === mt.key
                  ? `border-current ${mt.color} bg-muted`
                  : 'border-border text-muted-foreground hover:bg-muted/50'"
                @click="form.is_milestone = true; form.milestone_type = mt.key"
              >
                <Icon
                  :name="mt.icon" class="w-4 h-4"
                  :class="form.is_milestone && form.milestone_type === mt.key ? mt.color : ''" />
                {{ mt.label }}
              </button>
            </div>
          </div>

          <!-- Notes -->
          <div class="space-y-1.5">
            <Label for="task-notes">Notes
              <span class="text-muted-foreground text-xs">(optional)</span>
            </Label>
            <Textarea
              id="task-notes" v-model="form.notes" placeholder="Any notes…"
              class="min-h-[60px] resize-none" />
          </div>
        </div>

        <!-- ── Right: mini calendar ── -->
        <div class="space-y-2">
          <div class="flex items-center justify-between">
            <Label>Schedule Overview</Label>
            <div class="flex items-center gap-1">
              <button class="p-1 rounded hover:bg-muted transition-colors" @click="prevMonth">
                <Icon name="lucide:chevron-left" class="w-4 h-4" />
              </button>
              <span class="text-sm font-medium w-28 text-center">
                {{ MONTHS[calMonth] }} {{ calYear }}
              </span>
              <button class="p-1 rounded hover:bg-muted transition-colors" @click="nextMonth">
                <Icon name="lucide:chevron-right" class="w-4 h-4" />
              </button>
            </div>
          </div>

          <!-- Weekday headers -->
          <div class="grid grid-cols-7 text-center">
            <div v-for="d in DAYS" :key="d" class="text-[10px] text-muted-foreground py-1">{{ d }}</div>
          </div>

          <!-- Day cells -->
          <div class="grid grid-cols-7 gap-px">
            <button
              v-for="cell in calendarCells" :key="cell.key"
              class="relative flex flex-col items-center justify-start pt-0.5 pb-1 rounded text-xs h-10 transition-colors"
              :class="[
                !cell.currentMonth ? 'text-muted-foreground/30' : '',
                cell.isToday ? 'ring-1 ring-primary' : '',
                cell.isSelected ? 'bg-primary text-primary-foreground' : 'hover:bg-muted/60',
                cell.hasConflict && !cell.isSelected ? 'bg-warn/10' : '',
              ]"
              :title="cell.taskTitles.join(', ') || undefined"
              @click="selectDay(cell.dateStr)"
            >
              <span class="leading-tight">{{ cell.day }}</span>
              <!-- Task dots -->
              <div class="flex flex-wrap justify-center gap-px mt-0.5 max-w-[28px]">
                <span
                  v-for="dot in cell.dots" :key="dot.key"
                  class="w-1.5 h-1.5 rounded-full flex-shrink-0"
                  :class="cell.isSelected ? 'bg-primary-foreground/70' : dot.color"
                />
              </div>
            </button>
          </div>

          <!-- Legend / day detail -->
          <div v-if="selectedDayEvents.length > 0" class="mt-2 space-y-1 border-t border-border pt-2">
            <p class="text-xs text-muted-foreground font-medium">
              {{ formatSelectedDate() }}
            </p>
            <div
              v-for="ev in selectedDayEvents" :key="ev.id"
              class="flex items-center gap-1.5 text-xs"
              :class="ev.id === `editing-${task?.id}` ? 'opacity-40 line-through' : ''"
            >
              <span class="w-1.5 h-1.5 rounded-full flex-shrink-0" :class="ev.dotColor" />
              <span>{{ ev.title }}</span>
            </div>
          </div>
          <p v-else-if="form.scheduled_date" class="text-xs text-muted-foreground mt-2 border-t border-border pt-2">
            Nothing else on {{ formatSelectedDate() }}
          </p>
        </div>
      </div>

      <DialogFooter class="gap-2">
        <Button variant="outline" @click="$emit('update:open', false)">Cancel</Button>
        <Button :disabled="!form.title.trim()" @click="save">Save</Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>

<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import {
  Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle,
} from '@/components/ui/dialog'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import { Icon } from '#components'
import type { BatchTask, BatchTaskUpdate } from '@/composables/useBatches'
import { tx, uiLocale } from '@/lib/translate'

// ── Constants ──────────────────────────────────────────────────────────────────

const MILESTONE_TYPES = [
  { key: 'brew_day',   icon: 'mdi:fire',             label: tx('Brew Day'),   color: 'text-stage-brewing',  dot: 'bg-stage-brewing'  },
  { key: 'dry_hop',    icon: 'mdi:leaf',              label: tx('Dry Hop'),    color: 'text-hop',  dot: 'bg-hop'  },
  { key: 'cold_crash', icon: 'mdi:snowflake',         label: tx('Cold Crash'), color: 'text-stage-conditioning',   dot: 'bg-stage-conditioning'   },
  { key: 'keg_day',    icon: 'mdi:keg',               label: tx('Keg Day'),    color: 'text-stage-packaging', dot: 'bg-stage-packaging' },
  { key: 'ready',      icon: 'mdi:glass-mug-variant', label: tx('Ready'),      color: 'text-stage-complete', dot: 'bg-stage-complete' },
]

const named = (date: Date, options: Intl.DateTimeFormatOptions) =>
  date.toLocaleDateString(uiLocale('en-GB'), options)
const MONTHS = Array.from({ length: 12 }, (_, i) => named(new Date(2024, i, 1), { month: 'long' }))
// 1 January 2024 was a Monday.
const DAYS = Array.from({ length: 7 }, (_, i) => named(new Date(2024, 0, 1 + i), { weekday: 'short' }).slice(0, 2))

// ── Props / emits ──────────────────────────────────────────────────────────────

const props = defineProps<{
  open: boolean
  task:  BatchTask | null
  tasks: BatchTask[]          // all tasks for this batch (for conflict display)
}>()

const emit = defineEmits<{
  'update:open': [value: boolean]
  save: [data: BatchTaskUpdate]
}>()

// ── Form state ─────────────────────────────────────────────────────────────────

const emptyForm = (): BatchTaskUpdate & { title: string } => ({
  title: '', scheduled_date: null, duration_days: null,
  is_milestone: false, milestone_type: null, notes: null,
})

const form = ref(emptyForm())

// Calendar state — declared before the immediate watch below, which assigns
// calMonth/calYear on its first (synchronous) run. Declaring them after the
// watch caused a "Cannot access 'calMonth' before initialization" TDZ error.
const today    = new Date(); today.setHours(0, 0, 0, 0)
const calMonth = ref(today.getMonth())
const calYear  = ref(today.getFullYear())

watch(() => props.task, (t) => {
  form.value = t ? {
    title: t.title,
    scheduled_date: t.scheduled_date ?? null,
    duration_days: t.duration_days ?? null,
    is_milestone: t.is_milestone ?? false,
    milestone_type: t.milestone_type ?? null,
    notes: t.notes ?? null,
  } : emptyForm()

  // Centre calendar on task date (or today)
  const anchor = t?.scheduled_date ? new Date(t.scheduled_date + 'T12:00:00') : new Date()
  calMonth.value = anchor.getMonth()
  calYear.value  = anchor.getFullYear()
}, { immediate: true })

// ── Calendar navigation ────────────────────────────────────────────────────────

function prevMonth() {
  if (calMonth.value === 0) { calMonth.value = 11; calYear.value-- }
  else calMonth.value--
}
function nextMonth() {
  if (calMonth.value === 11) { calMonth.value = 0; calYear.value++ }
  else calMonth.value++
}
function syncCalendarToDate() {
  if (!form.value.scheduled_date) return
  const d = new Date(form.value.scheduled_date + 'T12:00:00')
  calMonth.value = d.getMonth()
  calYear.value  = d.getFullYear()
}
function selectDay(dateStr: string) {
  form.value.scheduled_date = dateStr
  syncCalendarToDate()
}

// ── Calendar cells ─────────────────────────────────────────────────────────────

function taskDotColor(task: BatchTask) {
  return MILESTONE_TYPES.find(m => m.key === task.milestone_type)?.dot ?? 'bg-muted'
}

function toStr(d: Date) {
  return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`
}

const tasksByDate = computed(() => {
  const map = new Map<string, BatchTask[]>()
  for (const t of props.tasks) {
    if (!t.scheduled_date) continue
    const key = t.scheduled_date.slice(0, 10)
    if (!map.has(key)) map.set(key, [])
    map.get(key)!.push(t)
  }
  return map
})

const calendarCells = computed(() => {
  const firstDay = new Date(calYear.value, calMonth.value, 1)
  // Monday = 0
  const startOffset = (firstDay.getDay() + 6) % 7
  const start = new Date(firstDay)
  start.setDate(start.getDate() - startOffset)

  const cells: {
    key: string
    dateStr: string
    day: number
    currentMonth: boolean
    isToday: boolean
    isSelected: boolean
    hasConflict: boolean
    dots: { key: string; color: string }[]
    taskTitles: string[]
  }[] = []
  for (let i = 0; i < 42; i++) {
    const d = new Date(start)
    d.setDate(d.getDate() + i)
    d.setHours(0,0,0,0)
    const dateStr = toStr(d)
    const dayTasks = (tasksByDate.value.get(dateStr) ?? [])
      .filter(t => t.id !== props.task?.id)   // exclude the task being edited
    const dots = dayTasks.slice(0, 5).map((t, idx) => ({
      key: `${t.id}-${idx}`,
      color: taskDotColor(t),
    }))
    cells.push({
      key: dateStr + '-' + i,
      dateStr,
      day: d.getDate(),
      currentMonth: d.getMonth() === calMonth.value,
      isToday: d.getTime() === today.getTime(),
      isSelected: form.value.scheduled_date === dateStr,
      hasConflict: dayTasks.length > 0,
      dots,
      taskTitles: dayTasks.map(t => t.title),
    })
  }
  return cells
})

// Day detail panel (tasks on the selected date)
const selectedDayEvents = computed(() => {
  if (!form.value.scheduled_date) return []
  const dayTasks = tasksByDate.value.get(form.value.scheduled_date) ?? []
  return dayTasks
    .filter(t => t.id !== props.task?.id)
    .map(t => ({
      id: `task-${t.id}`,
      title: t.title,
      dotColor: taskDotColor(t),
    }))
})

function formatSelectedDate() {
  if (!form.value.scheduled_date) return ''
  return new Date(form.value.scheduled_date + 'T12:00:00')
    .toLocaleDateString(uiLocale('en-GB'), { weekday: 'short', day: 'numeric', month: 'long' })
}

// ── Save ───────────────────────────────────────────────────────────────────────

function save() {
  if (!form.value.title.trim()) return
  emit('save', { ...form.value })
  emit('update:open', false)
}
</script>
