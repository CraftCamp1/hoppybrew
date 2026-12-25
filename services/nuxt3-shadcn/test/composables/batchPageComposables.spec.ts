/**
 * The batch page's stateful composables (#66), split out of
 * pages/batches/[id]/index.vue: useBatchTasks (the Brew Schedule's task list)
 * and useBatchDetail (the batch, the viewed phase, the history, transitions,
 * Duplicate). The page-level specs in test/pages/batchDetail*.spec.ts cover
 * the mount requests, the header note and Delete.
 */
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h } from 'vue'

import { useApi } from '@/composables/useApi'
import { useBatchDetail } from '@/composables/useBatchDetail'
import { useBatches, type BatchTask, type BatchTaskCreate, type BatchTaskUpdate } from '@/composables/useBatches'
import { useBatchTasks } from '@/composables/useBatchTasks'
import { useToast } from '@/composables/useToast'
import { specGlobals } from '../utils/specGlobals'

const { push } = vi.hoisted(() => ({ push: vi.fn() }))
vi.mock('vue-router', () => ({
  useRoute: () => ({ params: { id: '7' }, query: {} }),
  useRouter: () => ({ push, replace: vi.fn(), back: vi.fn() }),
}))

let hosts: Array<{ unmount: () => void }> = []
const withSetup = <T>(fn: () => T): T => {
  let result!: T
  hosts.push(mount(defineComponent({ setup() { result = fn(); return () => h('div') } })))
  return result
}

const task = (id: number, extra: Partial<BatchTask> = {}): BatchTask => ({
  id,
  batch_id: 7,
  parent_id: null,
  title: `Task ${id}`,
  is_milestone: false,
  milestone_type: null,
  scheduled_date: null,
  duration_days: null,
  completed_at: null,
  notes: null,
  sort_order: id,
  ...extra,
})

