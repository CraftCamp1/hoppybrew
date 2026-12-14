/**
 * The Settings page's device and account components (#66 split of
 * pages/settings.vue). They hold no state of their own: each test checks what
 * they show for the props they get, and which event a control sends up.
 */
import { afterEach, describe, expect, it } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import AccountCard from '@/components/settings/AccountCard.vue'
import DeviceCard from '@/components/settings/DeviceCard.vue'
import DevicesCard from '@/components/settings/DevicesCard.vue'
import DeviceFormDialog from '@/components/settings/DeviceFormDialog.vue'
import DeviceDeleteDialog from '@/components/settings/DeviceDeleteDialog.vue'
import DeviceTokenDialog from '@/components/settings/DeviceTokenDialog.vue'
import UserPreferencesCard from '@/components/settings/UserPreferencesCard.vue'
import { emptyDeviceForm } from '@/composables/deviceSettings'
import type { Device } from '@/composables/useDevices'
import { specGlobals } from '../utils/specGlobals'

const DEVICE: Device = {
  id: 3,
  name: 'Red iSpindel',
  device_type: 'ispindel',
  description: 'In the fermenter',
  batch_id: 34,
  last_seen_at: null,
  has_token: true,
  has_brewfather_url: false,
  is_active: true,
  configuration: { gravity_unit: 'plato' },
}
const BATCHES = [{ id: 34, batch_name: 'Agent IPA' }]

// DeviceCalibration fetches its own data on mount; it has its own spec.
const STUBS = { DeviceCalibration: { name: 'DeviceCalibration', template: '<div class="calibration-stub" />' } }

let wrapper: VueWrapper | null = null

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  document.body.innerHTML = ''
})

const buttonLabelled = (w: VueWrapper, label: string) =>
  w.findAll('button').find((b) => b.text().trim() === label)

describe('DeviceCard', () => {
  const mountCard = (device: Device = DEVICE) =>
    (wrapper = mount(DeviceCard, {
      props: { device, batches: BATCHES },
      global: { stubs: STUBS },
    }))

  it('shows what the device is and where its readings go', () => {
    const text = mountCard().text()
    expect(text).toContain('Red iSpindel')
    expect(text).toContain('Active')
    expect(text).toContain('Feeding batch: Agent IPA')
    expect(text).toContain('Last reported: Never')
    expect(text).toContain('Gravity sent as: degrees Plato')
    expect(text).toContain('Token: set')
    expect(text).toContain('Forward to Brewfather: Off')
    expect(text).not.toContain('Last forward:')
  })

  it('offers calibration only for an iSpindel', () => {
    expect(mountCard().find('.calibration-stub').exists()).toBe(true)
    wrapper!.unmount()
    expect(
      mountCard({ ...DEVICE, device_type: 'other' }).find('.calibration-stub').exists()
    ).toBe(false)
  })

  it('warns about a reporting device with no batch, and a device with no token', () => {
    expect(
      mountCard({ ...DEVICE, batch_id: null, last_seen_at: '2026-12-10T10:00:00Z' }).text()
    ).toContain('its readings are being discarded')
    wrapper!.unmount()
    expect(mountCard({ ...DEVICE, has_token: false }).text()).toContain(
      'This device has no token yet'
    )
  })

  it('sends each button up as its own event, with the device', async () => {
    const card = mountCard()
    await buttonLabelled(card, 'Edit')!.trigger('click')
    await buttonLabelled(card, 'New token')!.trigger('click')
    await buttonLabelled(card, 'Deactivate')!.trigger('click')
    await buttonLabelled(card, 'Delete')!.trigger('click')

    expect(card.emitted('edit')).toEqual([[DEVICE]])
    expect(card.emitted('new-token')).toEqual([[DEVICE]])
    expect(card.emitted('toggle')).toEqual([[DEVICE]])
    expect(card.emitted('delete')).toEqual([[DEVICE]])
  })
})

describe('DevicesCard', () => {
  const mountList = (props: Record<string, unknown>) =>
    (wrapper = mount(DevicesCard, {
      props: { devices: [], batches: BATCHES, loading: false, error: null, ...props },
      global: { stubs: STUBS },
    }))

  it('says when it is loading, failed, or empty', () => {
    expect(mountList({ loading: true }).text()).toContain('Loading devices...')
    wrapper!.unmount()
    expect(mountList({ error: 'Boom' }).text()).toContain('Error: Boom')
    wrapper!.unmount()
    expect(mountList({}).text()).toContain('No devices configured')
  })

  it('passes Add Device and the device events up', async () => {
    const list = mountList({ devices: [DEVICE] })
    await buttonLabelled(list, 'Add Device')!.trigger('click')
    await buttonLabelled(list, 'Edit')!.trigger('click')

    expect(list.emitted('add')).toHaveLength(1)
    expect(list.emitted('edit')).toEqual([[DEVICE]])
  })
})

