/**
 * The shopping-list side of the inventory ledger: wanted items, their order
 * workflow, and the attachments of an order.
 *
 * Internal to `composables/useInventoryLedger`, which is the public face of
 * these modules and re-exports what callers use. This folder is not
 * auto-imported by Nuxt (only the top level of `composables/` is).
 */

import { readErrorBody, uploadRefusalMessage } from '@/composables/useApi'
import type { LedgerFetch } from './apiFetch'
import {
  markAsOrderedRequestBody,
  markAsShippedRequestBody,
  receiveOrderRequestBody,
  wantedItemRequestBody,
  wantedItemUpdateRequestBody,
} from './requestBodies'
import type {
  CreateWantedItem,
  MarkAsOrderedInput,
  MarkAsShippedInput,
  OrderRenameResult,
  ReceiveOrderInput,
  WantedItem,
  WantedItemPriority,
  WantedItemStatus,
  WantedItemUpdateInput,
} from './types'

export function shoppingListApi(apiFetch: LedgerFetch) {
  // ---------------------------------------------------------------------------
  // Shopping List (Wanted Items)
  // ---------------------------------------------------------------------------

  const fetchWantedItems = async (params?: {
    status?: WantedItemStatus
    category?: string
    priority?: WantedItemPriority
  }): Promise<WantedItem[]> => {
    const query = new URLSearchParams()
    if (params?.status) query.set('status', params.status)
    if (params?.category) query.set('category', params.category)
    if (params?.priority) query.set('priority', params.priority)

    const url = query.toString()
      ? `/inventory/wanted?${query}`
      : `/inventory/wanted`
    return await apiFetch<WantedItem[]>(url)
  }

  /**
   * One shopping-list row by id, in any status (#607). The list holds only
   * the active rows unless a status is asked for, so a row that was just
   * received has to be read on its own. Rejects with `status: 404` when
   * there is no such row.
   */
  const fetchWantedItem = async (id: number): Promise<WantedItem> => {
    return await apiFetch<WantedItem>(`/inventory/wanted/${id}`)
  }

  /**
   * The rows the Orders pages group into orders (#613): the active ones and
   * the received ones, each once. `GET /inventory/wanted` leaves received
   * rows out unless asked for them, so an order vanished from Orders as its
   * items were received, and its total with them. With `cancelled`, the
   * cancelled rows too (#701), which the Orders pages show apart and leave
   * out of every total.
   */
  const fetchOrderItems = async (options?: { cancelled?: boolean }): Promise<WantedItem[]> => {
    const lists = await Promise.all([
      fetchWantedItems(),
      fetchWantedItems({ status: 'received' }),
      ...(options?.cancelled ? [fetchWantedItems({ status: 'cancelled' })] : []),
    ])
    const byId = new Map<number, WantedItem>()
    for (const item of lists.flat()) byId.set(item.id, item)
    return [...byId.values()]
  }

  const addToShoppingList = async (
    item: CreateWantedItem
  ): Promise<WantedItem> => {
    return await apiFetch<WantedItem>(`/inventory/wanted`, {
      method: 'POST',
      body: JSON.stringify(wantedItemRequestBody(item)),
    })
  }

  const addProductToShoppingList = async (
    productId: number,
    quantity = 1,
    priority: WantedItemPriority = 'normal',
    reason?: string
  ): Promise<WantedItem> => {
    const params = new URLSearchParams()
    params.set('quantity', String(quantity))
    params.set('priority', priority)
    if (reason) params.set('reason', reason)

    return await apiFetch<WantedItem>(
      `/inventory/wanted/from-product/${productId}?${params}`,
      {
        method: 'POST',
      }
    )
  }

  const updateWantedItem = async (
    id: number,
    updates: WantedItemUpdateInput
  ): Promise<WantedItem> => {
    return await apiFetch<WantedItem>(`/inventory/wanted/${id}`, {
      method: 'PUT',
      body: JSON.stringify(wantedItemUpdateRequestBody(updates)),
    })
  }

  const markAsOrdered = async (
    id: number,
    orderInfo: MarkAsOrderedInput
  ): Promise<WantedItem> => {
    return await apiFetch<WantedItem>(`/inventory/wanted/${id}/order`, {
      method: 'POST',
      body: JSON.stringify(markAsOrderedRequestBody(orderInfo)),
    })
  }

  const markAsShipped = async (
    id: number,
    shipInfo: MarkAsShippedInput
  ): Promise<WantedItem> => {
    return await apiFetch<WantedItem>(`/inventory/wanted/${id}/ship`, {
      method: 'POST',
      body: JSON.stringify(markAsShippedRequestBody(shipInfo)),
    })
  }

  const receiveOrder = async (
    id: number,
    receiveInfo: ReceiveOrderInput
  ): Promise<{
    message: string
    stock_item_id: number
    transaction_id: number
    wanted_item_id: number
    /** The row as received, as `fetchWantedItem` gives it (#613). */
    item: WantedItem
  }> => {
    return await apiFetch(`/inventory/wanted/${id}/receive`, {
      method: 'POST',
      body: JSON.stringify(receiveOrderRequestBody(receiveInfo)),
    })
  }

  /**
   * A shipping, fee, discount or refund line marked received with no stock
   * item and nothing on the stock ledger (#701.2). The API refuses goods.
   */
  const receiveWithoutStock = async (id: number): Promise<WantedItem> => {
    return await apiFetch<WantedItem>(`/inventory/wanted/${id}/receive-without-stock`, {
      method: 'POST',
    })
  }

  const deleteWantedItem = async (id: number): Promise<void> => {
    await apiFetch<void>(`/inventory/wanted/${id}`, { method: 'DELETE' })
  }

  // ---------------------------------------------------------------------------
  // Order Attachments
  // ---------------------------------------------------------------------------

  interface OrderAttachment {
    id: number
    order_reference: string
    filename: string
    mime_type?: string
    file_size?: number
    category?: string
    description?: string
    created_at?: string
    download_url?: string
  }

  const fetchOrderAttachments = async (orderReference: string): Promise<OrderAttachment[]> => {
    return await apiFetch<OrderAttachment[]>(`/inventory/orders/${encodeURIComponent(orderReference)}/attachments`)
  }

  const uploadOrderAttachment = async (
    orderReference: string,
    file: File,
    category = 'invoice',
    description?: string
  ): Promise<OrderAttachment> => {
    const { buildUrl } = useApiConfig()
    const formData = new FormData()
    formData.append('file', file)
    formData.append('category', category)
    if (description) formData.append('description', description)
    const url = buildUrl(`/api/inventory/orders/${encodeURIComponent(orderReference)}/attachments`)
    const response = await fetch(url, { method: 'POST', body: formData })
    if (!response.ok) {
      // errorMessageFrom, so a 422 (detail is a list) reads as a sentence
      // rather than "[object Object]" (#563); uploadRefusalMessage, so a
      // proxy's bare 413 says the file is too large, not "HTTP 413" (#554).
      const err = await readErrorBody(response)
      throw new Error(uploadRefusalMessage(response.status, err, `HTTP ${response.status}`))
    }
    return response.json()
  }

  /**
   * Give one order -- `supplierId`'s rows with `reference`, null for the rows
   * with no supplier (#701) -- a new reference, with its attachments, files
   * and all, in one transaction (#715.2).
   */
  const renameOrder = async (
    reference: string,
    supplierId: number | null,
    newReference: string
  ): Promise<OrderRenameResult> => {
    return await apiFetch<OrderRenameResult>('/inventory/orders/rename', {
      method: 'POST',
      body: JSON.stringify({ reference, supplier_id: supplierId, new_reference: newReference }),
    })
  }

  const deleteOrderAttachment = async (orderReference: string, attachmentId: number): Promise<void> => {
    await apiFetch<void>(`/inventory/orders/${encodeURIComponent(orderReference)}/attachments/${attachmentId}`, {
      method: 'DELETE',
    })
  }

  return {
    // Shopping List
    fetchWantedItems,
    fetchWantedItem,
    fetchOrderItems,
    addToShoppingList,
    addProductToShoppingList,
    updateWantedItem,
    markAsOrdered,
    markAsShipped,
    receiveOrder,
    receiveWithoutStock,
    deleteWantedItem,

    // Order Attachments
    fetchOrderAttachments,
    uploadOrderAttachment,
    deleteOrderAttachment,
    renameOrder,
  }
}
