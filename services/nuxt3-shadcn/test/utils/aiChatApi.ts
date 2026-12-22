/** A pretend HoppyBrew API for the AI chat's specs. */
import { vi } from 'vitest'
import type { AiChange, AiMessage, AiProposal } from '@/types/aiChat'
import { specGlobals } from './specGlobals'

export const ON = {
  enabled: true, provider: 'OpenAI', model: 'm-1', daily_limit: 50, used_today: 3,
}

export const proposal = (more: Partial<AiProposal> = {}): AiProposal => ({
  id: 7, kind: 'new', status: 'open', recipe_id: null, saved_recipe_id: null, stale: false,
  name: 'Best Bitter', beverage_type: 'beer', reason: 'For the malt you have.',
  figures: { before: null, after: { og: 1.042, fg: 1.012, abv: 3.9, ibu: 31.4, colour_ebc: 19.7 } },
  changes: [], warnings: [],
  facts: [{ label: 'Batch size', text: '20 L' }],
  ingredients: [{ group: 'Fermentable', label: 'Maris Otter', text: '3.8 kg' }],
  ...more,
})

export const change = (more: Partial<AiChange> = {}): AiChange => ({
  group: 'Hop', label: 'Cascade', before: '40 g', after: '60 g', kind: 'changed', ...more,
})

export const answer = (more: Partial<AiMessage> = {}): AiMessage => ({
  id: 2, role: 'assistant', text: 'Hello.', status: 'complete', tools: [], proposals: [],
  model: 'm-1', input_tokens: 1200, output_tokens: 34, ...more,
})

export const reply = (body: unknown, status = 200) =>
  new Response(status === 204 ? null : JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })

/** A stream whose events the spec sends one by one. */
export function openStream() {
  let controller!: ReadableStreamDefaultController<Uint8Array>
  const body = new ReadableStream<Uint8Array>({ start(c) { controller = c } })
  const encoder = new TextEncoder()
  return {
    response: new Response(body, { headers: { 'Content-Type': 'text/event-stream' } }),
    raw: (piece: string | Uint8Array) =>
      controller.enqueue(typeof piece === 'string' ? encoder.encode(piece) : piece),
    event: (event: unknown) => controller.enqueue(encoder.encode(`data: ${JSON.stringify(event)}\n\n`)),
    end: () => controller.close(),
    fail: () => controller.error(new TypeError('network error')),
  }
}

export type Routes = Record<string, (init?: RequestInit) => Response | Promise<Response>>

/** Answers `"METHOD /path"`; everything else is a 404. */
export function serve(routes: Routes) {
  const mock = vi.fn((url: string, init?: RequestInit) => {
    const key = `${init?.method ?? 'GET'} ${String(url).replace(/^https?:\/\/[^/]+/, '')}`
    const route = routes[key]
    return Promise.resolve(route ? route(init) : reply({ detail: `no ${key}` }, 404))
  })
  specGlobals.fetch = mock as unknown as typeof specGlobals.fetch
  return {
    mock,
    calls: () =>
      mock.mock.calls.map(
        ([url, init]) => `${init?.method ?? 'GET'} ${String(url).replace(/^https?:\/\/[^/]+/, '')}`
      ),
    bodies: (key: string) =>
      mock.mock.calls
        .filter(([url, init]) => `${init?.method ?? 'GET'} ${String(url).replace(/^https?:\/\/[^/]+/, '')}` === key)
        .map(([, init]) => JSON.parse(String(init?.body))),
  }
}
