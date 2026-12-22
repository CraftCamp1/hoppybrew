/**
 * The Share dialog and the credit on a copy (docs/shared-recipes.md). What
 * matters most: nothing can be opened or copied while what is on screen is
 * not what would go out. The radix dialog portals into `document.body`.
 */
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import ShareRecipeDialog from '@/components/recipe/shared/ShareRecipeDialog.vue'
import SharedRecipeCredit from '@/components/recipe/shared/SharedRecipeCredit.vue'
import type { SharePreview } from '@/types/sharedRecipe'
import { PREVIEW, answerWith, type Sent } from '../utils/sharedRecipes'

const el = <T extends HTMLElement = HTMLElement>(id: string) =>
  document.querySelector<T>(`[data-testid="${id}"]`)
const box = (id: string) => document.querySelector<HTMLInputElement>(`#${id}`)!

function type(id: string, text: string) {
  const field = el<HTMLInputElement>(id)!
  field.value = text
  field.dispatchEvent(new Event('input', { bubbles: true }))
}

let wrapper: VueWrapper
let sent: Sent[]
async function open(answer: (sent: Sent) => SharePreview | [number, unknown] | Promise<SharePreview>) {
  sent = answerWith(answer)
  wrapper = mount(ShareRecipeDialog, {
    props: { open: true, recipeId: 5, recipeName: 'Garden Ale' },
    global: { stubs: { Icon: true } },
    attachTo: document.body,
  })
  await vi.advanceTimersByTimeAsync(1)
  await flushPromises()
}

beforeEach(() => {
  vi.useFakeTimers()
})
afterEach(() => {
  wrapper?.unmount()
  document.body.innerHTML = ''
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

describe('sharing a recipe', () => {
  it('shows the file word for word, and opens the form in a new tab', async () => {
    await open(() => PREVIEW())
    expect(sent).toEqual([{ method: 'POST', path: '/recipes/5/share', body: {} }])
    expect(el<HTMLTextAreaElement>('share-text')!.value).toBe(PREVIEW().text)
    const link = el<HTMLAnchorElement>('share-open-form')!
    expect(link.href).toBe(PREVIEW().submit_url)
    expect([link.target, link.rel]).toEqual(['_blank', 'noopener noreferrer'])
    // Filling the boxes in from the answer is not a change to ask about.
    await vi.advanceTimersByTimeAsync(1000)
    expect(sent).toHaveLength(1)
  })

  it('offers nothing to open or copy until a change is on screen', async () => {
    let release: (preview: SharePreview) => void = () => undefined
    await open((s) =>
      s.body && 'author' in s.body
        ? new Promise<SharePreview>((resolve) => { release = resolve })
        : PREVIEW()
    )
    type('share-author', 'Kim')
    await vi.advanceTimersByTimeAsync(1)
    expect(el('share-open-form')).toBeNull()
    expect(el<HTMLButtonElement>('share-copy')!.disabled).toBe(true)
    expect(sent).toHaveLength(1)
    await vi.advanceTimersByTimeAsync(400)
    expect(sent[1].body).toEqual({
      author: 'Kim', description: 'Bright.', include_notes: false, brewed: false, confirmed: false,
    })
    expect(el('share-open-form')).toBeNull()
    release(PREVIEW({ author: 'Kim', text: '{"author": "Kim"}' }))
    await flushPromises()
    expect(el<HTMLTextAreaElement>('share-text')!.value).toContain('Kim')
    expect(el('share-open-form')).not.toBeNull()
  })

  it('leaves the notes out until they are ticked', async () => {
    await open((s) => PREVIEW({ include_notes: !!s.body?.include_notes }))
    expect(box('share-notes').checked).toBe(false)
    box('share-notes').click()
    await vi.advanceTimersByTimeAsync(1)
    await flushPromises()
    expect(sent.at(-1)!.body).toMatchObject({ include_notes: true })
  })

  it('asks "did you write this?" when the recipe names somebody else', async () => {
    await open((s) => PREVIEW({ written_by: 'Robin', ready: !!s.body?.confirmed }))
    expect(el('share-did-you-write')!.textContent).toContain('Robin')
    expect(el('share-open-form')).toBeNull()
    box('share-confirmed').click()
    await vi.advanceTimersByTimeAsync(1)
    await flushPromises()
    expect(el('share-open-form')).not.toBeNull()
  })

  it('names what is missing', async () => {
    await open(() => PREVIEW({ ready: false, problems: ['Write a short description.'], form_url: null, submit_url: null }))
    expect(el('share-problems')!.textContent).toContain('Write a short description.')
    expect(el<HTMLButtonElement>('share-open-form-off')!.disabled).toBe(true)
  })

  it('has the text copied and pasted when it does not fit in an address', async () => {
    const writeText = vi.fn().mockResolvedValue(undefined)
    vi.stubGlobal('navigator', { clipboard: { writeText }, userAgent: '' })
    await open(() => PREVIEW({ too_long: true, submit_url: null }))
    expect(el('share-too-long')!.textContent).toContain('paste the whole text')
    expect(el<HTMLAnchorElement>('share-open-form')!.href).toBe(PREVIEW().form_url)
    el('share-copy')!.click()
    await flushPromises()
    expect(writeText).toHaveBeenCalledWith(PREVIEW().text)
    expect(el('share-copied')!.textContent).toContain('Paste it')
  })

  it('offers the text alone for a collection without a known form', async () => {
    await open(() => PREVIEW({ form_url: null, submit_url: null }))
    expect(el('share-no-form')).not.toBeNull()
    expect(el('share-open-form')).toBeNull()
    expect(el('share-open-form-off')).toBeNull()
    expect(el<HTMLButtonElement>('share-copy')!.disabled).toBe(false)
  })

  it('shows only the reason when the server refuses', async () => {
    await open(() => [409, { detail: 'It is in the shared recipes already.' }])
    expect(el('share-refused')!.textContent).toContain('already')
    expect(el('share-text')).toBeNull()
    expect(el('share-copy')).toBeNull()
  })
})

describe('the credit on a copy', () => {
  it('names the author, the licence, the source and the earlier recipe', () => {
    wrapper = mount(SharedRecipeCredit, {
      props: {
        copy: true, showStyle: true,
        source: {
          name: 'House Ale', author: 'Sam', licence: 'CC-BY-4.0', url: 'javascript:alert(1)',
          copied_on: '2026-12-20', style: { name: 'Dry Stout', guide: 'Guide 2026' },
          based_on: { name: 'Old Ale', author: 'Kim', licence: 'CC-BY-4.0', url: 'https://example.org/old' },
        },
      },
      global: { stubs: { Icon: true } },
    })
    const text = wrapper.text()
    for (const words of ['House Ale', 'Sam', 'CC BY 4.0', '20 Dec 2026', 'Dry Stout (Guide 2026)', 'Old Ale', 'by Kim']) {
      expect(text).toContain(words)
    }
    // Not a web address, so not a link.
    expect(wrapper.find('[data-testid="shared-recipe-link"]').exists()).toBe(false)
  })
})
