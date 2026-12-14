/**
 * What the order page (`pages/inventory/orders/[ref].vue`) shows and sends,
 * pinned before it was split into components and composables (#66).
 *
 * The page is mounted with a small in-memory ledger behind
 * `useInventoryLedger`, and driven through everything it offers: the load,
 * Mark All as Shipped, Receive, the per-row ship and revert buttons, Edit
 * Order (with and without a new reference), the attachment upload (allowed,
 * too large, refused by the server) and remove (confirmed and not), and the
 * links. At each step the snapshot holds the rendered page, every ledger call
 * with its arguments, the toasts and the router calls. It was recorded with
 * the original page; the split page must give the same snapshot.
 *
 * Changed on purpose since: the rows bring their products (#722.1, no
 * product list is loaded), a new reference goes by `renameOrder` (#715.2),
 * the drop zones are buttons that take a drop (#719.2) and the Cost column
 * says excl. VAT (#719.4).
 */
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { inject, nextTick, provide, ref } from 'vue'

import type { WantedItem } from '@/composables/useInventoryLedger'
import OrderPage from '@/pages/inventory/orders/[ref].vue'

const slot = { template: '<div><slot /></div>' }
const SELECT_KEY = Symbol('select')
const STUBS = {
  Icon: { props: ['name'], template: '<i class="icon" :data-icon="name"></i>' },
  NuxtLink: { props: ['to'], template: '<a :href="to"><slot /></a>' },
  Card: slot,
  CardHeader: slot,
  CardTitle: slot,
  CardContent: slot,
  CardDescription: slot,
  Badge: { props: ['variant'], template: '<span class="badge" :data-variant="variant"><slot /></span>' },
  Button: {
    props: ['disabled', 'variant', 'size'],
    emits: ['click'],
    template: '<button :disabled="disabled" :data-variant="variant" :data-size="size" @click="$emit(\'click\')"><slot /></button>',
  },
  Input: {
    props: ['modelValue', 'type', 'placeholder'],
    emits: ['update:modelValue'],
    template:
      '<input :value="modelValue" :type="type" :placeholder="placeholder" @input="$emit(\'update:modelValue\', $event.target.value)" />',
  },
  Textarea: {
    props: ['modelValue', 'placeholder'],
    emits: ['update:modelValue'],
    template:
      '<textarea :value="modelValue" :placeholder="placeholder" @input="$emit(\'update:modelValue\', $event.target.value)"></textarea>',
  },
  Label: { template: '<label><slot /></label>' },
  Checkbox: {
    props: ['checked'],
    emits: ['update:checked'],
    template:
      '<input type="checkbox" class="checkbox" :checked="checked" @change="$emit(\'update:checked\', $event.target.checked)" />',
  },
  Select: {
    props: ['modelValue'],
    emits: ['update:modelValue'],
    setup(props: Record<string, unknown>, { emit }: { emit: (e: 'update:modelValue', v: unknown) => void }) {
      provide(SELECT_KEY, (v: unknown) => emit('update:modelValue', v))
      return {}
    },
    template: '<div class="select" :data-value="JSON.stringify(modelValue)"><slot /></div>',
  },
  SelectTrigger: slot,
  SelectValue: { props: ['placeholder'], template: '<span class="select-value">{{ placeholder }}</span>' },
  SelectContent: slot,
  SelectItem: {
    props: ['value'],
    setup(props: Record<string, unknown>) {
      const set = inject<(v: unknown) => void>(SELECT_KEY)
      return { pick: () => set?.(props.value) }
    },
    template: '<button class="select-item" :data-value="JSON.stringify(value)" @click="pick"><slot /></button>',
  },
  Dialog: { props: ['open'], template: '<div v-if="open" class="dialog"><slot /></div>' },
  DialogContent: slot,
  DialogHeader: slot,
  DialogTitle: slot,
  DialogDescription: slot,
  DialogFooter: slot,
  Table: slot,
  TableHeader: slot,
  TableBody: slot,
  TableRow: slot,
  TableHead: slot,
  TableCell: slot,
}

