/** Make it mine: the page, from the plan to the saved version. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { ref } from 'vue'
import { NOW, examplePlan } from '../fixtures/makeItMine'
import { specGlobals } from '../utils/specGlobals'

const error = vi.hoisted(() => vi.fn())
vi.mock('@/composables/useToast', () => ({ useToast: () => ({ error }) }))
vi.mock('@/composables/useEquipment', () => ({ useEquipment: () => ({ listEquipment: async () => [{ id: 3, name: 'Big pot' }] }) }))

const chat = { enabled: ref(false), draft: ref(''), open: ref(false), newChat: vi.fn() }
vi.mock('@/composables/useAiChat', () => ({ useAiChat: () => chat, useAiPage: () => {} }))

const FIGURES = { og: 1.062, fg: 1.012, abv: 6.6, ibu: 24, srm: 18 }
const startBatch = vi.fn(async (_body: unknown) => ({ id: 9 }))
const push = vi.fn()
const readOnly = ref(false)
let plan: ReturnType<typeof examplePlan>
let refusal: string | null
let sent: { url: string; body: any }[]
let wrapper: VueWrapper<any>

const settle = async () => {
  await flushPromises()
  await vi.advanceTimersByTimeAsync(400)
  await flushPromises()
}
async function open() {
  const { default: Page } = await import('@/pages/recipes/[id]/make-it-mine.vue')
  wrapper = mount(Page, {
    attachTo: document.body,
    global: { stubs: { Icon: true, BeerGlass: true, FlavourComparison: { props: ['original', 'yours'], template: '<div data-testid="comparison" />' }, NuxtLink: { props: ['to'], template: '<a :href="to"><slot /></a>' } } },
  })
  await settle()
}
const by = (id: string) => wrapper.get(`[data-testid="${id}"]`)
const button = (text: string, within: any = wrapper) => within.findAll('button').find((one: any) => one.text().includes(text))!

beforeEach(() => {
  vi.useFakeTimers({ now: NOW })
  localStorage.clear()
  specGlobals.clearNuxtState?.()
  plan = examplePlan()
  refusal = null
  sent = []
  readOnly.value = false
  chat.enabled.value = false
  vi.clearAllMocks()
  specGlobals.definePageMeta = vi.fn()
  specGlobals.useHead = vi.fn()
  vi.stubGlobal('useRoute', () => ({ params: { id: '7' }, query: {} }))
  vi.stubGlobal('useRouter', () => ({ push }))
  vi.stubGlobal('useBatches', () => ({ startBatch }))
  vi.stubGlobal('useCurrentUser', () => ({ loaded: ref(true), readOnly, load: vi.fn() }))
  vi.stubGlobal('fetch', vi.fn(async (url: string, init: RequestInit = {}) => {
    const answer = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
    if (init.method !== 'POST') return url.includes('make-it-mine') && !refusal ? answer(plan) : url.includes('make-it-mine') ? answer({ detail: refusal }, 409) : answer({})
    sent.push({ url, body: JSON.parse(String(init.body)) })
    if (url.endsWith('/figures')) return answer({ original: FIGURES, yours: { ...FIGURES, ibu: 26 } })
    return refusal ? answer({ detail: refusal }, 409) : answer({ recipe: { ...plan.recipe, id: 12, name: 'My Example Dark Ale' }, shopping_rows: 7 }, 201)
  }))
})
afterEach(() => {
  wrapper?.unmount()
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

describe('Make it mine', () => {
  it('starts from the original size and the shops that can be compared', async () => {
    await open()
    expect(by('mine-figures').text()).toMatch(/IBU26was 24/)
    expect((by('litres').element as HTMLInputElement).value).toBe('20')
    expect(by('need-f1').text()).toContain('buy 4 × 1 kg at Example Homebrew Shop')
    expect(by('need-f3').text()).toContain('Supermarket')
    // No delivery price: left out, and said why.
    expect((by('shop-3').get('input').element as HTMLInputElement).checked).toBe(false)
    expect(by('shop-3').text()).toContain('Its delivery prices are not entered')
    expect(wrapper.findAll('[data-testid^="way-"]').map((way) => way.get('span').text())).toEqual(['Closest to the original', 'One shop'])
  })

  it('follows another size, another way to buy and a typed number of packs', async () => {
    await open()
    await by('litres').setValue('40')
    await settle()
    expect(by('need-f1').text()).toContain('8 kg')
    expect(sent.at(-1)!.body).toMatchObject({ batch_size: 40 })

    await by('way-one').trigger('click')
    expect(by('need-f2').text()).toContain('Dark caramel malt')
    expect(by('need-f2').text()).toContain('Less raisin.')
    expect(wrapper.text()).toContain('Dark caramel malt is 7% of the malt.')

    const packs = wrapper.get('[aria-label="How many of Pilsner 1 kg"]')
    await packs.setValue('10')
    expect(by('parcel-1').text()).toContain('10 × 1 kg')
  })

  it('takes from the shelf only when asked, and gives it back', async () => {
    await open()
    expect(by('need-f1').text()).not.toContain('from your shelf')
    await by('use-shelf').trigger('click')
    expect(by('need-f1').text()).toMatch(/1.5 kg from your shelf · buy 3 × 1 kg/)
    await button('Buy it all', by('need-f1')).trigger('click')
    expect(by('need-f1').text()).toContain('buy 4 × 1 kg')
  })

  it('takes another ingredient and another amount, which keeps its share when the size changes', async () => {
    await open()
    const need = by('need-f2')
    await need.get('[aria-label="Change Special B"]').trigger('click')
    await need.get('select').setValue('caramel-dark')
    expect(need.text()).toContain('Close')
    await need.get('input').setValue('0,5')
    expect(need.text()).toContain('500 g')
    await button('50').trigger('click')
    expect(by('need-f2').text()).toContain('1.25 kg')
  })

  it('saves it under its own name with the shopping list, and plans the brew', async () => {
    await open()
    expect((by('mine-name').element as HTMLInputElement).value).toBe('My Example Dark Ale')
    await wrapper.get('form').trigger('submit')
    await settle()
    const { url, body } = sent.at(-1)!
    expect(url).toMatch(/\/recipes\/7\/make-it-mine$/)
    expect(body).toMatchObject({ name: 'My Example Dark Ale', batch_size: 20, equipment_id: null })
    expect(body.shopping.map((row: any) => row.category)).toContain('shipping')
    expect(by('mine-saved').text()).toContain('7 lines went on your shopping list. Nothing is ordered yet.')

    await by('plan-brew').trigger('click')
    await settle()
    expect(startBatch.mock.calls[0][0]).toMatchObject({ recipe_id: 12 })
    expect(push).toHaveBeenCalledWith('/batches/9')
  })

  it('says why it cannot be done, and what a refused save said', async () => {
    refusal = 'Only a beer can be made yours.'
    await open()
    expect(by('make-it-mine-error').text()).toContain('Only a beer can be made yours.')
    refusal = null
    await button('Try again').trigger('click')
    await settle()
    refusal = 'You have a recipe with this name already.'
    await wrapper.get('form').trigger('submit')
    await settle()
    expect(wrapper.get('[role="alert"]').text()).toBe('You have a recipe with this name already.')
    expect(wrapper.find('[data-testid="mine-saved"]').exists()).toBe(false)
  })

  it('offers the AI only where there is one, and writes the question without sending it', async () => {
    await open()
    expect(wrapper.find('[data-testid="ask-ai"]').exists()).toBe(false)
    chat.enabled.value = true
    await flushPromises()
    await by('ask-ai').trigger('click')
    expect(chat.newChat).toHaveBeenCalledOnce()
    expect(chat.draft.value).toContain('to 20 litres with what I can buy')
    expect(chat.open.value).toBe(true)
  })

  it('has nothing to save with for a viewer, and a way in without shops', async () => {
    readOnly.value = true
    plan.shops = []
    for (const group of Object.values(plan.groups)) group.offers = []
    await open()
    expect(by('no-shops').text()).toContain('No shop in your catalogue sells any of this yet.')
    expect(wrapper.find('[data-testid="mine-save"]').exists()).toBe(false)
    expect(wrapper.text()).toContain('Your account can look but not save.')
  })
})
