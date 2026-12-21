/**
 * The beverage filter of the list pages (docs/beverage-types.md): built from
 * the types in the list, hidden while there is only one, and remembered.
 */
import { nextTick, ref } from 'vue'
import { beforeEach, describe, expect, it } from 'vitest'

import { useBeverageTypeFilter } from '@/composables/useBeverageTypeFilter'

interface Row {
  name: string
  beverage_type?: string
}

const BEER: Row = { name: 'Pale Ale', beverage_type: 'beer' }
const OLD: Row = { name: 'From before the column' }
const CIDER: Row = { name: 'Dry Cider', beverage_type: 'cider' }

const STORAGE = (page: string) => `hoppybrew_viewmode_${page}-beverage-type`

// `useViewMode` keeps one ref per key for the life of the module, so each test
// takes a page id of its own.
let n = 0
const page = () => `spec-${++n}`

beforeEach(() => {
  localStorage.clear()
})

describe('with only one type in use', () => {
  it('is hidden and filters nothing', () => {
    const filter = useBeverageTypeFilter<Row>(page(), () => [BEER, OLD])

    expect(filter.visible.value).toBe(false)
    expect(filter.selected.value).toBe('all')
    expect(filter.options.value).toEqual([{ value: 'beer', label: 'Beer' }])
    expect(filter.apply([BEER, OLD])).toEqual([BEER, OLD])
  })

  it('is hidden for an empty or unloaded list', () => {
    expect(useBeverageTypeFilter<Row>(page(), () => []).visible.value).toBe(false)
    expect(useBeverageTypeFilter<Row>(page(), () => null).visible.value).toBe(false)
  })

  it('is hidden when the one type is not beer', () => {
    const filter = useBeverageTypeFilter<Row>(page(), () => [CIDER])

    expect(filter.visible.value).toBe(false)
    expect(filter.apply([CIDER])).toEqual([CIDER])
  })
})

describe('with two types in use', () => {
  it('shows, offers the types in use, and starts on all', () => {
    const filter = useBeverageTypeFilter<Row>(page(), () => [CIDER, BEER])

    expect(filter.visible.value).toBe(true)
    expect(filter.options.value).toEqual([
      { value: 'beer', label: 'Beer' },
      { value: 'cider', label: 'Cider' },
    ])
    expect(filter.selected.value).toBe('all')
    expect(filter.apply([CIDER, BEER, OLD])).toEqual([CIDER, BEER, OLD])
  })

  it('narrows to the chosen type; a row without a type is a beer', () => {
    const filter = useBeverageTypeFilter<Row>(page(), () => [BEER, OLD, CIDER])

    filter.selected.value = 'cider'
    expect(filter.apply([BEER, OLD, CIDER])).toEqual([CIDER])

    filter.selected.value = 'beer'
    expect(filter.apply([BEER, OLD, CIDER])).toEqual([BEER, OLD])
  })

  it('clears back to all', () => {
    const filter = useBeverageTypeFilter<Row>(page(), () => [BEER, CIDER])

    filter.selected.value = 'cider'
    filter.clear()

    expect(filter.selected.value).toBe('all')
    expect(filter.apply([BEER, CIDER])).toEqual([BEER, CIDER])
  })
})

describe('the choice is remembered', () => {
  it('writes it to this browser, per page', async () => {
    const id = page()
    const filter = useBeverageTypeFilter<Row>(id, () => [BEER, CIDER])

    filter.selected.value = 'cider'
    await nextTick()

    expect(localStorage.getItem(STORAGE(id))).toBe('cider')
  })

  it('starts on what was stored', () => {
    const id = page()
    localStorage.setItem(STORAGE(id), 'cider')

    const filter = useBeverageTypeFilter<Row>(id, () => [BEER, CIDER])

    expect(filter.selected.value).toBe('cider')
    expect(filter.apply([BEER, CIDER])).toEqual([CIDER])
  })

  it('ignores a stored word that is not a type', () => {
    const id = page()
    localStorage.setItem(STORAGE(id), 'sake')

    expect(useBeverageTypeFilter<Row>(id, () => [BEER, CIDER]).selected.value).toBe('all')
  })

  it('does not apply a remembered type the list no longer holds', () => {
    // The last cider deleted: a remembered "Cider" would leave an empty list
    // and, with the filter hidden, nothing on screen to undo it.
    const id = page()
    localStorage.setItem(STORAGE(id), 'cider')
    const rows = ref<Row[]>([BEER, CIDER])
    const filter = useBeverageTypeFilter<Row>(id, () => rows.value)
    expect(filter.apply(rows.value)).toEqual([CIDER])

    rows.value = [BEER, OLD]

    expect(filter.visible.value).toBe(false)
    expect(filter.selected.value).toBe('all')
    expect(filter.apply(rows.value)).toEqual([BEER, OLD])
  })
})