describe('DeviceFormDialog', () => {
  it('writes what is typed straight into the page form', async () => {
    const form = emptyDeviceForm()
    wrapper = mount(DeviceFormDialog, {
      props: { open: true, deviceForm: form, editingDevice: null, batches: BATCHES },
      attachTo: document.body,
    })
    await flushPromises()

    const name = document.querySelector('#name') as HTMLInputElement
    name.value = 'Blue iSpindel'
    name.dispatchEvent(new Event('input'))
    const active = document.querySelector('#is_active') as HTMLInputElement
    active.click()
    // The shadcn Input passes its value on from a watcher, a tick later.
    await flushPromises()

    expect(form.name).toBe('Blue iSpindel')
    expect(form.is_active).toBe(false)
    expect(document.body.textContent).toContain('Add New Device')
  })

  it('offers to stop forwarding only for a device that forwards', async () => {
    wrapper = mount(DeviceFormDialog, {
      props: {
        open: true,
        deviceForm: emptyDeviceForm(),
        editingDevice: {
          ...DEVICE,
          has_brewfather_url: true,
          brewfather_url_masked: 'log.brewfather.net/ispindel?id=...aBc3',
        },
        batches: BATCHES,
      },
      attachTo: document.body,
    })
    await flushPromises()

    const text = document.body.textContent || ''
    expect(text).toContain('Edit Device')
    expect(text).toContain('Currently forwarding to')
    expect(text).toContain('Stop forwarding to Brewfather')
  })

  it('sends Update up as save', async () => {
    wrapper = mount(DeviceFormDialog, {
      props: { open: true, deviceForm: emptyDeviceForm(), editingDevice: DEVICE, batches: BATCHES },
      attachTo: document.body,
    })
    await flushPromises()
    const update = [...document.querySelectorAll('button')].find(
      (b) => b.textContent?.trim() === 'Update'
    )
    update!.click()

    expect(wrapper.emitted('save')).toHaveLength(1)
  })

  it('does not close itself on Create: the page closes it once the save is accepted', async () => {
    wrapper = mount(DeviceFormDialog, {
      props: { open: true, deviceForm: emptyDeviceForm(), editingDevice: null, batches: BATCHES },
      attachTo: document.body,
    })
    await flushPromises()
    const create = [...document.querySelectorAll('button')].find(
      (b) => b.textContent?.trim() === 'Create'
    )
    create!.click()
    await flushPromises()

    expect(wrapper.emitted('save')).toHaveLength(1)
    expect(wrapper.emitted('close')).toBeUndefined()
  })

  it('shows why the save was refused, and holds the button while saving', async () => {
    wrapper = mount(DeviceFormDialog, {
      props: {
        open: true,
        deviceForm: emptyDeviceForm(),
        editingDevice: null,
        batches: BATCHES,
        error: 'Name taken',
        saving: true,
      },
      attachTo: document.body,
    })
    await flushPromises()

    const shown = document.querySelector('[data-testid="device-form-error"]')
    expect(shown?.textContent).toContain('Not created')
    expect(shown?.textContent).toContain('Name taken')
    const create = [...document.querySelectorAll('button')].find(
      (b) => b.textContent?.trim() === 'Create'
    ) as HTMLButtonElement
    expect(create.disabled).toBe(true)
  })
})

describe('DeviceTokenDialog', () => {
  it('shows the token and the URL, and warns about a public address', async () => {
    wrapper = mount(DeviceTokenDialog, {
      props: {
        issuedToken: 'plain-token',
        issuedTokenDevice: 'Red iSpindel',
        urlInfo: {
          url: 'https://hoppybrew.example/api/ingest/ispindel',
          reachableByDevice: false,
          hostname: 'hoppybrew.example',
          configured: false,
        },
      },
      attachTo: document.body,
    })
    await flushPromises()

    expect((document.querySelector('#issued-token') as HTMLInputElement).value).toBe(
      'plain-token'
    )
    const text = document.body.textContent ?? ''
    expect(text).toContain('Set up Red iSpindel')
    expect(text).toContain('Do not use the address above')
    expect(text).toContain('hoppybrew.example')
    // How to fix it for good: the server setting.
    expect(text).toContain('DEVICE_INGEST_BASE_URL')
  })

  // Nothing about one particular install: no host name, no port of its own.
  it.each([
    ['public', false, false],
    ['LAN', true, false],
    ['configured', true, true],
  ])('names no particular install (%s address)', async (_label, reachable, configured) => {
    wrapper = mount(DeviceTokenDialog, {
      props: {
        issuedToken: 'plain-token',
        issuedTokenDevice: 'Red iSpindel',
        urlInfo: {
          url: 'http://192.0.2.10:8000/api/ingest/ispindel',
          reachableByDevice: reachable,
          hostname: '192.0.2.10',
          configured,
        },
      },
      attachTo: document.body,
    })
    await flushPromises()
    const text = document.body.textContent ?? ''
    expect(text).not.toMatch(/bordoy|:3022|asbjorn/i)
  })

  it('says a configured address is the one set for devices', async () => {
    wrapper = mount(DeviceTokenDialog, {
      props: {
        issuedToken: 'plain-token',
        issuedTokenDevice: 'Red iSpindel',
        urlInfo: {
          url: 'http://192.0.2.10:8000/api/ingest/ispindel',
          reachableByDevice: true,
          hostname: '192.0.2.10',
          configured: true,
        },
      },
      attachTo: document.body,
    })
    await flushPromises()
    const text = document.body.textContent ?? ''
    expect((document.querySelector('#issued-url') as HTMLInputElement).value).toBe(
      'http://192.0.2.10:8000/api/ingest/ispindel'
    )
    expect(text).toContain('set on this server for devices')
    expect(text).not.toContain('Do not use the address above')
  })
})

