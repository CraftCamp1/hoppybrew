import { describe, expect, it } from 'vitest'
import { isCloudflarePath, safeReturnPath } from '@/composables/returnPath'

describe('safeReturnPath', () => {
  it('keeps an in-app page, query and hash included', () => {
    expect(safeReturnPath('/batches/34?tab=notes')).toBe('/batches/34?tab=notes')
    expect(safeReturnPath('/inventory/count#hops')).toBe('/inventory/count#hops')
    expect(safeReturnPath('/')).toBe('/')
  })

  it('never returns to the Cloudflare Access callback (the phone 404)', () => {
    expect(
      safeReturnPath('/cdn-cgi/access/authorized?nonce=27fecda5&state=x')
    ).toBe('/')
    expect(safeReturnPath('/cdn-cgi')).toBe('/')
  })

  it('never returns to an API path', () => {
    expect(safeReturnPath('/api/reauth?next=/dashboard')).toBe('/')
    expect(safeReturnPath('/api')).toBe('/')
  })

  it('keeps pages whose names merely start like those prefixes', () => {
    expect(safeReturnPath('/apiary')).toBe('/apiary')
    expect(safeReturnPath('/cdn-cgis')).toBe('/cdn-cgis')
  })

  it('refuses anything that would leave the site', () => {
    for (const bad of [
      'https://evil.example/',
      '//evil.example/',
      '/\\evil.example',
      '/\\/evil.example',
      '/\t/evil.example',
      ' /dashboard',
      'javascript:alert(1)',
      'dashboard',
    ]) {
      expect(safeReturnPath(bad), bad).toBe('/')
    }
  })

  it('falls back for missing or non-string values', () => {
    expect(safeReturnPath(undefined)).toBe('/')
    expect(safeReturnPath(null)).toBe('/')
    expect(safeReturnPath('')).toBe('/')
    expect(safeReturnPath(['/a', '/b'])).toBe('/')
    expect(safeReturnPath(undefined, '/dashboard')).toBe('/dashboard')
  })
})

describe('isCloudflarePath', () => {
  it('matches Cloudflare paths only', () => {
    expect(isCloudflarePath('/cdn-cgi/access/authorized')).toBe(true)
    expect(isCloudflarePath('/cdn-cgi')).toBe(true)
    expect(isCloudflarePath('/cdn-cgis')).toBe(false)
    expect(isCloudflarePath('/dashboard')).toBe(false)
  })
})
