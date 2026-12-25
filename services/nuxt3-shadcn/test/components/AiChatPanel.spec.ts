/** The AI chat's button, panel and proposal card. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { effectScope, type EffectScope } from 'vue'
import AiChatButton from '@/components/ai/AiChatButton.vue'
import AiChatPanel from '@/components/ai/AiChatPanel.vue'
import AiProposalCard from '@/components/ai/AiProposalCard.vue'
import { resetAiChat, useAiChat, useAiPage, type AiPage } from '@/composables/useAiChat'
import type { UserRoleName } from '@/composables/useCurrentUser'
import { answer, change, ON, openStream, proposal, reply, serve, type Routes } from '../utils/aiChatApi'
import { specGlobals } from '../utils/specGlobals'

const $ = (id: string) => document.body.querySelector<HTMLElement>(`[data-testid="${id}"]`)
const $$ = (id: string) => [...document.body.querySelectorAll<HTMLElement>(`[data-testid="${id}"]`)]
const click = async (id: string) => {
  $(id)!.click()
  await flushPromises()
}

let wrapper: VueWrapper | null = null
let scope: EffectScope | null = null

const signIn = (role: UserRoleName | null) => {
  specGlobals.useState('current-user').value = role ? { id: 1, username: 'x', role } : null
}

async function open(routes: Routes = {}, page?: AiPage) {
  const api = serve({ 'GET /ai/status': () => reply(ON), ...routes })
  const chat = useAiChat()
  if (page) {
    scope = effectScope()
    scope.run(() => useAiPage(() => page))
  }
  await chat.loadStatus()
  wrapper = mount(AiChatPanel, { attachTo: document.body })
  chat.open.value = true
  await flushPromises()
  return { api, chat }
}

beforeEach(() => {
  specGlobals.clearNuxtState?.()
  specGlobals.useState('current-user', () => null)
  resetAiChat()
})
afterEach(() => {
  wrapper?.unmount()
  scope?.stop()
  wrapper = scope = null
  document.body.innerHTML = ''
  vi.restoreAllMocks()
})

describe('while the chat is off', () => {
  it('there is no button and no panel', async () => {
    serve({ 'GET /ai/status': () => reply({ enabled: false }) })
    const chat = useAiChat()
    await chat.loadStatus()
    chat.open.value = true
    const button = mount(AiChatButton)
    wrapper = mount(AiChatPanel, { attachTo: document.body })
    await flushPromises()
    expect(button.html()).toBe('<!--v-if-->')
    expect($('ai-panel')).toBeNull()
  })
})

describe('the panel', () => {
  it('has a name, says who gets the question and suggests something', async () => {
    await open()
    const panel = $('ai-panel')!
    expect(panel.getAttribute('role')).toBe('dialog')
    expect(document.getElementById(panel.getAttribute('aria-labelledby')!)!.textContent).toBe('AI chat')
    expect($('ai-footnote')!.textContent).toContain('go to OpenAI')
    expect($('ai-footnote')!.textContent).toContain('3 of 50')
    expect($$('ai-suggestion').map((b) => b.textContent!.trim())).toEqual([
      'Create a new recipe', 'What can I brew with my stock', 'Brewing basics',
    ])
    expect($('ai-page')).toBeNull()
  })

  it('follows the page, and "Modify this recipe" waits for the wish', async () => {
    const { chat } = await open({}, { kind: 'recipe', id: 3, name: 'House Pale' })
    expect($('ai-page')!.textContent!.trim()).toBe('Look at the recipe House Pale')
    expect($$('ai-suggestion')[0]!.textContent!.trim()).toBe('Modify this recipe')
    await click('ai-suggestion')
    expect(chat.draft.value).toBe('Change this recipe: ')
    expect(chat.busy.value).toBe(false)
  })

  it('asks with Enter, not with Shift+Enter, and can be stopped', async () => {
    const stream = openStream()
    const { api, chat } = await open({
      'POST /ai/chat': () => stream.response,
      'POST /ai/chats/9/stop': () => reply(null, 204),
    })
    const box = $('ai-input') as HTMLTextAreaElement
    box.value = 'How?'
    box.dispatchEvent(new Event('input'))
    box.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', shiftKey: true, bubbles: true }))
    expect(chat.busy.value).toBe(false)
    box.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }))
    await flushPromises()
    expect($('ai-question')!.textContent).toContain('How?')
    expect($('ai-status')!.textContent).toBe('Thinking')
    expect($('ai-send')).toBeNull()
    stream.event({ type: 'start', chat_id: 9, title: 'How?' })
    stream.event({ type: 'text', delta: 'Like **so**' })
    await flushPromises()
    expect($('ai-answer')!.querySelector('strong')!.textContent).toBe('so')
    expect($('ai-answer')!.getAttribute('aria-busy')).toBe('true')
    await click('ai-stop')
    expect(api.calls()).toContain('POST /ai/chats/9/stop')
    stream.event({ type: 'done', message: answer({ text: 'Like **so**', status: 'stopped' }) })
    stream.end()
    await flushPromises()
    expect($('ai-answer')!.textContent).toContain('Stopped.')
    expect($('ai-usage')!.textContent).toContain('1,200 tokens read, 34 written')
    expect($('ai-status')!.textContent).toBe('The answer was stopped')
  })

  it('shows what went wrong in the answer', async () => {
    const stream = openStream()
    const { chat } = await open({ 'POST /ai/chat': () => stream.response })
    chat.send('Hi')
    await flushPromises()
    stream.event({ type: 'done', message: answer({
      text: '', status: 'error', notice: { code: 'bad_key', message: 'The AI provider refused the key.' } }) })
    stream.end()
    await flushPromises()
    expect($('ai-notice')!.getAttribute('role')).toBe('alert')
    expect($('ai-notice')!.textContent).toContain('refused the key')
  })

  it('opens, deletes and clears the history', async () => {
    let chats = [
      { id: 9, title: 'Hops', updated_at: '2026-12-20T10:00:00Z' },
      { id: 8, title: 'Malt', updated_at: '2026-12-19T10:00:00Z' },
    ]
    const { api, chat } = await open({
      'GET /ai/chats': () => reply(chats),
      'GET /ai/chats/9': () => reply({ ...chats[0], messages: [answer({ text: 'About hops' })] }),
      'DELETE /ai/chats/8': () => {
        chats = chats.slice(0, 1)
        return reply(null, 204)
      },
      'DELETE /ai/chats': () => {
        chats = []
        return reply(null, 204)
      },
    })
    const sure = async () => {
      const buttons = [...document.body.querySelectorAll<HTMLElement>('[role="alertdialog"] button')]
      buttons.find((b) => /^Delete/.test(b.textContent!.trim()))!.click()
      await flushPromises()
      await new Promise((resolve) => setTimeout(resolve, 0))
      await flushPromises()
    }
    await click('ai-history-toggle')
    expect($$('ai-history-open').length).toBe(2)
    $$('ai-history-delete')[1]!.click()
    await flushPromises()
    expect(api.calls()).not.toContain('DELETE /ai/chats/8')
    await sure()
    expect($$('ai-history-open').length).toBe(1)
    await click('ai-history-open')
    expect($('ai-answer')!.textContent).toContain('About hops')
    expect(chat.chatId.value).toBe(9)
    await click('ai-history-toggle')
    await click('ai-history-delete-all')
    await sure()
    expect($('ai-history')!.textContent).toContain('No chats yet')
    expect(chat.messages.value).toEqual([])
  })
})

describe('profiles for a batch', () => {
  const batchCard = (more = {}) => proposal({
    kind: 'batch', batch_id: 5, name: 'House Pale - Batch 1', reason: 'Crisp and dry.',
    figures: { before: null, after: {} }, facts: [], ingredients: [],
    changes: [change({ group: 'Mash', label: 'Mash', before: null, after: 'Single step\n66 °C', kind: 'added' })],
    ...more,
  })
  const show = (more = {}) => mount(AiProposalCard, {
    props: { proposal: batchCard(more) }, global: { stubs: { NuxtLink: { template: '<a><slot /></a>' } } },
  })

  it('are applied with one click, and offer no recipe to save', async () => {
    const api = serve({ 'POST /ai/proposals/7/accept': () => reply(batchCard({ status: 'accepted' })) })
    const w = show()
    expect(w.text()).toContain('Suggested profiles')
    expect(w.text()).toContain('Single step')
    expect(w.find('[data-testid="ai-proposal-figures"]').exists()).toBe(false)
    expect(w.find('[data-testid="ai-accept-new"]').exists()).toBe(false)
    await w.get('[data-testid="ai-accept-batch"]').trigger('click')
    await flushPromises()
    expect(api.bodies('POST /ai/proposals/7/accept')).toEqual([{ mode: 'update' }])
  })

  it('say when they were applied, and when they no longer can be', () => {
    expect(show({ status: 'accepted' }).get('[data-testid="ai-proposal-saved"]').text()).toContain('Applied to the batch.')
    const stale = show({ stale: true })
    expect(stale.get('[data-testid="ai-proposal-stale"]').text()).toContain('The batch or a profile has changed')
    expect(stale.find('[data-testid="ai-accept-batch"]').exists()).toBe(false)
  })
})

describe('a proposal', () => {
  const card = (more = {}, page?: AiPage) => {
    if (page) {
      scope = effectScope()
      scope.run(() => useAiPage(() => page))
    }
    return mount(AiProposalCard, { props: { proposal: proposal(more) }, global: { stubs: { NuxtLink: { template: '<a><slot /></a>' } } } })
  }
  const has = (w: VueWrapper, id: string) => w.find(`[data-testid="${id}"]`).exists()

  it('shows the figures and the recipe, and saves on a click only', async () => {
    const api = serve({ 'POST /ai/proposals/7/accept': () => reply(proposal({ status: 'accepted', saved_recipe_id: 4 })) })
    const w = card()
    expect(w.get('[data-testid="ai-proposal-figures"]').text()).toBe('OG1.042FG1.012ABV3.9%IBU31Colour20 EBC')
    expect(w.text()).toContain('Maris Otter')
    expect(api.calls()).toEqual([])
    expect(has(w, 'ai-accept-update')).toBe(false)
    await w.get('[data-testid="ai-accept-new"]').trigger('click')
    expect(api.bodies('POST /ai/proposals/7/accept')).toEqual([{ mode: 'new' }])
  })

  it('leaves out what a cider does not have', () => {
    const w = card({ beverage_type: 'cider', figures: { before: null, after: { og: 1.05, fg: 1, abv: 6.6, ibu: null, colour_ebc: null } } })
    expect(w.get('[data-testid="ai-proposal-figures"]').text()).toBe('OG1.050FG1.000ABV6.6%')
    expect(w.text()).toContain('Suggested cider recipe')
  })

  it('shows a change before and after, and offers both ways to save it', () => {
    const w = card({
      kind: 'change', recipe_id: 3, changes: [change(), change({ kind: 'added', label: 'Citra', before: null })],
      figures: { before: { og: 1.042, fg: 1.01, abv: 4.2, ibu: 20, colour_ebc: 20 }, after: proposal().figures.after },
    })
    expect(w.get('[data-testid="ai-proposal-changes"]').text()).toContain('Before: 40 g')
    expect(w.get('[data-testid="ai-proposal-figures"]').text()).toContain('IBU31 was 20')
    expect(w.get('[data-testid="ai-proposal-figures"]').text()).not.toContain('was 1.042')
    expect(has(w, 'ai-accept-update') && has(w, 'ai-accept-new') && has(w, 'ai-dismiss')).toBe(true)
  })

  it('cannot update a recipe that changed, or one being edited', () => {
    const stale = card({ kind: 'change', recipe_id: 3, stale: true })
    expect(has(stale, 'ai-accept-update')).toBe(false)
    expect(has(stale, 'ai-accept-new')).toBe(true)
    expect(stale.get('[data-testid="ai-proposal-stale"]').text()).toContain('has changed')
    const edited = card({ kind: 'change', recipe_id: 3 }, { kind: 'recipe', id: 3, name: 'x', editing: true })
    expect(edited.get('[data-testid="ai-accept-update"]').attributes('disabled')).toBeDefined()
    expect(edited.text()).toContain('You are editing this recipe')
  })

  it('a viewer reads it and can only dismiss it', () => {
    signIn('viewer')
    const w = card()
    expect(has(w, 'ai-accept-new')).toBe(false)
    expect(has(w, 'ai-dismiss')).toBe(true)
    expect(w.get('[data-testid="ai-proposal-viewer"]').text()).toContain('viewer')
  })

  it('shows the reason when it is refused, and nothing to press once decided', async () => {
    serve({ 'POST /ai/proposals/7/accept': () => reply({ detail: 'That name is taken.' }, 422) })
    const w = card()
    await w.get('[data-testid="ai-accept-new"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="ai-proposal-error"]').text()).toBe('That name is taken.')
    for (const status of ['accepted', 'dismissed', 'replaced']) {
      expect(card({ status, saved_recipe_id: 4 }).findAll('button').length).toBe(0)
    }
  })
})