const REF = 'ORD 7/b'

const row = (over: Partial<WantedItem> & { id: number }): WantedItem => ({
  custom_name: undefined,
  quantity: 1,
  unit: 'kg',
  priority: 'normal',
  status: 'ordered',
  order_reference: REF,
  order_cost: 10,
  ordered_from_supplier_id: 3,
  supplier_name: 'Made-up Malts',
  ordered_at: '2026-12-02T10:00:00Z',
  created_at: '',
  updated_at: '',
  ...over,
})

// The products as the rows bring them (#722.1).
const PALE = { id: 11, name: 'Pale', image_url: 'https://img.example/pale.png', package_size_value: 25, package_unit: 'kg' }
const CASCADE = { id: 12, name: 'Cascade', image_url: '' }
const US05 = { id: 13, name: 'US-05', image_url: 'https://img.example/us05.png', package_unit: 'pcs' }

const initialRows = (): WantedItem[] => [
  row({ id: 1, custom_name: 'Pale Ale Malt', quantity: 25, order_cost: 40, product_id: 11, linked_product: PALE }),
  row({ id: 2, product_name: 'Cascade', quantity: 100, unit: 'g', order_cost: 9.9, product_id: 12, linked_product: CASCADE, ordered_at: '2026-12-01T09:00:00Z' }),
  row({ id: 3, stock_item_name: 'US-05', quantity: 3, unit: 'pcs', status: 'shipped', order_cost: 12.5, tracking_number: 'TRK-1', expected_delivery: '2026-12-20', stock_item_id: 30, product_id: 13, linked_product: US05 }),
  row({ id: 4, quantity: 2, unit: 'kg', status: 'received', order_cost: undefined, product_id: 99 }),
  row({ id: 5, custom_name: 'Other order', order_reference: 'ORD-8' }),
]

/** A refusal without a message of its own. */
class Refusal extends Error {}

let wrapper: VueWrapper | null = null
let rows: WantedItem[] = []
let attachments: Record<string, unknown>[] = []
let log: unknown[] = []
let fail: Set<string> = new Set()
let uploadRefusal: string | null = null
let confirmAnswer = true

const call = (name: string, ...args: unknown[]) => {
  log.push([name, JSON.parse(JSON.stringify(args ?? null, (_k, v) => (v instanceof File ? `File(${v.name},${v.size})` : v)))])
  // No message of its own, so the toast shows the page's own fallback text.
  if (fail.has(name)) throw new Refusal()
}

