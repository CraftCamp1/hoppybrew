/** Settings, AI chat: the key goes in and only its last characters come back. */
import { beforeEach, describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import AiChatCard from '@/components/settings/AiChatCard.vue'
import { resetAiChat } from '@/composables/useAiChat'
import type { AiSettings } from '@/types/aiChat'
import { ON, reply, serve, type Routes } from '../utils/aiChatApi'

const PROVIDERS = [
  { key: 'mistral', label: 'Mistral', recommended: true, suggested_model: 'big-latest' },
  { key: 'anthropic', label: 'Anthropic (Claude)' },
  { key: 'openai', label: 'OpenAI' },
  { key: 'compatible', label: 'Local or other (OpenAI-compatible)' },
]
const settings = (more: Partial<AiSettings> = {}): AiSettings => ({
  provider: null, base_url: null, model: null, enabled: false, daily_limit: 50, has_key: false,
  key_hint: null, key_from_environment: false, environment_key_unused: false, providers: PROVIDERS, ...more,
})
const PUT = 'PUT /ai/admin/settings'

async function card(initial = settings(), routes: Routes = {}) {
  const api = serve({
    'GET /ai/status': () => reply(ON),
    'GET /ai/admin/settings': () => reply(initial),
    [PUT]: (init) => {
      const { api_key: key, ...body } = JSON.parse(String(init?.body))
      return reply(settings({ ...initial, ...body, has_key: key === undefined ? initial.has_key : !!key, key_hint: key ? '••••••••' : null }))
    },
    ...routes,
  })
  const w = mount(AiChatCard)
  await flushPromises()
  const get = (id: string) => w.get(`[data-testid="${id}"]`)
  const has = (id: string) => w.find(`[data-testid="${id}"]`).exists()
  const press = async (id: string) => {
    await get(id).trigger('click')
    await flushPromises()
  }
  return { api, w, get, has, press }
}

beforeEach(() => resetAiChat())

describe('AiChatCard', () => {
  it('starts with nothing chosen and explains where questions go', async () => {
    const { w, has, get } = await card()
    expect(has('ai-key')).toBe(false)
    expect(get('ai-test').attributes('disabled')).toBeDefined()
    expect(w.text()).toContain('Names and email addresses of users, prices, suppliers, orders and device tokens are never sent.')
    await get('ai-provider').setValue('anthropic')
    expect(get('ai-what-is-sent').text()).toContain('goes to Anthropic (Claude)')
    expect(get('ai-what-is-sent').text()).toContain('bills whoever the key belongs to')
    expect(has('ai-address')).toBe(false)
  })

  it('suggests Mistral to somebody without a preference, and says what it needs', async () => {
    const { get, has } = await card()
    const choices = get('ai-provider').findAll('option').map((option) => option.text())
    expect(choices.slice(0, 3)).toEqual(['Choose one', 'Mistral (recommended)', 'Anthropic (Claude)'])
    expect(get('ai-recommendation').text()).toContain('We suggest Mistral')
    await get('ai-provider').setValue('mistral')
    expect(has('ai-recommendation')).toBe(false)
    expect(get('ai-mistral-setup').text()).toContain('The free plan does not include')
    expect(get('ai-mistral-setup').text()).toContain('switch off the use of your data')
    expect((get('ai-model').element as HTMLInputElement).value).toBe('big-latest')
    await get('ai-provider').setValue('openai')
    expect(has('ai-mistral-setup')).toBe(false)
    expect((get('ai-model').element as HTMLInputElement).value).toBe('')
  })

  it('does not push it on somebody who has chosen', async () => {
    const { has, get } = await card(settings({ provider: 'anthropic', model: 'm', has_key: true }))
    expect(has('ai-recommendation')).toBe(false)
    expect(has('ai-mistral-setup')).toBe(false)
    expect((get('ai-model').element as HTMLInputElement).value).toBe('m')
  })

  it('saves what was typed and forgets the key', async () => {
    const { api, get, press } = await card()
    await get('ai-provider').setValue('openai')
    await get('ai-key').setValue(' sk-fake ')
    await get('ai-model').setValue('m-1')
    await get('ai-limit').setValue('20')
    await get('ai-enabled').setValue(true)
    await press('ai-save')
    expect(api.bodies(PUT)).toEqual([
      { provider: 'openai', model: 'm-1', enabled: true, daily_limit: 20, api_key: 'sk-fake' },
    ])
    expect((get('ai-key').element as HTMLInputElement).value).toBe('')
    expect(get('ai-settings-message').text()).toBe('Saved. The AI chat is on.')
    expect(api.calls()).toContain('GET /ai/status')
    await press('ai-save')
    expect(api.bodies(PUT)[1]).not.toHaveProperty('api_key')
  })

  it('says that a move drops the saved key', async () => {
    const { get, has } = await card(settings({
      provider: 'compatible', base_url: 'http://a/v1', model: 'm', has_key: true, key_hint: '••••••••WXYZ' }))
    expect(get('ai-key-set').text()).toContain('WXYZ')
    await get('ai-address').setValue('http://b/v1')
    expect(has('ai-key-set')).toBe(false)
    expect(get('ai-key-moved').text()).toContain('Saving removes it')
    await get('ai-address').setValue('http://a/v1')
    expect(has('ai-key-moved')).toBe(false)
  })

  it('removes the key on request', async () => {
    const { api, get, press } = await card(settings({ provider: 'openai', model: 'm', has_key: true, key_hint: '••••••••WXYZ' }))
    await get('ai-clear-key').setValue(true)
    await press('ai-save')
    expect(api.bodies(PUT)[0].api_key).toBe('')
  })

  it('takes no key while the server has one in its environment', async () => {
    const { get, has } = await card(settings({ provider: 'openai', has_key: true, key_hint: '••••••••WXYZ', key_from_environment: true }))
    expect(get('ai-key-environment').text()).toContain('HOPPYBREW_AI_KEY')
    expect(has('ai-key')).toBe(false)
  })

  it('gets the list of models with the settings on screen, without switching on early', async () => {
    const { api, get, press } = await card(settings(), {
      'GET /ai/admin/models': () => reply([{ id: 'a', name: 'A' }, { id: 'b', name: 'B' }]),
    })
    await get('ai-provider').setValue('compatible')
    await get('ai-address').setValue('http://192.168.1.10:11434')
    await get('ai-enabled').setValue(true)
    await press('ai-load-models')
    expect(api.bodies(PUT)[0]).toMatchObject({ enabled: false, base_url: 'http://192.168.1.10:11434' })
    expect((get('ai-enabled').element as HTMLInputElement).checked).toBe(true)
    expect(get('ai-model').findAll('option').map((option) => option.text())).toEqual(['Choose one', 'A', 'B'])
  })

  it('offers every model in the list, whatever is chosen already', async () => {
    const { get, has, press } = await card(settings({ provider: 'mistral', model: 'big-latest', has_key: true }), {
      'GET /ai/admin/models': () => reply([
        { id: 'medium-latest', name: 'medium-latest (Apr 2026)', aliases: ['medium'], recommended: true },
        { id: 'small', name: 'small' },
      ]),
    })
    expect(has('ai-model-switch')).toBe(false)
    await press('ai-load-models')
    const texts = () => get('ai-model').findAll('option').map((option) => option.text())
    expect(texts()).toEqual(['big-latest (not in the list)', 'medium-latest (Apr 2026) – recommended', 'small'])
    expect((get('ai-model').element as HTMLSelectElement).value).toBe('big-latest')
    expect(get('ai-model-missing').text()).toContain('does not list big-latest for this key')
    await get('ai-model').setValue('small')
    expect(has('ai-model-missing')).toBe(false)
    expect(texts()).toHaveLength(2)
    await press('ai-model-switch')
    expect(get('ai-model').element.tagName).toBe('INPUT')
    expect((get('ai-model').element as HTMLInputElement).value).toBe('small')
    await press('ai-model-switch')
    expect(get('ai-model').element.tagName).toBe('SELECT')
  })

  it('shows a model saved under another name as the one in the list', async () => {
    const { get, has, press } = await card(settings({ provider: 'mistral', model: 'medium', has_key: true }), {
      'GET /ai/admin/models': () => reply([{ id: 'medium-latest', name: 'medium-latest', aliases: ['medium'] }]),
    })
    await press('ai-load-models')
    expect((get('ai-model').element as HTMLSelectElement).value).toBe('medium-latest')
    expect(has('ai-model-missing')).toBe(false)
  })

  it('shows how a test went', async () => {
    let ok = true
    const { get, press } = await card(settings({ provider: 'openai', model: 'm', has_key: true }), {
      'POST /ai/admin/test': () => reply(ok
        ? { ok, message: 'It works. m answered.', detail: null, seconds: 1.2 }
        : { ok, message: 'The AI provider refused the key.', detail: 'Incorrect key', seconds: 0.2 }),
    })
    await press('ai-test')
    expect(get('ai-settings-message').text()).toBe('It works. m answered. (1.2 s)')
    ok = false
    await press('ai-test')
    expect(get('ai-settings-error').text()).toBe('The AI provider refused the key. It said: Incorrect key')
  })

  it('shows a refusal in the server\'s words', async () => {
    const { get, press } = await card(settings(), { [PUT]: () => reply({ detail: 'Enter the key first.' }, 422) })
    await press('ai-save')
    expect(get('ai-settings-error').text()).toBe('Enter the key first.')
  })
})
