/**
 * The batch page's task list (the Brew Schedule card): the tasks, adding,
 * completing, editing and removing one, sub-tasks, and "Seed Defaults".
 *
 * Extracted from pages/batches/[id]/index.vue with the requests unchanged
 * (#66); the state lives on the page, the pure parts are in batchSchedule.ts.
 */
import { ref } from 'vue'
import { batchSeedTaskBodies, batchSubtasksOf, replaceBatchTask } from '~/composables/batchSchedule'
import type { ScheduleHop } from '~/composables/batchSchedule'
import type { BatchTask, BatchTaskCreate, BatchTaskUpdate } from '~/composables/useBatches'

export interface BatchTasksOptions {
  batchId: string
  /** The batch's brew date, which dates the default tasks. */
  brewDate: () => string | Date | null | undefined
  /** The batch's hop additions: the default Dry Hop is only added for a dry hop. */
  hops?: () => readonly ScheduleHop[] | null | undefined
  /** The batch's `beverage_type`: a cider's default schedule has no water day. */
  beverageType?: () => string | null | undefined
  fetchTasks: (batchId: string | number) => Promise<BatchTask[]>
  createTask: (batchId: string | number, data: BatchTaskCreate) => Promise<BatchTask | null>
  updateTask: (
    batchId: string | number,
    taskId: number,
    data: BatchTaskUpdate
  ) => Promise<BatchTask | null>
  deleteTask: (batchId: string | number, taskId: number) => Promise<unknown>
}

export function useBatchTasks(options: BatchTasksOptions) {
  const { batchId, brewDate, hops, beverageType, fetchTasks, createTask, updateTask, deleteTask } = options

  // ── Inline task list ───────────────────────────────────────────────────────────
  const tasks        = ref<BatchTask[]>([])
  const tasksLoading = ref(false)
  const taskSavingId = ref<number | null>(null)
  const newTaskTitle = ref('')
  const addingTask   = ref(false)
  const seeding      = ref(false)
  const editingTask        = ref<BatchTask | null>(null)
  const showTaskEditDialog = ref(false)

  async function loadTasks() {
    tasksLoading.value = true
    tasks.value = await fetchTasks(batchId)
    tasksLoading.value = false
  }

  async function toggleTaskComplete(task: BatchTask) {
    taskSavingId.value = task.id
    const completed_at = task.completed_at ? null : new Date().toISOString()
    const updated = await updateTask(batchId, task.id, { completed_at })
    if (updated) replaceBatchTask(tasks.value, task.id, updated)
    taskSavingId.value = null
  }

  async function removeTask(task: BatchTask) {
    await deleteTask(batchId, task.id)
    tasks.value = tasks.value.filter(t => t.id !== task.id)
  }

  function openTaskEdit(task: BatchTask) {
    editingTask.value = task
    showTaskEditDialog.value = true
  }

  /** Save what the task edit dialog sends for the task it was opened on. */
  async function saveTaskFromDialog(data: BatchTaskUpdate) {
    if (!editingTask.value) return
    taskSavingId.value = editingTask.value.id
    const updated = await updateTask(batchId, editingTask.value.id, data)
    if (updated) replaceBatchTask(tasks.value, editingTask.value!.id, updated)
    taskSavingId.value = null
    editingTask.value = null
  }

  async function addTask() {
    const title = newTaskTitle.value.trim()
    if (!title) return
    addingTask.value = true
    const created = await createTask(batchId, { title, sort_order: tasks.value.length })
    if (created) tasks.value.push(created)
    newTaskTitle.value = ''
    addingTask.value = false
  }

  async function seedDefaults() {
    seeding.value = true
    const results = await Promise.all(
      batchSeedTaskBodies(brewDate(), tasks.value.length, hops?.(), beverageType?.()).map(body => createTask(batchId, body))
    )
    tasks.value.push(...results.filter(Boolean) as BatchTask[])
    seeding.value = false
  }


  // Per-parent "add subtask" state
  const addingSubtaskFor  = ref<number | null>(null)
  const newSubtaskTitle   = ref('')

  async function addSubtask(parentTask: BatchTask) {
    const title = newSubtaskTitle.value.trim()
    if (!title) { addingSubtaskFor.value = null; return }
    addingSubtaskFor.value = null
    newSubtaskTitle.value = ''
    const created = await createTask(batchId, {
      title,
      parent_id: parentTask.id,
      sort_order: batchSubtasksOf(tasks.value, parentTask.id).length,
    })
    if (created) tasks.value.push(created)
  }

  return {
    tasks,
    tasksLoading,
    taskSavingId,
    newTaskTitle,
    addingTask,
    seeding,
    editingTask,
    showTaskEditDialog,
    loadTasks,
    toggleTaskComplete,
    removeTask,
    openTaskEdit,
    saveTaskFromDialog,
    addTask,
    seedDefaults,
    addingSubtaskFor,
    newSubtaskTitle,
    addSubtask,
  }
}