function stubAll() {
  const ledger = {
    fetchOrderItems: vi.fn(async () => {
      call('fetchOrderItems')
      return rows.map((r) => ({ ...r }))
    }),
    fetchOrderAttachments: vi.fn(async (ref: string) => {
      call('fetchOrderAttachments', ref)
      return attachments.map((a) => ({ ...a }))
    }),
    markAsShipped: vi.fn(async (id: number, body: unknown) => {
      call('markAsShipped', id, body)
      const r = rows.find((x) => x.id === id) as WantedItem
      r.status = 'shipped'
      return r
    }),
    receiveOrder: vi.fn(async (id: number, body: unknown) => {
      call('receiveOrder', id, body)
      const r = rows.find((x) => x.id === id) as WantedItem
      r.status = 'received'
      return r
    }),
    updateWantedItem: vi.fn(async (id: number, body: Partial<WantedItem>) => {
      call('updateWantedItem', id, body)
      const r = rows.find((x) => x.id === id) as WantedItem
      Object.assign(r, Object.fromEntries(Object.entries(body).filter(([, v]) => v !== undefined)))
      return r
    }),
    renameOrder: vi.fn(async (ref: string, supplierId: number | null, newRef: string) => {
      call('renameOrder', ref, supplierId, newRef)
      for (const r of rows) {
        if (r.order_reference === ref && (r.ordered_from_supplier_id ?? null) === supplierId) r.order_reference = newRef
      }
      return { order_reference: newRef, supplier_id: supplierId, rows: 4, attachments: attachments.length, attachments_kept: false }
    }),
    uploadOrderAttachment: vi.fn(async (ref: string, file: File) => {
      call('uploadOrderAttachment', ref, file)
      attachments.push({ id: 100 + attachments.length, order_reference: ref, filename: file.name, mime_type: file.type, file_size: file.size, category: 'invoice', created_at: '2026-12-12T10:00:00Z' })
    }),
    deleteOrderAttachment: vi.fn(async (ref: string, id: number) => {
      call('deleteOrderAttachment', ref, id)
      attachments = attachments.filter((a) => a.id !== id)
    }),
  }
  vi.stubGlobal('useInventoryLedger', () => ledger)
  vi.stubGlobal('useSupplierScraper', () => ({
    suppliers: ref([
      { id: 3, name: 'Made-up Malts' },
      { id: 4, name: 'Pretend Hops' },
      { name: 'No id' },
    ]),
    products: ref([]),
    fetchSuppliers: vi.fn(async () => call('fetchSuppliers')),
    fetchProducts: vi.fn(async (q: unknown) => call('fetchProducts', q)),
  }))
  vi.stubGlobal('useUploadLimits', () => ({
    checkUploadSize: vi.fn(async (file: File, kind: string) => {
      call('checkUploadSize', file, kind)
      return uploadRefusal
    }),
  }))
  vi.stubGlobal('useNuxtApp', () => ({
    $toast: {
      success: (m: string) => log.push(['toast.success', m]),
      error: (m: string) => log.push(['toast.error', m]),
    },
  }))
  const router = {
    push: (to: string) => log.push(['router.push', to]),
    replace: (to: string) => log.push(['router.replace', to]),
  }
  vi.stubGlobal('useRouter', () => router)
  vi.stubGlobal('useRoute', () => ({ params: { ref: encodeURIComponent(REF) }, query: {} }))
  vi.stubGlobal('definePageMeta', () => {})
  vi.stubGlobal('confirm', (text: string) => {
    log.push(['confirm', text])
    return confirmAnswer
  })
}

async function settle() {
  await flushPromises()
  await nextTick()
  await flushPromises()
}

/** The page and what happened since the last checkpoint. */
function checkpoint(label: string) {
  const out = { label, html: (wrapper as VueWrapper).html(), log }
  log = []
  return out
}

async function mountPage() {
  wrapper = mount(OrderPage, { global: { stubs: STUBS }, attachTo: document.body })
  await settle()
}

const buttonByText = (text: string) => {
  const found = (wrapper as VueWrapper).findAll('button').filter((b) => b.text().trim() === text)
  if (!found.length) throw new Error(`no button "${text}"`)
  return found[0]
}
const buttonByTitle = (title: string) => (wrapper as VueWrapper).findAll(`button[title="${title}"]`)
const dialog = () => (wrapper as VueWrapper).find('.dialog')

beforeEach(() => {
  ;(globalThis as { clearNuxtState?: () => void }).clearNuxtState?.()
  rows = initialRows()
  attachments = [
    { id: 1, order_reference: REF, filename: 'invoice.pdf', mime_type: 'application/pdf', file_size: 2048, category: 'invoice', created_at: '2026-12-03T10:00:00Z' },
    { id: 2, order_reference: REF, filename: 'box.jpg', mime_type: 'image/jpeg', file_size: 3 * 1024 * 1024, category: 'photo' },
    { id: 3, order_reference: REF, filename: 'note', file_size: 0, category: 'other' },
  ]
  log = []
  fail = new Set()
  uploadRefusal = null
  confirmAnswer = true
  stubAll()
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  vi.unstubAllGlobals()
})