afterEach(() => {
  for (const host of hosts) host.unmount()
  hosts = []
  vi.useRealTimers()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

describe('useBatchTasks', () => {
  let nextId: number
  let stored: BatchTask[]
  const fetchTasks = vi.fn(async () => stored)
  const createTask = vi.fn(async (_batchId: string | number, data: BatchTaskCreate): Promise<BatchTask | null> =>
    task(nextId++, data as Partial<BatchTask>))
  const updateTask = vi.fn(async (_batchId: string | number, id: number, data: BatchTaskUpdate): Promise<BatchTask | null> =>
    task(id, { ...data, title: data.title ?? `Task ${id}` }))
  const deleteTask = vi.fn(async () => undefined)

  const setup = (
    brewDate: string | null = '2026-12-20',
    hops: Array<{ use?: string; time?: number }> = [{ use: 'Boil', time: 60 }]
  ) =>
    useBatchTasks({
      batchId: '7', brewDate: () => brewDate, hops: () => hops,
      fetchTasks, createTask, updateTask, deleteTask,
    })

  beforeEach(() => {
    nextId = 100
    stored = [task(1), task(2), task(3, { parent_id: 2 })]
    for (const mock of [fetchTasks, createTask, updateTask, deleteTask]) mock.mockClear()
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(new Date('2026-12-12T12:00:00Z'))
  })

  it('loads the tasks, showing the spinner meanwhile', async () => {
    const list = setup()
    const loading = list.loadTasks()
    expect(list.tasksLoading.value).toBe(true)
    await loading
    expect(fetchTasks).toHaveBeenCalledWith('7')
    expect(list.tasks.value.map((t) => t.id)).toEqual([1, 2, 3])
    expect(list.tasksLoading.value).toBe(false)
  })

  it('completes a task now, and un-completes a done one', async () => {
    const list = setup()
    await list.loadTasks()
    await list.toggleTaskComplete(list.tasks.value[0])
    expect(updateTask).toHaveBeenLastCalledWith('7', 1, { completed_at: '2026-12-12T12:00:00.000Z' })
    expect(list.tasks.value[0].completed_at).toBe('2026-12-12T12:00:00.000Z')
    expect(list.taskSavingId.value).toBeNull()

    await list.toggleTaskComplete(list.tasks.value[0])
    expect(updateTask).toHaveBeenLastCalledWith('7', 1, { completed_at: null })
    expect(list.tasks.value[0].completed_at).toBeNull()
  })

  it('marks the task being saved, and keeps the row when the save is refused', async () => {
    const list = setup()
    await list.loadTasks()
    let release!: (value: BatchTask | null) => void
    updateTask.mockImplementationOnce(() => new Promise<BatchTask | null>((resolve) => { release = resolve }))
    const saving = list.toggleTaskComplete(list.tasks.value[1])
    expect(list.taskSavingId.value).toBe(2)
    release(null)
    await saving
    expect(list.taskSavingId.value).toBeNull()
    expect(list.tasks.value[1].completed_at).toBeNull()
  })

  it('removes a task after the request', async () => {
    const list = setup()
    await list.loadTasks()
    await list.removeTask(list.tasks.value[0])
    expect(deleteTask).toHaveBeenCalledWith('7', 1)
    expect(list.tasks.value.map((t) => t.id)).toEqual([2, 3])
  })

  it('adds a task at the end, trimmed, and empties the box', async () => {
    const list = setup()
    await list.loadTasks()
    list.newTaskTitle.value = '  Buy CO2 '
    await list.addTask()
    expect(createTask).toHaveBeenCalledWith('7', { title: 'Buy CO2', sort_order: 3 })
    expect(list.tasks.value.at(-1)?.title).toBe('Buy CO2')
    expect(list.newTaskTitle.value).toBe('')
    expect(list.addingTask.value).toBe(false)
  })

  it('does not add a task with a blank title', async () => {
    const list = setup()
    list.newTaskTitle.value = '   '
    await list.addTask()
    expect(createTask).not.toHaveBeenCalled()
    expect(list.newTaskTitle.value).toBe('   ')
  })

  it('adds a sub-task under its parent, ordered after the parent\'s other sub-tasks', async () => {
    const list = setup()
    await list.loadTasks()
    list.addingSubtaskFor.value = 2
    list.newSubtaskTitle.value = ' Mill the grain '
    await list.addSubtask(list.tasks.value[1])
    expect(createTask).toHaveBeenCalledWith('7', { title: 'Mill the grain', parent_id: 2, sort_order: 1 })
    expect(list.tasks.value.at(-1)).toMatchObject({ title: 'Mill the grain', parent_id: 2 })
    expect(list.addingSubtaskFor.value).toBeNull()
    expect(list.newSubtaskTitle.value).toBe('')
  })

  it('closes the sub-task box without a request when the title is blank', async () => {
    const list = setup()
    await list.loadTasks()
    list.addingSubtaskFor.value = 2
    list.newSubtaskTitle.value = '  '
    await list.addSubtask(list.tasks.value[1])
    expect(createTask).not.toHaveBeenCalled()
    expect(list.addingSubtaskFor.value).toBeNull()
  })

  it('opens the edit dialog on a task and saves what it sends', async () => {
    const list = setup()
    await list.loadTasks()
    list.openTaskEdit(list.tasks.value[1])
    expect(list.showTaskEditDialog.value).toBe(true)
    expect(list.editingTask.value?.id).toBe(2)

    await list.saveTaskFromDialog({ title: 'Renamed', duration_days: 2 })
    expect(updateTask).toHaveBeenCalledWith('7', 2, { title: 'Renamed', duration_days: 2 })
    expect(list.tasks.value[1]).toMatchObject({ id: 2, title: 'Renamed', duration_days: 2 })
    expect(list.editingTask.value).toBeNull()
    expect(list.taskSavingId.value).toBeNull()
  })

  it('saves nothing from the dialog when no task is being edited', async () => {
    const list = setup()
    await list.saveTaskFromDialog({ title: 'Nobody' })
    expect(updateTask).not.toHaveBeenCalled()
  })

  it('seeds the ten default tasks (no Dry Hop for an all-boil batch), dated from the brew day, after the existing ones', async () => {
    const list = setup('2026-12-20')
    await list.loadTasks()
    const seeding = list.seedDefaults()
    expect(list.seeding.value).toBe(true)
    await seeding

    expect(createTask).toHaveBeenCalledTimes(10)
    expect(createTask.mock.calls.map((c) => c[1].title)).not.toContain('Dry Hop')
    expect(createTask.mock.calls[0]).toEqual(['7', {
      title: 'Preparation Day',
      is_milestone: false,
      milestone_type: null,
      scheduled_date: '2026-12-19',
      duration_days: 1,
      sort_order: 3,
    }])
    expect(createTask.mock.calls[9][1]).toMatchObject({ title: 'Ready to Drink', scheduled_date: '2027-01-19', sort_order: 12 })
    expect(list.tasks.value).toHaveLength(13)
    expect(list.seeding.value).toBe(false)
  })

  it('keeps only the default tasks the server accepted', async () => {
    const list = setup(null)
    createTask.mockImplementationOnce(async () => null)
    await list.seedDefaults()
    expect(list.tasks.value).toHaveLength(9)
    expect(createTask.mock.calls.every((c) => c[1].scheduled_date === null)).toBe(true)
  })
})

describe('useBatchTasks Dry Hop', () => {
  it('adds Dry Hop when the batch has a dry-hop addition, timed from it', async () => {
    const created: unknown[] = []
    const list = useBatchTasks({
      batchId: '7',
      brewDate: () => '2026-12-20',
      hops: () => [{ use: 'Boil', time: 60 }, { use: 'Dry Hop', time: 4 }],
      fetchTasks: async () => [],
      createTask: async (_id, body) => { created.push(body); return { id: created.length, ...body } as never },
      updateTask: async () => null,
      deleteTask: async () => null,
    })
    await list.seedDefaults()
    expect(created).toHaveLength(11)
    // Four days in, out at the cold crash (day 14): in on day 10.
    expect(created).toContainEqual(expect.objectContaining({ title: 'Dry Hop', scheduled_date: '2026-12-30' }))
  })
})

describe('useBatchDetail', () => {
  const BATCH = {
    id: 7,
    batch_name: 'Citrus IPA',
    batch_number: 12,
    batch_size: 20,
    brewer: 'Alice',
    brew_date: '2026-12-20T09:00:00Z',
    status: 'planning',
    recipe_id: 3,
    og: 1.06,
    recipe: { name: 'Citrus IPA' },
  }

  type Reply = { status: number; body?: unknown }
  let calls: Array<{ method: string; url: string; body: unknown }>
  let routes: Record<string, Reply>

  const setup = async () => {
    const detail = withSetup(() => useBatchDetail())
    await flushPromises()
    return detail
  }

  beforeEach(() => {
    calls = []
    routes = {
      'GET /batches/7': { status: 200, body: BATCH },
      'GET /batches/7/tasks': { status: 200, body: [task(1)] },
      'GET /batches/7/workflow': { status: 200, body: [{ id: 1, to_status: 'planning' }] },
    }
    push.mockReset()
    specGlobals.clearNuxtState?.()
    useToast().clear()
    vi.stubGlobal('fetch', vi.fn(async (url: string, init: RequestInit = {}) => {
      const method = (init.method || 'GET').toUpperCase()
      calls.push({ method, url, body: init.body ? JSON.parse(String(init.body)) : null })
      const reply = routes[`${method} ${url}`] ?? { status: 200, body: [] }
      return {
        ok: reply.status >= 200 && reply.status < 300,
        status: reply.status,
        statusText: reply.status === 200 ? 'OK' : 'Error',
        json: () => Promise.resolve(reply.body ?? {}),
      }
    }))
    vi.stubGlobal('useApiConfig', () => ({
      apiBaseUrl: '',
      normalizePath: (p: string) => (p.startsWith('/') ? p : `/${p}`),
      buildUrl: (p: string) => p,
    }))
    vi.stubGlobal('useApi', useApi)
    vi.stubGlobal('useBatches', useBatches)
    vi.stubGlobal('useToast', useToast)
    vi.spyOn(console, 'error').mockImplementation(() => {})
  })

  afterEach(() => {
    useToast().clear()
  })

  it('loads the batch, then its tasks, then its history, and views the batch\'s own phase', async () => {
    const detail = await setup()
    expect(calls.map((c) => `${c.method} ${c.url}`)).toEqual([
      'GET /batches/7',
      'GET /batches/7/tasks',
      'GET /batches/7/workflow',
    ])
    expect(detail.currentBatch.value?.batch_name).toBe('Citrus IPA')
    expect(detail.viewingPhase.value).toBe('planning')
    expect(detail.tasks.value.map((t) => t.id)).toEqual([1])
    expect(detail.history.value).toHaveLength(1)
  })

  it('views another phase without a request', async () => {
    const detail = await setup()
    calls.length = 0
    detail.handleViewPhase('fermenting')
    expect(detail.viewingPhase.value).toBe('fermenting')
    expect(calls).toEqual([])
  })

  it('a failed history load does not replace the batch with the error card', async () => {
    routes['GET /batches/7/workflow'] = { status: 500, body: { detail: 'boom' } }
    const detail = await setup()
    expect(detail.history.value).toEqual([])
    expect(detail.error.value).toBeNull()
    expect(detail.currentBatch.value?.id).toBe(7)
  })

  it('Start Brew Day changes the status, then re-reads the batch and the history', async () => {
    const detail = await setup()
    routes['PUT /batches/7/status'] = { status: 200, body: { ...BATCH, status: 'brewing' } }
    routes['GET /batches/7'] = { status: 200, body: { ...BATCH, status: 'brewing' } }
    calls.length = 0
    await detail.startBrewDay()

    // First what it would take from stock (test/composables/batchStockAtBrew.spec.ts).
    expect(calls[0].url).toContain('/batches/7/stock')
    expect(calls.map((c) => `${c.method} ${c.url}`).filter((c) => !/stock|inventory/.test(c))).toEqual([
      'PUT /batches/7/status',
      'GET /batches/7',
      'GET /batches/7/workflow',
    ])
    // `today` is the brewer's calendar day, sent with every status change (#604).
    const status = calls.find((c) => c.method === 'PUT')
    expect(status?.body).toEqual({ status: 'brewing', today: expect.stringMatching(/^\d{4}-\d{2}-\d{2}$/) })
    expect(detail.viewingPhase.value).toBe('brewing')
  })

  it('sends nothing when the batch is already in the phase asked for', async () => {
    routes['GET /batches/7'] = { status: 200, body: { ...BATCH, status: 'fermenting' } }
    const detail = await setup()
    calls.length = 0
    await detail.startFermentation()
    expect(calls).toEqual([])
  })

  it('a refused transition toasts the server\'s sentence and keeps the batch on the page', async () => {
    const detail = await setup()
    routes['PUT /batches/7/status'] = {
      status: 400,
      body: { detail: 'Invalid status transition from planning to conditioning' },
    }
    calls.length = 0
    await detail.startConditioning()

    expect(calls.map((c) => `${c.method} ${c.url}`)).toEqual(['PUT /batches/7/status'])
    expect(detail.error.value).toBeNull()
    expect(detail.currentBatch.value?.status).toBe('planning')
    const toasts = useToast().toasts.value
    expect(toasts).toHaveLength(1)
    expect(toasts[0]).toMatchObject({ variant: 'error', title: 'Could not change phase' })
    expect(toasts[0].message).toContain('Invalid status transition')
  })

  it('Archive waits for the transition and clears its flag whatever the answer', async () => {
    routes['GET /batches/7'] = { status: 200, body: { ...BATCH, status: 'complete' } }
    const detail = await setup()
    routes['PUT /batches/7/status'] = { status: 400, body: { detail: 'No' } }
    const archiving = detail.archiveBatch()
    expect(detail.archiving.value).toBe(true)
    await archiving
    expect(detail.archiving.value).toBe(false)
  })

  it('a saved packaging record re-reads the batch, the tasks and the history; a conditioning one the batch', async () => {
    const detail = await setup()
    calls.length = 0
    // No planned packaging date on the conditioning sheet any more (2.3.0),
    // so no task can have moved.
    await detail.handleConditioningSaved()
    expect(calls.map((c) => `${c.method} ${c.url}`)).toEqual(['GET /batches/7'])
    // Packaging is a transition with a history row, which dates the phase
    // (#637: the two handlers were the same function).
    calls.length = 0
    await detail.handlePackaged()
    expect(calls.map((c) => `${c.method} ${c.url}`)).toEqual([
      'GET /batches/7', 'GET /batches/7/tasks', 'GET /batches/7/workflow',
    ])
    calls.length = 0
    await detail.handleTasteSaved()
    expect(calls.map((c) => `${c.method} ${c.url}`)).toEqual(['GET /batches/7'])
  })

  it('saves an edit and closes the edit dialog; the answer is the batch, so nothing is re-read', async () => {
    const detail = await setup()
    routes['PUT /batches/7'] = { status: 200, body: { ...BATCH, batch_name: 'Renamed' } }
    detail.showEditDialog.value = true
    calls.length = 0
    await detail.saveEditDialog({ batch_name: 'Renamed' })

    expect(calls.map((c) => `${c.method} ${c.url}`)).toEqual(['PUT /batches/7'])
    expect(calls[0].body).toEqual({ batch_name: 'Renamed' })
    expect(detail.showEditDialog.value).toBe(false)
    expect(detail.currentBatch.value?.batch_name).toBe('Renamed')
  })

  it('Duplicate opens the new-batch form with only what a new batch takes', async () => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(new Date('2026-12-12T12:00:00Z'))
    const detail = await setup()
    await detail.duplicateBatch()

    expect(push).toHaveBeenCalledTimes(1)
    const target = push.mock.calls[0][0]
    expect(target.path).toBe('/batches/newBatch')
    const sent = JSON.parse(target.query.duplicate)
    expect(sent).toMatchObject({
      recipe_id: 3,
      batch_name: 'Citrus IPA (Copy)',
      batch_number: 13,
      batch_size: 20,
      brewer: 'Alice',
      status: 'planning',
      brew_date: '2026-12-12T12:00:00.000Z',
    })
    // Not the batch's own id, readings or its nested recipe.
    expect(sent).not.toHaveProperty('id')
    expect(sent).not.toHaveProperty('og')
    expect(sent).not.toHaveProperty('recipe')
  })

  it('the Schedule menu item shows the planning phase, where the Brew Schedule is (#637)', async () => {
    const detail = await setup()
    detail.viewingPhase.value = 'fermenting'
    calls.length = 0
    await detail.openSchedule()
    expect(detail.viewingPhase.value).toBe('planning')
    expect(calls).toEqual([])
  })
})
