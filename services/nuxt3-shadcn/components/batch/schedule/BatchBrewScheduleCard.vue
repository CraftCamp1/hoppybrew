<script setup lang="ts">
/**
 * The batch page's Brew Schedule card: the task list with its sub-tasks,
 * "Seed Defaults", and the boxes that add a task or a sub-task. Extracted from
 * pages/batches/[id]/index.vue (#66); the tasks, the titles being typed and
 * the requests are in useBatchTasks on the page. What the card counts and
 * lists is derived from the tasks it is given.
 */
import { computed } from 'vue'
import { Icon } from '#components'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import {
  batchCompletedTaskCount,
  batchMilestoneColor,
  batchMilestoneIcon,
  batchMilestoneLabel,
  batchSubtasksOf,
  batchTaskDayLabel,
  batchTopLevelTasks,
} from '@/composables/batchSchedule'
import type { BatchTask } from '@/composables/useBatches'
import { tx } from '@/lib/translate'

/** The title being typed for a new task. */
const newTaskTitle = defineModel<string>('newTaskTitle', { required: true })
/** The title being typed for a new sub-task. */
const newSubtaskTitle = defineModel<string>('newSubtaskTitle', { required: true })
/** The task whose "add sub-task" box is open, if any. */
const addingSubtaskFor = defineModel<number | null>('addingSubtaskFor', { required: true })
const props = defineProps<{
  /** Every task of the batch, sub-tasks included. */
  tasks: BatchTask[]
  tasksLoading: boolean
  seeding: boolean
  addingTask: boolean
  /** The task a save is in flight for, if any. */
  taskSavingId: number | null
  /** A viewer: the schedule is shown, with nothing to tick, add or change (#628). */
  readOnly?: boolean
}>()
const emit = defineEmits<{
  seed: []
  toggle: [task: BatchTask]
  edit: [task: BatchTask]
  remove: [task: BatchTask]
  'add-task': []
  'add-subtask': [parent: BatchTask]
}>()

const completedCount   = computed(() => batchCompletedTaskCount(props.tasks))
const totalCount       = computed(() => batchTopLevelTasks(props.tasks).length)
const topLevelTasks    = computed(() => batchTopLevelTasks(props.tasks))
const subtasksOf       = (parentId: number) => batchSubtasksOf(props.tasks, parentId)
</script>

