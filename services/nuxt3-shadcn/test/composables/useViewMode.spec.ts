import { describe, it, expect, beforeEach } from 'vitest'
import { useViewMode } from '@/composables/useViewMode'

const KEY = () => 'k-' + Math.random().toString(36).slice(2)

describe('useViewMode', () => {
  beforeEach(() => localStorage.clear())

  it('returns the default on first use', () => {
    const mode = useViewMode(KEY(), 'grid')
    expect(mode.value).toBe('grid')
  })

  it('hydrates from a previously stored value', () => {
    const key = KEY()
    localStorage.setItem(`hoppybrew_viewmode_${key}`, 'table')
    const mode = useViewMode<'grid' | 'table'>(key, 'grid', ['grid', 'table'])
    expect(mode.value).toBe('table')
  })

  it('ignores a stored value outside the allow-list', () => {
    const key = KEY()
    localStorage.setItem(`hoppybrew_viewmode_${key}`, 'bogus')
    const mode = useViewMode<'grid' | 'table'>(key, 'grid', ['grid', 'table'])
    expect(mode.value).toBe('grid')
  })

  it('persists changes to localStorage', async () => {
    const key = KEY()
    const mode = useViewMode<'grid' | 'table'>(key, 'grid', ['grid', 'table'])
    mode.value = 'table'
    await nextTick()
    expect(localStorage.getItem(`hoppybrew_viewmode_${key}`)).toBe('table')
  })

  it('returns the same shared ref for the same key', () => {
    const key = KEY()
    const a = useViewMode(key, 'grid')
    const b = useViewMode(key, 'grid')
    expect(a).toBe(b)
  })
})
