/**
 * Pure helpers behind the Settings page's External Devices card: the add/edit
 * form, the request body built from it, and the one-line labels on each device
 * (feeding batch, last reported, last Brewfather forward).
 *
 * No state and no requests here; `useDeviceSettings` holds those.
 */
import type { Device, DeviceCreate } from '@/composables/useDevices'
import { formatDateTime, formatTime } from '@/lib/dates'
import { tx } from '@/lib/translate'

/** The add/edit device form. */
export interface DeviceForm {
  name: string
  device_type: string
  description: string
  /** 'none' rather than null: the Select component's value is a string. */
  batch_id: string
  gravity_unit: 'sg' | 'plato'
  is_active: boolean
  /**
   * Always empty when a dialog opens: the saved URL cannot be read back, so
   * there is nothing to prefill. Empty means "leave whatever is saved alone".
   */
  brewfather_url: string
  brewfather_clear: boolean
}

/** A batch as the device card and the assignment selects need it. */
export interface DeviceBatchOption {
  id: number | string
  batch_name: string
}

/** The form as the Add dialog opens it. */
export const emptyDeviceForm = (): DeviceForm => ({
  name: '',
  device_type: 'ispindel',
  description: '',
  batch_id: 'none',
  gravity_unit: 'sg',
  is_active: true,
  brewfather_url: '',
  brewfather_clear: false,
})

/** The form as the Edit dialog opens it for `device`. */
export const deviceFormFor = (device: Device): DeviceForm => ({
  name: device.name,
  device_type: device.device_type,
  description: device.description || '',
  batch_id: device.batch_id == null ? 'none' : String(device.batch_id),
  gravity_unit: device.configuration?.gravity_unit === 'plato' ? 'plato' : 'sg',
  is_active: device.is_active,
  brewfather_url: '',
  brewfather_clear: false,
})

/** The request body for the create/update endpoints, from the form. */
export const devicePayloadFrom = (form: DeviceForm): DeviceCreate => {
  const payload: DeviceCreate = {
    name: form.name,
    device_type: form.device_type,
    description: form.description,
    batch_id: form.batch_id === 'none' ? null : Number(form.batch_id),
    configuration: { gravity_unit: form.gravity_unit },
    is_active: form.is_active,
  }
  // Three states, and the difference matters: a typed URL sets it, the
  // checkbox clears it, and an empty box leaves whatever is saved alone. The
  // backend uses exclude_unset, so omitting the key is how "leave it" is said.
  const typed = form.brewfather_url.trim()
  if (form.brewfather_clear) {
    payload.brewfather_url = null
  } else if (typed) {
    payload.brewfather_url = typed
  }
  return payload
}

/** The batch a device feeds, by name. */
export const deviceBatchLabel = (
  batches: DeviceBatchOption[],
  batchId?: number | null
): string => {
  if (batchId == null) return tx('Not assigned')
  const batch = batches.find((candidate) => String(candidate.id) === String(batchId))
  // Name the batch if we have it; otherwise say what we know, never a bare 0.
  return batch ? batch.batch_name : tx('Batch {0}', [batchId])
}

/** When a device last reported. */
export const deviceLastSeenLabel = (device: Device, now: number = Date.now()): string => {
  // A device that has never reported says so. Not a date, not 0.
  if (!device.last_seen_at) return tx('Never')
  const seen = new Date(device.last_seen_at)
  if (Number.isNaN(seen.getTime())) return tx('Never')
  const minutes = Math.round((now - seen.getTime()) / 60000)
  if (minutes < 1) return tx('Just now')
  if (minutes < 60) return tx('{0} min ago', [minutes])
  const hours = Math.round(minutes / 60)
  if (hours < 24) return tx('{0} h ago ({1})', [hours, formatDateTime(seen)])
  return formatDateTime(seen)
}

/** When a forward last happened, as a clock a person reads. */
export const forwardClock = (value?: string | null): string => {
  if (!value) return ''
  const when = new Date(value)
  if (Number.isNaN(when.getTime())) return ''
  const today = new Date().toDateString() === when.toDateString()
  return today ? formatTime(when) : formatDateTime(when)
}

/** One line about the last reading's trip to Brewfather. */
export const deviceForwardLabel = (device: Device): string => {
  if (!device.has_brewfather_url) return tx('Not set up')
  const when = forwardClock(device.last_forwarded_at)
  const detail = device.last_forward_detail || ''
  switch (device.last_forward_status) {
    case 'sent':
      return when ? tx('Sent {0}', [when]) : tx('Sent')
    case 'skipped':
      // Normal, not a problem: Brewfather ignores more than one reading every
      // 15 minutes, so HoppyBrew holds the extras back.
      return when
        ? tx('Skipped ({0}; last sent {1})', [detail || tx('too soon'), when])
        : tx('Skipped ({0})', [detail || tx('too soon')])
    case 'failed':
      return when ? tx('Failed at {0}: {1}', [when, detail]) : tx('Failed: {0}', [detail])
    default:
      // No decision recorded yet: either nothing has arrived since it was set
      // up, or a forward is in flight. Never shown as a date and never as 0.
      return when ? tx('Sending ({0})', [when]) : tx('Nothing sent yet')
  }
}