<template>
  <Card class="border-primary">
    <CardHeader class="pb-3 border-b border-border">
      <div class="flex items-center justify-between gap-2">
        <CardTitle class="flex items-center gap-2">
          <Icon name="mdi:checkbox-marked-circle-outline" class="h-5 w-5 text-primary" />
          Brew Schedule
          <span v-if="totalCount > 0" class="text-sm font-normal text-muted-foreground">
            {{ completedCount }}/{{ totalCount }} done
          </span>
        </CardTitle>
        <template v-if="readOnly" />
        <Button
          v-else-if="topLevelTasks.length === 0 && !tasksLoading" size="sm" variant="outline"
          :disabled="seeding" @click="emit('seed')">
          <Icon name="lucide:zap" class="w-4 h-4 mr-1.5" />{{ seeding ? 'Adding…' : 'Seed Defaults' }}
        </Button>
        <Button v-else size="sm" variant="ghost" :disabled="seeding" @click="emit('seed')">
          <Icon name="lucide:zap" class="w-4 h-4 mr-1.5" />Add defaults
        </Button>
      </div>
    </CardHeader>
    <CardContent class="pt-0">
      <div v-if="tasksLoading" class="flex justify-center py-4">
        <Icon name="lucide:loader-circle" class="w-5 h-5 animate-spin text-muted-foreground" />
      </div>
      <div v-else-if="topLevelTasks.length === 0" class="text-sm text-muted-foreground text-center py-4">
        <template v-if="readOnly">No tasks yet.</template>
        <template v-else>No tasks yet — click <strong>Seed Defaults</strong> or add one below.</template>
      </div>
      <div v-else class="space-y-0.5 mb-3">
        <template v-for="task in topLevelTasks" :key="task.id">
          <!-- ── Parent task row ── -->
          <div
            class="group flex items-center gap-2 rounded-lg px-2 py-1.5 hover:bg-muted/40 transition-colors"
            :class="task.completed_at ? 'opacity-60' : ''"
          >
            <button :disabled="readOnly" class="flex-shrink-0" @click="emit('toggle', task)">
              <Icon v-if="task.completed_at" name="lucide:circle-check" class="w-5 h-5 text-good" />
              <Icon v-else name="lucide:circle" class="w-5 h-5 text-muted-foreground/50 hover:text-primary" />
            </button>
            <button
              class="flex-1 min-w-0 truncate text-sm text-left font-medium"
              :class="task.completed_at ? 'line-through text-muted-foreground' : ''"
              :disabled="readOnly"
              @click="emit('edit', task)">{{ tx(task.title) }}</button>
            <button
              v-if="task.is_milestone"
              class="flex items-center justify-center w-5 h-5 flex-shrink-0"
              :class="batchMilestoneColor(task.milestone_type)"
              :title="batchMilestoneLabel(task.milestone_type)"
              :disabled="readOnly"
              @click="emit('edit', task)">
              <Icon :name="batchMilestoneIcon(task.milestone_type)" class="w-4 h-4" />
            </button>
            <span v-if="task.duration_days" class="text-xs text-muted-foreground flex-shrink-0">{{ task.duration_days }}d</span>
            <span v-if="task.scheduled_date" class="text-xs text-muted-foreground flex-shrink-0 min-w-[40px] text-right">
              {{ batchTaskDayLabel(task.scheduled_date) }}
            </span>
            <!-- Add sub-task, edit, delete: not for a viewer -->
            <template v-if="!readOnly">
            <button
              class="opacity-0 group-hover:opacity-60 hover:!opacity-100 transition-opacity p-1 rounded"
              title="Add sub-task"
              @click="addingSubtaskFor = task.id; newSubtaskTitle = ''">
              <Icon name="lucide:plus" class="w-3.5 h-3.5" />
            </button>
            <button
              class="opacity-0 group-hover:opacity-60 hover:!opacity-100 transition-opacity p-1 rounded"
              title="Edit" @click="emit('edit', task)">
              <Icon name="lucide:pencil" class="w-3.5 h-3.5" />
            </button>
            <Icon v-if="taskSavingId === task.id" name="lucide:loader-circle" class="w-3 h-3 animate-spin text-muted-foreground flex-shrink-0" />
            <button
              v-else class="opacity-0 group-hover:opacity-60 hover:!opacity-100 hover:text-destructive transition-opacity p-1 rounded"
              @click="emit('remove', task)">
              <Icon name="lucide:trash" class="w-3.5 h-3.5" />
            </button>
            </template>
          </div>

          <!-- ── Sub-tasks ── -->
          <div v-if="subtasksOf(task.id).length > 0 || addingSubtaskFor === task.id" class="ml-7 border-l border-border/50 pl-3 space-y-0.5 mb-1">
            <div
              v-for="sub in subtasksOf(task.id)" :key="sub.id"
              class="group flex items-center gap-2 rounded-lg px-2 py-1 hover:bg-muted/30 transition-colors"
              :class="sub.completed_at ? 'opacity-60' : ''"
            >
              <button :disabled="readOnly" class="flex-shrink-0" @click="emit('toggle', sub)">
                <Icon v-if="sub.completed_at" name="lucide:circle-check" class="w-4 h-4 text-good" />
                <Icon v-else name="lucide:circle" class="w-4 h-4 text-muted-foreground/40 hover:text-primary" />
              </button>
              <button
                class="flex-1 min-w-0 truncate text-sm text-left"
                :class="sub.completed_at ? 'line-through text-muted-foreground' : 'text-foreground/80'"
                :disabled="readOnly"
                @click="emit('edit', sub)">{{ sub.title }}</button>
              <span v-if="sub.scheduled_date" class="text-xs text-muted-foreground flex-shrink-0">
                {{ batchTaskDayLabel(sub.scheduled_date) }}
              </span>
              <template v-if="!readOnly">
              <button
                class="opacity-0 group-hover:opacity-60 hover:!opacity-100 transition-opacity p-1 rounded"
                title="Edit" @click="emit('edit', sub)">
                <Icon name="lucide:pencil" class="w-3 h-3" />
              </button>
              <Icon v-if="taskSavingId === sub.id" name="lucide:loader-circle" class="w-3 h-3 animate-spin text-muted-foreground flex-shrink-0" />
              <button
                v-else class="opacity-0 group-hover:opacity-60 hover:!opacity-100 hover:text-destructive transition-opacity p-1 rounded"
                @click="emit('remove', sub)">
                <Icon name="lucide:trash" class="w-3 h-3" />
              </button>
              </template>
            </div>
            <!-- Inline add sub-task input -->
            <div v-if="addingSubtaskFor === task.id" class="flex items-center gap-2 px-2 py-1">
              <Icon name="lucide:circle" class="w-4 h-4 text-muted-foreground/30 flex-shrink-0" />
              <input
                v-model="newSubtaskTitle"
                class="flex-1 text-sm bg-transparent border-0 border-b border-primary/50 focus:border-primary focus:outline-none py-0.5 placeholder:text-muted-foreground/50"
                placeholder="Sub-task title… (Enter to save)"
                autofocus
                @keydown.enter="emit('add-subtask', task)"
                @keydown.escape="addingSubtaskFor = null; newSubtaskTitle = ''" />
              <button
                class="text-xs text-muted-foreground hover:text-foreground px-1"
                @click="addingSubtaskFor = null; newSubtaskTitle = ''">✕</button>
            </div>
          </div>
        </template>
      </div>
      <div v-if="!readOnly" class="flex items-center gap-2 pt-2 border-t border-border">
        <Icon name="lucide:circle" class="w-5 h-5 text-muted-foreground/30 flex-shrink-0" />
        <input
          v-model="newTaskTitle"
          class="flex-1 text-sm bg-transparent border-0 border-b border-transparent focus:border-primary focus:outline-none py-1 placeholder:text-muted-foreground/50"
          placeholder="Add a task… (Enter to save)"
          @keydown.enter="emit('add-task')" />
        <Button size="sm" variant="ghost" :disabled="!newTaskTitle.trim() || addingTask" @click="emit('add-task')">
          <Icon v-if="addingTask" name="lucide:loader-circle" class="w-4 h-4 animate-spin" />
          <Icon v-else name="lucide:plus" class="w-4 h-4" />
        </Button>
      </div>
    </CardContent>
  </Card>
</template>

<style scoped>
/* The page hides its buttons in print. These were the page's own buttons until
   the card moved here (#66), so the rule comes with them. */
@media print {
  button {
    display: none !important;
  }
}
</style>