describe('the order page, as it was before the split', () => {
  it('loads and shows the order', async () => {
    const steps = []
    await mountPage()
    steps.push(checkpoint('loaded'))
    expect(steps).toMatchSnapshot()
  })

  it('navigates from the header and the rows', async () => {
    await mountPage()
    log = []
    const w = wrapper as VueWrapper
    // Back arrow: the first button on the page.
    await w.findAll('button')[0].trigger('click')
    // A row with a picture opens its product; every name opens its row.
    await w.find('img').element.parentElement?.click()
    for (const name of w.findAll('span.font-medium')) await name.trigger('click')
    expect(log).toMatchSnapshot()
  })

  it('marks everything ordered as shipped', async () => {
    const steps = []
    await mountPage()
    log = []
    await buttonByText('Mark All as Shipped (2)').trigger('click')
    await settle()
    steps.push(checkpoint('ship dialog'))
    const inputs = dialog().findAll('input')
    await inputs[0].setValue('TRK-NEW')
    await inputs[1].setValue('2026-12-24')
    await dialog().find('textarea').setValue('two boxes')
    await buttonByText('Mark Shipped').trigger('click')
    await settle()
    steps.push(checkpoint('shipped'))
    expect(steps).toMatchSnapshot()
  })

  it('says so when marking as shipped fails, and keeps the dialog', async () => {
    rows = rows.filter((r) => r.id !== 2)
    await mountPage()
    log = []
    fail.add('markAsShipped')
    await buttonByText('Mark All as Shipped (1)').trigger('click')
    await settle()
    await buttonByText('Cancel').trigger('click')
    await settle()
    await buttonByText('Mark All as Shipped (1)').trigger('click')
    await settle()
    await buttonByText('Mark Shipped').trigger('click')
    await settle()
    expect(checkpoint('ship refused')).toMatchSnapshot()
  })

  it('receives a shipped item', async () => {
    const steps = []
    await mountPage()
    log = []
    await buttonByText('Receive').trigger('click')
    await settle()
    steps.push(checkpoint('receive dialog'))
    const inputs = dialog().findAll('input')
    await inputs[0].setValue('2.5')
    await dialog().findAll('.select-item').filter((b) => b.text() === 'kg')[0]?.trigger('click')
    await inputs[1].setValue('4.2')
    await inputs[2].setValue('2027-06-01')
    await inputs[3].setValue('Fridge')
    await dialog().find('.checkbox').exists()
    await dialog().find('textarea').setValue('arrived cold')
    await settle()
    steps.push(checkpoint('receive filled'))
    await buttonByText('Receive & Update Inventory').trigger('click')
    await settle()
    steps.push(checkpoint('received'))
    expect(steps).toMatchSnapshot()
  })

  it('receives an item with no stock item, creating one, and reports a refusal', async () => {
    rows = rows.map((r) => (r.id === 3 ? { ...r, stock_item_id: undefined } : r))
    const steps = []
    await mountPage()
    log = []
    await buttonByText('Receive').trigger('click')
    await settle()
    await dialog().find('.checkbox').setValue(true)
    await dialog().findAll('input')[0].setValue('')
    await settle()
    steps.push(checkpoint('receive without a quantity'))
    await dialog().findAll('input')[0].setValue('3')
    fail.add('receiveOrder')
    await buttonByText('Receive & Update Inventory').trigger('click')
    await settle()
    steps.push(checkpoint('receive refused'))
    expect(steps).toMatchSnapshot()
  })

  it('ships one row and reverts one', async () => {
    const steps = []
    await mountPage()
    log = []
    await buttonByTitle('Mark this item shipped individually')[0].trigger('click')
    await settle()
    steps.push(checkpoint('shipped one'))
    await buttonByTitle('Revert to ordered')[0].trigger('click')
    await settle()
    steps.push(checkpoint('reverted one'))
    await buttonByTitle('Revert to wanted')[0].trigger('click')
    await settle()
    steps.push(checkpoint('reverted to wanted'))
    fail.add('updateWantedItem')
    await buttonByTitle('Revert to ordered')[0].trigger('click')
    await settle()
    steps.push(checkpoint('revert refused'))
    expect(steps).toMatchSnapshot()
  })

  it('edits the order, keeping and then changing the reference', async () => {
    const steps = []
    await mountPage()
    log = []
    await buttonByText('Edit Order').trigger('click')
    await settle()
    steps.push(checkpoint('edit dialog'))
    await dialog().findAll('.select-item').filter((b) => b.text() === 'Pretend Hops')[0].trigger('click')
    await dialog().find('textarea').setValue('all late')
    await buttonByText('Save Changes').trigger('click')
    await settle()
    steps.push(checkpoint('edited'))
    await buttonByText('Edit Order').trigger('click')
    await settle()
    const inputs = dialog().findAll('input')
    await inputs[0].setValue('ORD 9')
    await inputs[1].setValue('')
    await inputs[2].setValue('')
    await buttonByText('Save Changes').trigger('click')
    await settle()
    steps.push(checkpoint('renamed'))
    fail.add('updateWantedItem')
    await buttonByText('Edit Order').trigger('click')
    await settle()
    await buttonByText('Save Changes').trigger('click')
    await settle()
    steps.push(checkpoint('edit refused'))
    expect(steps).toMatchSnapshot()
  })

  it('uploads and removes attachments', async () => {
    const steps = []
    await mountPage()
    log = []
    const w = wrapper as VueWrapper
    const input = w.find('input[type="file"]')
    const pick = async (file: File | null) => {
      Object.defineProperty(input.element, 'files', { value: file ? [file] : [], configurable: true })
      await input.trigger('change')
      await settle()
    }
    await pick(null)
    steps.push(checkpoint('no file'))
    await pick(new File(['%PDF'], 'delivery.pdf', { type: 'application/pdf' }))
    steps.push(checkpoint('uploaded'))
    uploadRefusal = 'delivery.pdf is too large'
    await pick(new File(['x'], 'big.pdf', { type: 'application/pdf' }))
    steps.push(checkpoint('too large'))
    uploadRefusal = null
    fail.add('uploadOrderAttachment')
    await pick(new File(['x'], 'bad.pdf', { type: 'application/pdf' }))
    steps.push(checkpoint('upload refused'))
    fail.delete('uploadOrderAttachment')
    confirmAnswer = false
    await buttonByTitle('Delete')[0].trigger('click')
    await settle()
    steps.push(checkpoint('remove declined'))
    confirmAnswer = true
    await buttonByTitle('Delete')[0].trigger('click')
    await settle()
    steps.push(checkpoint('removed'))
    fail.add('deleteOrderAttachment')
    await buttonByTitle('Delete')[0].trigger('click')
    await settle()
    steps.push(checkpoint('remove refused'))
    expect(steps).toMatchSnapshot()
  })

  it('opens the file picker from the drop zones', async () => {
    await mountPage()
    const w = wrapper as VueWrapper
    const clicks: number[] = []
    const input = w.find('input[type="file"]').element as HTMLInputElement
    input.click = () => clicks.push(1)
    await buttonByText('Upload').trigger('click')
    await buttonByText('Add another file').trigger('click')
    attachments = []
    rows = rows.slice()
    await buttonByText('Edit Order').trigger('click')
    await buttonByText('Save Changes').trigger('click')
    await settle()
    await buttonByText('Drop an invoice PDF here or click to upload').trigger('click')
    expect(clicks.length).toBe(3)
    expect(checkpoint('no attachments')).toMatchSnapshot()
  })

  it('shows an order with nothing in it, and a failed load', async () => {
    rows = []
    attachments = []
    await mountPage()
    const empty = checkpoint('empty')
    wrapper?.unmount()
    fail.add('fetchOrderItems')
    await mountPage()
    expect([empty, checkpoint('load failed')]).toMatchSnapshot()
  })

  it('shows a fully shipped and a fully received order', async () => {
    rows = rows.map((r) => (r.order_reference === REF && r.status !== 'received' ? { ...r, status: 'shipped' as const } : r))
    await mountPage()
    const shipped = checkpoint('all shipped')
    wrapper?.unmount()
    rows = rows.map((r) => ({ ...r, status: 'received' as const }))
    await mountPage()
    expect([shipped, checkpoint('all received')]).toMatchSnapshot()
  })
})
