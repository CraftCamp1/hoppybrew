import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import IngredientPairingDialog from '@/components/batch/IngredientPairingDialog.vue'
import { useToast } from '@/composables/useToast'

/**
 * The pairing dialog's two writes (#5).
 *
 * Until #5 neither the pairing PATCH nor the add-alias POST was checked: a
 * refused save still closed the dialog and reported the ingredient as linked
 * or unlinked. A refusal now keeps the dialog open and shows the server's own
 * sentence in a toast.
 */

const PRODUCT = { id: 9, name: 'Saaz pellets', in_stock: true }

type Reply = { status: number; body: unknown }
let replies: Record<string, Reply>
let fetchMock: ReturnType<typeof vi.fn>

const json = ({ status, body }: Reply) => ({
  ok: status >= 200 && status < 300,
  status,
  statusText: status === 200 ? 'OK' : 'Refused',
  json: () => Promise.resolve(body),
})

beforeEach(() => {
  useToast().clear()
  replies = {
    search: { status: 200, body: [PRODUCT] },
    sourcing: { status: 200, body: {} },
    alias: { status: 200, body: {} },
  }
  fetchMock = vi.fn(async (url: string) => {
    if (url.includes('/ingredient-sourcing')) return json(replies.sourcing)
    if (url.includes('/add-alias')) return json(replies.alias)
    return json(replies.search)
  })
  vi.stubGlobal('fetch', fetchMock)
})

afterEach(() => {
  vi.unstubAllGlobals()
  useToast().clear()
})

const passThrough = { template: '<div><slot /></div>' }

const mountDialog = async (currentProductId: number | null = null) => {
  const wrapper = mount(IngredientPairingDialog, {
    props: {
      open: false,
      batchId: 34,
      ingredientName: 'Saaz',
      ingredientType: 'hop',
      currentProductId,
    },
    global: {
      stubs: {
        Dialog: passThrough,
        DialogContent: passThrough,
        DialogHeader: passThrough,
        DialogTitle: passThrough,
        DialogDescription: passThrough,
        DialogFooter: passThrough,
        Icon: true,
        Button: {
          props: ['disabled', 'variant'],
          emits: ['click'],
          template:
            '<button :disabled="disabled" @click="$emit(\'click\')"><slot /></button>',
        },
      },
    },
  })
  // Opening runs the search.
  await wrapper.setProps({ open: true })
  await flushPromises()
  return wrapper
}

const button = (wrapper: any, label: string) =>
  wrapper.findAll('button').find((b: any) => b.text().includes(label))

const linkProduct = async (wrapper: any) => {
  await wrapper.find('.cursor-pointer.rounded-lg').trigger('click')
  await button(wrapper, 'Link product').trigger('click')
  await flushPromises()
}

const errorToasts = () =>
  useToast()
    .toasts.value.filter((t) => t.variant === 'error')
    .map((t) => t.message)

const requestsTo = (part: string) =>
  fetchMock.mock.calls.filter(([url]) => String(url).includes(part))

describe('IngredientPairingDialog saves', () => {
  it('links, adds the alias, reports it and closes', async () => {
    const wrapper = await mountDialog()
    await linkProduct(wrapper)

    const [[sourcingUrl, sourcingInit]] = requestsTo('/ingredient-sourcing')
    expect(sourcingUrl).toBe('http://localhost:8000/batches/34/ingredient-sourcing')
    expect(sourcingInit).toEqual({
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        ingredient_type: 'hop',
        ingredient_name: 'Saaz',
        supplier_product_id: 9,
      }),
    })
    expect(requestsTo('/add-alias')).toHaveLength(1)
    expect(wrapper.emitted('linked')).toEqual([[9, 'Saaz pellets']])
    expect(wrapper.emitted('update:open')).toEqual([[false]])
    expect(errorToasts()).toEqual([])
  })

  it('keeps the dialog open and shows the server message when the pairing is refused', async () => {
    replies.sourcing = {
      status: 422,
      body: {
        detail: [
          {
            loc: ['body', 'ingredient_type'],
            msg: "Input should be 'fermentable', 'hop', 'misc' or 'yeast'",
          },
        ],
      },
    }
    const wrapper = await mountDialog()
    await linkProduct(wrapper)

    expect(errorToasts()).toEqual([
      "Ingredient type: Input should be 'fermentable', 'hop', 'misc' or 'yeast'",
    ])
    expect(wrapper.emitted('linked')).toBeUndefined()
    expect(wrapper.emitted('update:open')).toBeUndefined()
    // Nothing was paired, so no alias was added either.
    expect(requestsTo('/add-alias')).toHaveLength(0)
    // And the button works again.
    expect(button(wrapper, 'Link product').attributes('disabled')).toBeUndefined()
  })

  it('names the status when a refusal carries no message', async () => {
    replies.sourcing = { status: 500, body: {} }
    const wrapper = await mountDialog()
    await linkProduct(wrapper)

    expect(errorToasts()).toEqual(['Could not link the product (HTTP 500)'])
    expect(wrapper.emitted('update:open')).toBeUndefined()
  })

  it('reports the saved pairing but stays open when the alias is refused', async () => {
    replies.alias = { status: 404, body: { detail: 'Product not found' } }
    const wrapper = await mountDialog()
    await linkProduct(wrapper)

    expect(wrapper.emitted('linked')).toEqual([[9, 'Saaz pellets']])
    expect(wrapper.emitted('update:open')).toBeUndefined()
    expect(errorToasts()).toEqual([
      'Linked, but the alias was not added: Product not found',
    ])
  })

  it('keeps the dialog open when an unlink is refused', async () => {
    replies.sourcing = { status: 409, body: { detail: 'Batch is completed' } }
    const wrapper = await mountDialog(9)
    await button(wrapper, 'Unlink').trigger('click')
    await flushPromises()

    expect(errorToasts()).toEqual(['Batch is completed'])
    expect(wrapper.emitted('unlinked')).toBeUndefined()
    expect(wrapper.emitted('update:open')).toBeUndefined()
  })

  it('unlinks and closes when the server accepts', async () => {
    const wrapper = await mountDialog(9)
    await button(wrapper, 'Unlink').trigger('click')
    await flushPromises()

    const [[, init]] = requestsTo('/ingredient-sourcing')
    expect(JSON.parse(String(init.body))).toEqual({
      ingredient_type: 'hop',
      ingredient_name: 'Saaz',
      supplier_product_id: null,
    })
    expect(wrapper.emitted('unlinked')).toHaveLength(1)
    expect(wrapper.emitted('update:open')).toEqual([[false]])
  })
})
