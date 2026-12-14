/**
 * The batch header on a short screen (#716): a phone held sideways has about
 * 390 px of height, and a sticky header took 49 px of it on every phase,
 * under the 48 px app bar. At most 500 px tall it scrolls away with the page,
 * as the stock count's filter bar does (#180); taller, it stays sticky and
 * folds to one line when scrolled, as before.
 *
 * Not sticky, it does not fold either: folded, it would shrink off screen
 * above the page and pull the page up under the brewer's thumb.
 *
 * Nor may its menu pull the page back up: a closing menu hands focus back to
 * its button, and focusing a button that has scrolled away scrolls to it,
 * which undid the menu's "Schedule" jump on a short screen.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { asBatch } from '../utils/batchFixture'
import BatchHeader from '@/components/batch/BatchHeader.vue'

const passThrough = { template: '<div><slot /></div>' }

const BATCH = asBatch({
  id: 7,
  batch_name: 'Citrus IPA',
  batch_number: 12,
  batch_size: 20,
  status: 'fermenting',
  owner_id: 1,
  owner: null,
})

/** The variant for a screen at most 500 px tall (a phone on its side). */
const SHORT_SCREEN = '[@media(max-height:500px)]:'

const realMatchMedia = window.matchMedia
/** The screen's height as the media queries see it. */
const screenHeight = (height: number) => {
  window.matchMedia = vi.fn((query: string) => {
    const max = /max-height:\s*(\d+)px/.exec(query)
    return {
      matches: max ? height <= Number(max[1]) : false,
      media: query,
      onchange: null,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      addListener: vi.fn(),
      removeListener: vi.fn(),
      dispatchEvent: vi.fn(),
    }
  }) as unknown as typeof window.matchMedia
}

/** The menu's content: closing it is the event radix sends before refocusing. */
const menuContent = {
  emits: ['closeAutoFocus'],
  template: '<div data-testid="menu-content"><slot /></div>',
}

const mountHeader = async () => {
  useState<unknown>('current-user', () => null).value = {
    id: 1,
    username: 'u',
    role: 'brewer',
    full_name: 'U',
  }
  useState<boolean>('current-user-loaded', () => false).value = true
  const wrapper = mount(BatchHeader, {
    props: { batch: BATCH, currentPhase: 'fermenting' },
    global: {
      stubs: {
        DropdownMenu: passThrough,
        DropdownMenuTrigger: passThrough,
        DropdownMenuContent: menuContent,
        DropdownMenuLabel: passThrough,
        DropdownMenuSeparator: { template: '<hr />' },
        DropdownMenuItem: passThrough,
        OwnerBadge: true,
        OwnerReassign: true,
      },
    },
  })
  await flushPromises()
  return wrapper
}

const scrollTo = async (y: number) => {
  Object.defineProperty(window, 'scrollY', { value: y, configurable: true })
  window.dispatchEvent(new Event('scroll'))
  await flushPromises()
}

beforeEach(() => {
  ;(globalThis as { clearNuxtState?: () => void }).clearNuxtState?.()
  vi.stubGlobal('fetch', vi.fn())
})

afterEach(async () => {
  await scrollTo(0)
  if (realMatchMedia) window.matchMedia = realMatchMedia
  else delete (window as { matchMedia?: unknown }).matchMedia
  vi.unstubAllGlobals()
})

describe('the batch header on a short screen (#716)', () => {
  it('is not sticky at most 500 px tall', async () => {
    const header = (await mountHeader()).get('[data-testid="batch-header"]')
    const short = header.classes().filter((token) => token.startsWith(SHORT_SCREEN))
    expect(short).toEqual([`${SHORT_SCREEN}static`])
  })

  it('stays sticky otherwise: under the app bar on a phone, at the top on a desktop', async () => {
    const header = (await mountHeader()).get('[data-testid="batch-header"]')
    expect(header.classes()).toEqual(
      expect.arrayContaining(['sticky', 'top-12', 'lg:top-0', 'z-20'])
    )
  })

  it('does not fold when scrolled on a short screen', async () => {
    screenHeight(390)
    const wrapper = await mountHeader()
    await scrollTo(400)
    const header = wrapper.get('[data-testid="batch-header"]')
    expect(header.attributes('data-compact')).toBe('false')
    expect(wrapper.find('[data-testid="batch-header-subtitle"]').exists()).toBe(true)
  })

  it('still folds when scrolled on a tall screen', async () => {
    screenHeight(844)
    const wrapper = await mountHeader()
    await scrollTo(400)
    const header = wrapper.get('[data-testid="batch-header"]')
    expect(header.attributes('data-compact')).toBe('true')
    await scrollTo(0)
    expect(header.attributes('data-compact')).toBe('false')
  })

  it('still folds where the browser cannot say how tall the screen is', async () => {
    delete (window as { matchMedia?: unknown }).matchMedia
    const wrapper = await mountHeader()
    await scrollTo(400)
    expect(wrapper.get('[data-testid="batch-header"]').attributes('data-compact')).toBe('true')
  })
})

describe('closing the batch header menu', () => {
  it('hands focus back to its button without scrolling to it', async () => {
    const wrapper = await mountHeader()
    const button = wrapper.get('button[aria-label="Batch actions"]').element as HTMLButtonElement
    const focus = vi.spyOn(button, 'focus')
    const event = new Event('focusout', { cancelable: true })
    wrapper.findComponent(menuContent).vm.$emit('closeAutoFocus', event)
    expect(event.defaultPrevented).toBe(true)
    expect(focus).toHaveBeenCalledWith({ preventScroll: true })
  })
})
