/**
 * The state and requests behind Settings > External Devices (#66 split of
 * pages/settings.vue), driven against a stubbed network boundary so what is
 * asserted is the request that would really go out.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises } from '@vue/test-utils'
import { useDeviceSettings } from '@/composables/useDeviceSettings'
import { useToast } from '@/composables/useToast'
import type { Device } from '@/composables/useDevices'
import { specGlobals } from '../utils/specGlobals'

const DEVICE: Device = {
  id: 3,
  name: 'Red iSpindel',
  device_type: 'ispindel',
  description: '',
  batch_id: 34,
  has_token: true,
  has_brewfather_url: true,
  brewfather_url_masked: 'log.brewfather.net/ispindel?id=...aBc3',
  is_active: true,
  configuration: { gravity_unit: 'sg' },
}

interface Call {
  url: string
  method: string
  body: any
}

let calls: Call[]
let failures: Record<string, unknown>

beforeEach(() => {
  specGlobals.clearNuxtState?.()
  specGlobals.useApiConfig = vi.fn(() => ({
    apiBaseUrl: '/api',
    normalizePath: (p: string) => (p.startsWith('/') ? p : `/${p}`),
    buildUrl: (p: string) => `/api${p}`,
  }))
  calls = []
  failures = {}
  useToast().clear()
  vi.stubGlobal('alert', vi.fn())
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: unknown, init: RequestInit = {}) => {
      const url = String(input)
      const method = (init.method || 'GET').toUpperCase()
      calls.push({ url, method, body: init.body ? JSON.parse(String(init.body)) : null })
      const failure = failures[`${method} ${url}`]
      if (failure) {
        return {
          ok: false,
          status: 400,
          statusText: 'Bad Request',
          json: async () => ({ detail: failure }),
        } as unknown as Response
      }
      // A delete answers 204 with no body (#233): json() has nothing to read.
      if (method === 'DELETE') {
        return {
          ok: true,
          status: 204,
          statusText: 'No Content',
          json: async () => {
            throw new SyntaxError('Unexpected end of JSON input')
          },
        } as unknown as Response
      }
      const body =
        url === '/api/devices' && method === 'GET'
          ? [DEVICE]
          : url === '/api/batches'
            ? [{ id: 34, batch_name: 'Agent IPA' }]
            : url === '/api/devices' && method === 'POST'
              ? { ...DEVICE, id: 9, name: 'New one', token: 'plain-token' }
              : url.endsWith('/token')
                ? { ...DEVICE, token: 'fresh-token' }
                : DEVICE
      return {
        ok: true,
        status: 200,
        statusText: 'OK',
        json: async () => body,
      } as unknown as Response
    })
  )
})

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('useDeviceSettings', () => {
  it('loads the devices and the batch names', async () => {
    const s = useDeviceSettings()
    await s.loadDevices()
    await s.fetchBatches()

    expect(s.devices.value).toEqual([DEVICE])
    expect(s.loading.value).toBe(false)
    expect(s.batchLabel(34)).toBe('Agent IPA')
  })

  it('says the list failed, and shows no devices', async () => {
    failures['GET /api/devices'] = 'Database unavailable'
    const s = useDeviceSettings()
    await s.loadDevices()

    // useApi's GET reports the status line, not the body's detail.
    expect(s.error.value).toBe('HTTP 400: Bad Request')
    expect(s.devices.value).toEqual([])
  })

  it('creates a device from the form and shows its token once', async () => {
    const s = useDeviceSettings()
    s.openAddDevice()
    expect(s.showAddDevice.value).toBe(true)
    s.deviceForm.value.name = 'New one'
    s.deviceForm.value.batch_id = '34'
    await s.saveDevice()
    await flushPromises()

    const post = calls.find((c) => c.method === 'POST')
    expect(post?.url).toBe('/api/devices')
    expect(post?.body).toEqual({
      name: 'New one',
      device_type: 'ispindel',
      description: '',
      batch_id: 34,
      configuration: { gravity_unit: 'sg' },
      is_active: true,
    })
    expect(s.issuedToken.value).toBe('plain-token')
    expect(s.issuedTokenDevice.value).toBe('New one')
    expect(s.deviceForm.value.name).toBe('')
    // Closed by the page once the API said yes, not by the button.
    expect(s.showAddDevice.value).toBe(false)
    expect(s.savingDevice.value).toBe(false)

    s.dismissToken()
    expect(s.issuedToken.value).toBeNull()
    expect(s.issuedTokenDevice.value).toBe('')
  })

  it('updates an edited device with a PUT, leaving the Brewfather URL alone', async () => {
    const s = useDeviceSettings()
    s.editDevice(DEVICE)
    expect(s.showEditDevice.value).toBe(true)
    expect(s.editingDevice.value).toStrictEqual(DEVICE)
    s.deviceForm.value.description = 'Moved'
    await s.saveDevice()

    const put = calls.find((c) => c.method === 'PUT')
    expect(put?.url).toBe('/api/devices/3')
    expect(put?.body.description).toBe('Moved')
    expect('brewfather_url' in put!.body).toBe(false)
    expect(s.showEditDevice.value).toBe(false)
    expect(s.issuedToken.value).toBeNull()
  })

  it('keeps the dialog and the form when the save is refused', async () => {
    failures['POST /api/devices'] = 'Name taken'
    const s = useDeviceSettings()
    s.openAddDevice()
    s.deviceForm.value.name = 'Dup'
    s.deviceForm.value.description = 'Typed by hand'
    await s.saveDevice()

    // In the dialog, not in an alert() (#568).
    expect(alert).not.toHaveBeenCalled()
    expect(s.deviceFormError.value).toBe('Name taken')
    expect(s.deviceForm.value.name).toBe('Dup')
    expect(s.deviceForm.value.description).toBe('Typed by hand')
    expect(s.showAddDevice.value).toBe(true)
    expect(s.issuedToken.value).toBeNull()
    expect(s.savingDevice.value).toBe(false)
  })

  it('keeps an edit open and words a 422 the way the rest of the app does', async () => {
    failures['PUT /api/devices/3'] = [
      { loc: ['body', 'brewfather_url'], msg: 'Value error, Only log.brewfather.net is allowed' },
    ]
    const s = useDeviceSettings()
    s.editDevice(DEVICE)
    s.deviceForm.value.brewfather_url = 'http://example.org/x'
    await s.saveDevice()

    expect(s.showEditDevice.value).toBe(true)
    expect(s.deviceFormError.value).toBe(
      'Brewfather url: Only log.brewfather.net is allowed'
    )
    expect(s.deviceForm.value.brewfather_url).toBe('http://example.org/x')
    expect(alert).not.toHaveBeenCalled()
  })

  it('clears the refusal when the brewer tries again and it goes through', async () => {
    failures['POST /api/devices'] = 'Name taken'
    const s = useDeviceSettings()
    s.openAddDevice()
    s.deviceForm.value.name = 'Dup'
    await s.saveDevice()
    expect(s.deviceFormError.value).toBe('Name taken')

    delete failures['POST /api/devices']
    s.deviceForm.value.name = 'Unique'
    await s.saveDevice()

    expect(s.deviceFormError.value).toBeNull()
    expect(s.showAddDevice.value).toBe(false)
  })

  it('forgets the refusal when the dialog is closed', async () => {
    failures['POST /api/devices'] = 'Name taken'
    const s = useDeviceSettings()
    s.openAddDevice()
    await s.saveDevice()
    s.closeDialog()

    expect(s.deviceFormError.value).toBeNull()
  })

  it('issues a new token for a device', async () => {
    const s = useDeviceSettings()
    await s.newToken(DEVICE)

    expect(calls.some((c) => c.method === 'POST' && c.url === '/api/devices/3/token')).toBe(
      true
    )
    expect(s.issuedToken.value).toBe('fresh-token')
    expect(s.issuedTokenDevice.value).toBe('Red iSpindel')
  })

  it('shows the page\'s own address when the server sets no device address', async () => {
    const s = useDeviceSettings()
    await s.newToken(DEVICE)

    expect(s.urlInfo.value.url).toBe(`${window.location.origin}/api/ingest/ispindel`)
    expect(s.urlInfo.value.configured).toBe(false)
  })

  it('shows the device address the server is configured with', async () => {
    // DEVICE_INGEST_BASE_URL on the server: the token response carries the
    // full URL, which beats whatever address this page was opened at.
    const configured = 'http://192.0.2.10:8000/api/ingest/ispindel'
    vi.mocked(fetch).mockImplementation(async (input: unknown, init: RequestInit = {}) => {
      const url = String(input)
      const method = (init.method || 'GET').toUpperCase()
      calls.push({ url, method, body: null })
      const body = url.endsWith('/token')
        ? { ...DEVICE, token: 'fresh-token', ingest_url: configured }
        : [DEVICE]
      return { ok: true, status: 200, statusText: 'OK', json: async () => body } as unknown as Response
    })
    const s = useDeviceSettings()
    await s.newToken(DEVICE)

    expect(s.urlInfo.value).toEqual({
      url: configured,
      reachableByDevice: true,
      hostname: '192.0.2.10',
      configured: true,
    })
  })

  it('assigns a device to a batch, and sends nothing when it is already there', async () => {
    const s = useDeviceSettings()
    await s.assignDevice(DEVICE, '34')
    expect(calls.some((c) => c.method === 'PUT')).toBe(false)

    await s.assignDevice(DEVICE, 'none')
    const put = calls.find((c) => c.method === 'PUT')
    expect(put?.url).toBe('/api/devices/3')
    expect(put?.body).toEqual({ batch_id: null })
  })

  it('toggles the active flag', async () => {
    const s = useDeviceSettings()
    await s.toggleStatus(DEVICE)

    expect(calls.find((c) => c.method === 'PUT')?.body).toEqual({ is_active: false })
  })

  it('asks before deleting, then deletes and reloads', async () => {
    const s = useDeviceSettings()
    s.confirmDelete(DEVICE)
    expect(s.showDeleteConfirm.value).toBe(true)
    expect(s.deviceToDelete.value).toStrictEqual(DEVICE)

    await s.deleteDeviceConfirmed()

    expect(calls.some((c) => c.method === 'DELETE' && c.url === '/api/devices/3')).toBe(true)
    expect(s.showDeleteConfirm.value).toBe(false)
    expect(s.deviceToDelete.value).toBeNull()
    expect(calls.filter((c) => c.method === 'GET' && c.url === '/api/devices')).toHaveLength(1)
  })

  // A refused row action (#568): the server's sentence in one toast, from
  // useApi, and no alert() on top of it.
  const toastMessages = () => useToast().toasts.value.map((t) => t.message)

  it('says why a new token was refused, in a toast, not an alert', async () => {
    failures['POST /api/devices/3/token'] = 'Device is locked'
    const s = useDeviceSettings()
    await s.newToken(DEVICE)

    expect(alert).not.toHaveBeenCalled()
    expect(toastMessages()).toEqual(['Device is locked'])
    expect(s.issuedToken.value).toBeNull()
    expect(calls.some((c) => c.method === 'GET' && c.url === '/api/devices')).toBe(false)
  })

  it('says why an assignment was refused, in a toast, not an alert', async () => {
    failures['PUT /api/devices/3'] = 'Batch 99 not found'
    const s = useDeviceSettings()
    await s.assignDevice(DEVICE, '99')

    expect(alert).not.toHaveBeenCalled()
    expect(toastMessages()).toEqual(['Batch 99 not found'])
    expect(calls.some((c) => c.method === 'GET' && c.url === '/api/devices')).toBe(false)
  })

  it('says why a toggle was refused, in a toast, not an alert', async () => {
    failures['PUT /api/devices/3'] = [
      { loc: ['body', 'is_active'], msg: 'Input should be a valid boolean' },
    ]
    const s = useDeviceSettings()
    await s.toggleStatus(DEVICE)

    expect(alert).not.toHaveBeenCalled()
    expect(toastMessages()).toEqual(['Is active: Input should be a valid boolean'])
  })

  it('keeps the delete dialog open with the refusal in it', async () => {
    failures['DELETE /api/devices/3'] = 'Device is still feeding a batch'
    const s = useDeviceSettings()
    s.confirmDelete(DEVICE)
    await s.deleteDeviceConfirmed()

    expect(alert).not.toHaveBeenCalled()
    // In the dialog only: no toast saying it a second time.
    expect(toastMessages()).toEqual([])
    expect(s.deleteDeviceError.value).toBe('Device is still feeding a batch')
    expect(s.showDeleteConfirm.value).toBe(true)
    expect(s.deviceToDelete.value).toStrictEqual(DEVICE)
    expect(s.deletingDevice.value).toBe(false)

    // Closing forgets it; asking again starts clean.
    s.closeDeleteDialog()
    expect(s.showDeleteConfirm.value).toBe(false)
    expect(s.deleteDeviceError.value).toBeNull()
    delete failures['DELETE /api/devices/3']
    s.confirmDelete(DEVICE)
    await s.deleteDeviceConfirmed()
    expect(s.deleteDeviceError.value).toBeNull()
    expect(s.showDeleteConfirm.value).toBe(false)
  })

  it('does nothing on a confirm with no device chosen', async () => {
    const s = useDeviceSettings()
    await s.deleteDeviceConfirmed()
    expect(calls).toHaveLength(0)
  })
})
