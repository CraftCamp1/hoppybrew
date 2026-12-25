/**
 * The batch page's Brew Schedule card (#66), split out of
 * pages/batches/[id]/index.vue: what it counts and lists from the tasks it is
 * given, which events its buttons send, and the three boxes it writes back to
 * the page.
 */
import { mount, type VueWrapper } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import BatchBrewScheduleCard from '@/components/batch/schedule/BatchBrewScheduleCard.vue'
import type { BatchTask } from '@/composables/useBatches'

const task = (over: Partial<BatchTask>): BatchTask => ({
  id: 1,
  batch_id: 7,
  parent_id: null,
  title: 'Task',
  is_milestone: false,
  milestone_type: null,
  scheduled_date: null,
  duration_days: null,
  completed_at: null,
  notes: null,
  sort_order: 0,
  ...over,
})

const TASKS: BatchTask[] = [
  task({ id: 1, title: 'Preparation Day', scheduled_date: '2026-12-13', duration_days: 1, completed_at: '2026-12-13T09:00:00Z' }),
  task({ id: 2, title: 'Brew Day', is_milestone: true, milestone_type: 'brew_day', scheduled_date: '2026-12-14' }),
  task({ id: 3, title: 'Mill the grain', parent_id: 2, scheduled_date: '2026-12-14', completed_at: '2026-12-14T08:00:00Z' }),
  task({ id: 4, title: 'Heat strike water', parent_id: 2 }),
  task({ id: 5, title: 'Something special', is_milestone: true, milestone_type: 'unknown' }),
]

const mountCard = (props: Record<string, unknown> = {}) =>
  mount(BatchBrewScheduleCard, {
    props: {
      tasks: TASKS,
      tasksLoading: false,
      seeding: false,
      addingTask: false,
      taskSavingId: null,
      newTaskTitle: '',
      newSubtaskTitle: '',
      addingSubtaskFor: null,
      ...props,
    },
    // Icon comes from the '#components' stand-in, which prints the name on a span.
  })

const buttonWith = (wrapper: VueWrapper, text: string) =>
  wrapper.findAll('button').find((b) => b.text().trim() === text)!
const rows = (wrapper: VueWrapper) => wrapper.findAll('div.group')
const icons = (wrapper: VueWrapper) => wrapper.findAll('[data-icon]').map((i) => i.attributes('data-icon'))

