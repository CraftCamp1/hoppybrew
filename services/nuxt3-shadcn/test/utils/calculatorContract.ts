/**
 * A stand-in for the calculator API that can only say what the real one says
 * (#428).
 *
 * `services/backend/tests/fixtures/calculator_contract.json` lists requests the
 * frontend sends and the answers the backend gives. The backend's
 * `test_calculator_contract.py` replays every request against the real
 * endpoint and holds the answer to the file; this serves the same file to the
 * real pages. So a page test that passes here is a page that sent a request the
 * backend accepts and printed the number the backend computes -- without a
 * second copy of any formula on this side, and without a number typed into a
 * spec by hand.
 *
 * A request that is not in the file is refused with a 422 naming it, the way
 * the real API refuses a body it does not recognise, so a page that drifts
 * from the contract shows an error instead of a plausible number.
 */
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { vi } from 'vitest'
import { createAuthFetch } from '@/lib/authFetch'
import { specGlobals } from './specGlobals'

export interface ContractCase {
  name: string
  page: string
  path: string
  request: Record<string, unknown>
  response: Record<string, any>
}

export interface RecordedRequest {
  /** Path under /api, e.g. `/calculators/abv`. */
  path: string
  method: string
  csrf: string | null
  body: any
}

export type Reply = { status: number; body?: unknown }
type Handler = (body: any) => Reply | Promise<Reply>

const CONTRACT_FILE = resolve(
  __dirname,
  '../../../backend/tests/fixtures/calculator_contract.json'
)

export const contractCases: ContractCase[] = JSON.parse(
  readFileSync(CONTRACT_FILE, 'utf-8')
).cases

export function contractCase(name: string): ContractCase {
  const found = contractCases.find((c) => c.name === name)
  if (!found) throw new Error(`No contract case named ${name}`)
  return found
}

/** Same request: same keys, numbers equal to nine significant figures. */
function sameRequest(a: unknown, b: unknown): boolean {
  if (typeof a === 'number' && typeof b === 'number') {
    return Math.abs(a - b) <= 1e-9 * Math.max(1, Math.abs(a), Math.abs(b))
  }
  if (Array.isArray(a) && Array.isArray(b)) {
    return a.length === b.length && a.every((item, i) => sameRequest(item, b[i]))
  }
  if (a && b && typeof a === 'object' && typeof b === 'object') {
    const keysA = Object.keys(a as object).sort()
    const keysB = Object.keys(b as object).sort()
    return (
      keysA.length === keysB.length &&
      keysA.every(
        (key, i) =>
          key === keysB[i] && sameRequest((a as any)[key], (b as any)[key])
      )
    )
  }
  return a === b
}

/**
 * What the real API answers to `body` at `path` (a path under /api), as far as
 * the contract knows: the recorded answer, or a 422 naming the request.
 */
export function contractReply(path: string, body: unknown): Reply {
  const found = contractCases.find(
    (c) => c.path === path && sameRequest(c.request, body)
  )
  return found
    ? { status: 200, body: found.response }
    : {
        status: 422,
        body: {
          detail: `Not in the calculator contract: ${path} ${JSON.stringify(body)}`,
        },
      }
}

/** A reply as the `Response` a stubbed `fetch` hands back. */
export function asResponse(reply: Reply): Response {
  return {
    ok: reply.status >= 200 && reply.status < 300,
    status: reply.status,
    statusText: reply.status === 422 ? 'Unprocessable Entity' : 'OK',
    json: async () => reply.body ?? {},
  } as unknown as Response
}

/** The path under /api of a request URL, e.g. `/calculators/abv`. */
export function apiPath(url: string): string {
  return url.replace(/^.*?\/api(?=\/)/, '')
}

/**
 * Put the contract behind `fetch`, in front of the real auth wrapper.
 *
 * `overrides` answers a path itself -- for an endpoint the contract does not
 * cover (priming has its own spec), or to make one endpoint fail.
 */
export function installCalculatorApi(overrides: Record<string, Handler> = {}) {
  const recorded: RecordedRequest[] = []

  const baseFetch = vi.fn(async (input: unknown, init: RequestInit = {}) => {
    const url = typeof input === 'string' ? input : String(input)
    const path = apiPath(url)
    const headers = new Headers(init.headers || {})
    const body = init.body ? JSON.parse(init.body as string) : null
    recorded.push({
      path,
      method: (init.method || 'GET').toUpperCase(),
      csrf: headers.get('X-HoppyBrew-CSRF'),
      body,
    })

    const reply = overrides[path]
      ? await overrides[path](body)
      : contractReply(path, body)
    return asResponse(reply)
  })

  specGlobals.useApiConfig = vi.fn(() => ({
    apiBaseUrl: '/api',
    normalizePath: (path: string) =>
      path.startsWith('/api') ? path.slice(4) : path,
    buildUrl: (path: string) => `/api${path}`,
    checkHealth: vi.fn().mockResolvedValue(true),
    logConfig: vi.fn(),
  }))
  vi.stubGlobal(
    'fetch',
    createAuthFetch({
      baseFetch: baseFetch as unknown as typeof fetch,
      apiBase: '/api',
      onUnauthorized: vi.fn(),
    })
  )

  return {
    recorded,
    /** The requests that went to one endpoint, oldest first. */
    to: (path: string) => recorded.filter((r) => r.path === path),
  }
}

/** The priming answer for the page's defaults; priming has its own spec. */
export const PRIMING_DEFAULT = {
  grams: 111.41,
  oz: 3.93,
  residual_co2_volumes: 0.8615,
  co2_volumes_to_add: 1.5385,
}