describe('DeviceDeleteDialog', () => {
  it('names the device and sends Delete up as confirm', async () => {
    wrapper = mount(DeviceDeleteDialog, {
      props: { open: true, device: DEVICE },
      attachTo: document.body,
    })
    await flushPromises()
    expect(document.body.textContent).toContain('delete "Red iSpindel"')

    const del = [...document.querySelectorAll('button')].find(
      (b) => b.textContent?.trim() === 'Delete'
    )
    del!.click()
    await flushPromises()
    expect(wrapper.emitted('confirm')).toHaveLength(1)
    // The page closes it once the delete is accepted, not the button (#568).
    expect(wrapper.emitted('close')).toBeUndefined()
  })

  it('shows why the delete was refused, and holds the button meanwhile', async () => {
    wrapper = mount(DeviceDeleteDialog, {
      props: { open: true, device: DEVICE, error: 'Device is busy', deleting: true },
      attachTo: document.body,
    })
    await flushPromises()

    const shown = document.querySelector('[data-testid="device-delete-error"]')
    expect(shown?.textContent).toContain('Not deleted')
    expect(shown?.textContent).toContain('Device is busy')
    const del = [...document.querySelectorAll('button')].find(
      (b) => b.textContent?.trim() === 'Delete'
    ) as HTMLButtonElement
    expect(del.disabled).toBe(true)
  })
})

describe('UserPreferencesCard', () => {
  const signedInAs = (role: string | null) => {
    specGlobals.clearNuxtState?.()
    specGlobals.useState<unknown>('current-user', () => null).value = role
      ? { id: 1, username: role, role }
      : null
  }

  it("tells a viewer their choices stay in this browser (#568)", async () => {
    signedInAs('viewer')
    wrapper = mount(UserPreferencesCard)
    await flushPromises()

    const note = wrapper.find('[data-testid="preferences-local-only"]')
    expect(note.exists()).toBe(true)
    expect(note.text()).toContain('Saved in this browser only')
    expect(buttonLabelled(wrapper, "Use the install's preferences")).toBeTruthy()
  })

  it('says nothing of the kind to a brewer', async () => {
    signedInAs('brewer')
    wrapper = mount(UserPreferencesCard)
    await flushPromises()

    expect(wrapper.find('[data-testid="preferences-local-only"]').exists()).toBe(false)
    expect(buttonLabelled(wrapper, 'Reset to Defaults')).toBeTruthy()
  })

  it('offers which pressure unit is shown first (both are always shown)', async () => {
    signedInAs('brewer')
    wrapper = mount(UserPreferencesCard)
    await flushPromises()

    expect(wrapper.find('#pressure-unit').exists()).toBe(true)
    expect(wrapper.text()).toContain('Pressure shown first')
  })
})

describe('AccountCard', () => {
  it('offers Manage users to an administrator only', () => {
    wrapper = mount(AccountCard, { props: { isAdmin: false } })
    expect(wrapper.text()).toContain('My account')
    expect(wrapper.text()).not.toContain('Manage users')
    wrapper.unmount()

    wrapper = mount(AccountCard, { props: { isAdmin: true } })
    expect(wrapper.text()).toContain('Manage users')
  })

  it('goes to the account and users pages', async () => {
    specGlobals.navigateTo.mockClear?.()
    wrapper = mount(AccountCard, { props: { isAdmin: true } })
    await buttonLabelled(wrapper, 'My account')!.trigger('click')
    await buttonLabelled(wrapper, 'Manage users')!.trigger('click')

    expect(specGlobals.navigateTo).toHaveBeenCalledWith('/account')
    expect(specGlobals.navigateTo).toHaveBeenCalledWith('/users')
  })
})