describe('BatchBrewScheduleCard', () => {
  it('counts the top-level tasks that are done, sub-tasks left out', () => {
    const wrapper = mountCard()
    expect(wrapper.text()).toContain('Brew Schedule')
    expect(wrapper.text().replace(/\s+/g, ' ')).toContain('1/3 done')
  })

  it('lists each task with its sub-tasks under it', () => {
    const wrapper = mountCard()
    expect(rows(wrapper).map((r) => r.find('button.truncate').text())).toEqual([
      'Preparation Day', 'Brew Day', 'Mill the grain', 'Heat strike water', 'Something special',
    ])
    // The two sub-tasks sit in the indented block under Brew Day.
    const nested = wrapper.find('div.ml-7')
    expect(nested.findAll('div.group')).toHaveLength(2)
  })

  it('prints the duration and the day, and strikes through what is done', () => {
    const wrapper = mountCard()
    const [prep, brew, mill] = rows(wrapper)
    expect(prep.text().replace(/\s+/g, ' ')).toContain('1d')
    expect(prep.text()).toContain('13 Dec')
    expect(prep.classes()).toContain('opacity-60')
    expect(prep.find('button.truncate').classes()).toContain('line-through')
    expect(prep.find('[data-icon]').attributes('data-icon')).toBe('lucide:circle-check')
    expect(brew.text()).toContain('14 Dec')
    expect(brew.classes()).not.toContain('opacity-60')
    expect(brew.find('[data-icon]').attributes('data-icon')).toBe('lucide:circle')
    expect(mill.find('button.truncate').classes()).toContain('line-through')
  })

  it('marks a milestone with its icon, colour and tooltip, and a star for an unknown kind', () => {
    const wrapper = mountCard()
    const brew = rows(wrapper)[1].find('button[title="Brew Day"]')
    expect(brew.classes()).toContain('text-stage-brewing')
    expect(brew.find('[data-icon]').attributes('data-icon')).toBe('mdi:fire')
    const special = rows(wrapper)[4].find('button[title="Milestone"]')
    expect(special.find('[data-icon]').attributes('data-icon')).toBe('mdi:star')
    expect(rows(wrapper)[0].find('button[title="Brew Day"]').exists()).toBe(false)
  })

  it('sends toggle, edit and remove with the task of the row', async () => {
    const wrapper = mountCard()
    const brew = rows(wrapper)[1]
    await brew.findAll('button')[0].trigger('click')
    await brew.find('button.truncate').trigger('click')
    await brew.find('button[title="Brew Day"]').trigger('click')
    await brew.find('button[title="Edit"]').trigger('click')
    await brew.findAll('button').at(-1)!.trigger('click')
    expect(wrapper.emitted('toggle')).toEqual([[TASKS[1]]])
    expect(wrapper.emitted('edit')).toEqual([[TASKS[1]], [TASKS[1]], [TASKS[1]]])
    expect(wrapper.emitted('remove')).toEqual([[TASKS[1]]])
  })

  it('sends the same three for a sub-task', async () => {
    const wrapper = mountCard()
    const sub = rows(wrapper)[3]
    await sub.findAll('button')[0].trigger('click')
    await sub.find('button.truncate').trigger('click')
    await sub.find('button[title="Edit"]').trigger('click')
    await sub.findAll('button').at(-1)!.trigger('click')
    expect(wrapper.emitted('toggle')).toEqual([[TASKS[3]]])
    expect(wrapper.emitted('edit')).toEqual([[TASKS[3]], [TASKS[3]]])
    expect(wrapper.emitted('remove')).toEqual([[TASKS[3]]])
  })

  it('shows a spinner in place of the bin on the row being saved', () => {
    const wrapper = mountCard({ taskSavingId: 2 })
    const brew = rows(wrapper)[1]
    expect(brew.findAll('[data-icon]').map((i) => i.attributes('data-icon'))).toContain('lucide:loader-circle')
    expect(brew.findAll('[data-icon]').map((i) => i.attributes('data-icon'))).not.toContain('lucide:trash')
    expect(rows(wrapper)[0].findAll('[data-icon]').map((i) => i.attributes('data-icon'))).toContain('lucide:trash')
  })

  it('offers "Seed Defaults" on an empty list and "Add defaults" otherwise', async () => {
    const empty = mountCard({ tasks: [] })
    expect(empty.text()).toContain('No tasks yet')
    expect(empty.text()).not.toContain('done')
    await buttonWith(empty, 'Seed Defaults').trigger('click')
    expect(empty.emitted('seed')).toHaveLength(1)

    const filled = mountCard()
    expect(buttonWith(filled, 'Seed Defaults')).toBeUndefined()
    await buttonWith(filled, 'Add defaults').trigger('click')
    expect(filled.emitted('seed')).toHaveLength(1)
  })

  it('says "Adding…" and disables the button while the defaults are being added', () => {
    const wrapper = mountCard({ tasks: [], seeding: true })
    const button = buttonWith(wrapper, 'Adding…')
    expect(button.attributes('disabled')).toBeDefined()
  })

  it('shows only the spinner while the tasks load', () => {
    const wrapper = mountCard({ tasks: [], tasksLoading: true })
    expect(icons(wrapper)).toContain('lucide:loader-circle')
    expect(wrapper.text()).not.toContain('No tasks yet')
    // With nothing listed yet the header falls to "Add defaults", as on the page.
    expect(buttonWith(wrapper, 'Add defaults')).toBeDefined()
  })

  it('writes the new task title to the page and sends add-task on Enter and on the button', async () => {
    const wrapper = mountCard({ newTaskTitle: 'Rack' })
    const input = wrapper.find('input[placeholder="Add a task… (Enter to save)"]')
    expect((input.element as HTMLInputElement).value).toBe('Rack')
    await input.setValue('Rack to keg')
    expect(wrapper.emitted('update:newTaskTitle')).toEqual([['Rack to keg']])
    await input.trigger('keydown', { key: 'Enter' })
    await wrapper.findAll('button').at(-1)!.trigger('click')
    expect(wrapper.emitted('add-task')).toHaveLength(2)
  })

  it('disables the add button for a blank title and while a task is being added', () => {
    const blank = mountCard({ newTaskTitle: '   ' })
    expect(blank.findAll('button').at(-1)!.attributes('disabled')).toBeDefined()
    const adding = mountCard({ newTaskTitle: 'Rack', addingTask: true })
    expect(adding.findAll('button').at(-1)!.attributes('disabled')).toBeDefined()
    expect(adding.findAll('button').at(-1)!.find('[data-icon]').attributes('data-icon')).toBe('lucide:loader-circle')
  })

  it('opens the sub-task box of a task and clears what was typed', async () => {
    const wrapper = mountCard({ newSubtaskTitle: 'left over' })
    expect(wrapper.find('input[placeholder="Sub-task title… (Enter to save)"]').exists()).toBe(false)
    await rows(wrapper)[0].find('button[title="Add sub-task"]').trigger('click')
    expect(wrapper.emitted('update:addingSubtaskFor')).toEqual([[1]])
    expect(wrapper.emitted('update:newSubtaskTitle')).toEqual([['']])
  })

  it('types a sub-task title into the page, sends add-subtask on Enter and closes on Escape or the cross', async () => {
    const wrapper = mountCard({ addingSubtaskFor: 1, newSubtaskTitle: '' })
    // Preparation Day has no sub-tasks: the box alone opens the indented block.
    const input = wrapper.find('input[placeholder="Sub-task title… (Enter to save)"]')
    expect(input.exists()).toBe(true)
    await input.setValue('Weigh the hops')
    expect(wrapper.emitted('update:newSubtaskTitle')).toEqual([['Weigh the hops']])
    await input.trigger('keydown', { key: 'Enter' })
    expect(wrapper.emitted('add-subtask')).toEqual([[TASKS[0]]])

    await input.trigger('keydown', { key: 'Escape' })
    expect(wrapper.emitted('update:addingSubtaskFor')).toEqual([[null]])
    expect(wrapper.emitted('update:newSubtaskTitle')!.at(-1)).toEqual([''])

    const other = mountCard({ addingSubtaskFor: 1, newSubtaskTitle: 'half typed' })
    await buttonWith(other, '✕').trigger('click')
    expect(other.emitted('update:addingSubtaskFor')).toEqual([[null]])
    expect(other.emitted('update:newSubtaskTitle')).toEqual([['']])
  })
})
