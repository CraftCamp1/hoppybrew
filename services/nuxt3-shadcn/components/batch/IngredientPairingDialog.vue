<template>
  <Dialog :open="open" @update:open="$emit('update:open', $event)">
    <DialogContent class="!w-[80vw] !max-w-4xl !max-h-[85vh] !h-[85vh] overflow-hidden flex flex-col">
      <DialogHeader>
        <DialogTitle class="flex items-center gap-2">
          <Icon name="lucide:link" class="h-4 w-4 text-primary" />
          Link ingredient to product
        </DialogTitle>
        <DialogDescription>
          Searching supplier catalog for
          <span class="font-medium text-foreground">{{ ingredientName }}</span>
          <span v-if="currentProductId" class="ml-2 text-good">
            · Currently linked to product #{{ currentProductId }}
          </span>
        </DialogDescription>
      </DialogHeader>

      <!-- Search -->
      <div class="relative">
        <Icon name="lucide:search" class="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
        <input
          v-model="search"
          class="w-full pl-9 pr-3 py-2 text-sm border border-input rounded-md bg-card dark:bg-secondary focus:outline-none focus:ring-2 focus:ring-ring"
          placeholder="Search products…"
          @input="onSearchInput"
        />
      </div>

      <!-- Results -->
      <div class="flex-1 overflow-y-auto min-h-0 space-y-1 pr-1">
        <div v-if="loading" class="flex items-center justify-center py-8 text-muted-foreground text-sm gap-2">
          <Icon name="lucide:loader-2" class="h-4 w-4 animate-spin" /> Searching…
        </div>
        <div v-else-if="results.length === 0" class="text-center py-8 text-sm text-muted-foreground">
          No products found
        </div>
        <div
          v-for="product in results"
          v-else
          :key="product.id"
          class="flex items-center gap-3 p-3 rounded-lg border cursor-pointer transition-colors hover:bg-muted/50"
          :class="selectedProductId === product.id ? 'border-primary bg-primary/5' : 'border-transparent'"
          @click="selectedProductId = product.id"
        >
          <!-- Currently linked badge -->
          <div v-if="currentProductId === product.id" class="flex-shrink-0">
            <Icon name="lucide:check-circle-2" class="h-5 w-5 text-good" />
          </div>
          <div v-else-if="selectedProductId === product.id" class="flex-shrink-0">
            <Icon name="lucide:circle-dot" class="h-5 w-5 text-primary" />
          </div>
          <div v-else class="flex-shrink-0 w-5 h-5 rounded-full border-2 border-muted-foreground/30" />

          <div class="flex-1 min-w-0">
            <div class="font-medium text-sm truncate">{{ product.name }}</div>
            <div class="text-xs text-muted-foreground flex gap-2 flex-wrap mt-0.5">
              <span v-if="product.manufacturer">{{ product.manufacturer }}</span>
              <span v-if="product.package_size">{{ product.package_size }}</span>
              <span v-if="product.ebc_color">EBC {{ product.ebc_color }}</span>
              <span v-if="product.alpha_acid">AA {{ product.alpha_acid }}%</span>
            </div>
            <div v-if="getAliases(product).length" class="text-xs text-muted-foreground/70 mt-0.5 truncate">
              Also known as: {{ getAliases(product).join(', ') }}
            </div>
          </div>

          <div class="text-right flex-shrink-0">
            <div v-if="product.price" class="text-sm font-medium">
              {{ product.price }} {{ product.currency }}
            </div>
            <div class="text-xs" :class="product.in_stock ? 'text-good' : 'text-destructive'">
              {{ product.in_stock ? 'In stock' : 'Out of stock' }}
            </div>
          </div>
        </div>
      </div>

      <!-- Alias option -->
      <div v-if="selectedProductId && selectedProductId !== currentProductId" class="border rounded-lg p-3 bg-muted/30 space-y-2 text-sm">
        <label class="flex items-start gap-2 cursor-pointer">
          <input v-model="addAsAlias" type="checkbox" class="mt-0.5 rounded" />
          <span>
            Add <strong>{{ ingredientName }}</strong> as an alias on the product
            <span class="text-muted-foreground">(helps with future matching)</span>
          </span>
        </label>
        <label v-if="addAsAlias" class="flex items-start gap-2 cursor-pointer">
          <input v-model="setAsPreferred" type="checkbox" class="mt-0.5 rounded" />
          <span>Set as preferred display label for this product</span>
        </label>
      </div>

      <DialogFooter class="gap-2">
        <Button v-if="currentProductId" variant="outline" class="text-destructive hover:text-destructive mr-auto" @click="confirmUnlink">
          <Icon name="lucide:unlink" class="h-4 w-4 mr-1" /> Unlink
        </Button>
        <Button variant="outline" @click="$emit('update:open', false)">Cancel</Button>
        <Button :disabled="!selectedProductId || saving" @click="confirmLink">
          <Icon v-if="saving" name="lucide:loader-2" class="h-4 w-4 mr-1 animate-spin" />
          Link product
        </Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>

<script setup lang="ts">
import { ref, watch } from 'vue'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Button } from '@/components/ui/button'
import { Icon } from '#components'
import { ApiError, errorMessageFrom, onRefused } from '@/composables/useApi'
import { useSupplierProducts } from '@/composables/useSupplierProducts'
import type { SupplierProduct } from '@/composables/useSupplierScraper'
import { useToast } from '@/composables/useToast'
import { tx } from '@/lib/translate'

const props = defineProps<{
  open: boolean
  batchId: string | number
  ingredientName: string
  ingredientType: string   // "fermentable" | "hop" | "misc" | "yeast"
  currentProductId?: number | null
}>()

const emit = defineEmits<{
  'update:open': [value: boolean]
  'linked': [productId: number, productName: string]
  'unlinked': []
}>()

const { searchSupplierProducts, setIngredientSourcing, addProductAlias } =
  useSupplierProducts()
const toast = useToast()

const search = ref(props.ingredientName)
const results = ref<SupplierProduct[]>([])
const loading = ref(false)
const selectedProductId = ref<number | null>(props.currentProductId ?? null)
const addAsAlias = ref(true)
const setAsPreferred = ref(false)
const saving = ref(false)

let debounceTimer: ReturnType<typeof setTimeout> | null = null

function onSearchInput() {
  if (debounceTimer) clearTimeout(debounceTimer)
  debounceTimer = setTimeout(doSearch, 300)
}

async function doSearch() {
  loading.value = true
  try {
    const categoryMap: Record<string, string> = {
      fermentable: 'fermentable',
      hop: 'hop',
      misc: 'misc',
      yeast: 'yeast',
    }
    const cat = categoryMap[props.ingredientType] || props.ingredientType
    const params = new URLSearchParams({ limit: '30', search: search.value, category: cat })
    // A refused search leaves the previous results on screen, as before.
    const data = await searchSupplierProducts(params).catch(onRefused((): null => null))
    if (data !== null) {
      results.value = Array.isArray(data) ? data : (data.products ?? [])
    }
  } finally {
    loading.value = false
  }
}

function getAliases(product: SupplierProduct): string[] {
  const raw = product?.product_data?.aliases
  return Array.isArray(raw) ? raw : []
}

/**
 * Why a save failed, for the toast: the server's own sentence for a refused
 * request (a 422 names the field), else the error's message -- for no answer
 * at all, the auth plugin's (#433).
 *
 * Until #5 neither write was checked: a refused save still closed the dialog
 * and reported the ingredient as linked or unlinked.
 */
function failureText(error: unknown, fallback: string): string {
  if (error instanceof ApiError) {
    return errorMessageFrom(error.body, tx('{0} (HTTP {1})', [fallback, error.status]))
  }
  return error instanceof Error && error.message ? error.message : fallback
}

async function confirmLink() {
  if (!selectedProductId.value) return
  const productId = selectedProductId.value
  saving.value = true
  try {
    // 1. Save pairing on batch. Nothing saved: stay open, say why.
    try {
      await setIngredientSourcing(props.batchId, {
        ingredient_type: props.ingredientType,
        ingredient_name: props.ingredientName,
        supplier_product_id: productId,
      })
    } catch (error) {
      toast.error(failureText(error, tx('Could not link the product')))
      return
    }

    const product = results.value.find(p => p.id === productId)

    // 2. Optionally add alias to product. The pairing is saved by now, so it
    // is reported; the dialog stays open on the alias that was not.
    if (addAsAlias.value) {
      try {
        await addProductAlias(productId, {
          alias: props.ingredientName,
          set_as_preferred_label: setAsPreferred.value,
        })
      } catch (error) {
        emit('linked', productId, product?.name ?? '')
        toast.error(
          tx('Linked, but the alias was not added: {0}', [failureText(error, 'Could not add the alias')])
        )
        return
      }
    }

    emit('linked', productId, product?.name ?? '')
    emit('update:open', false)
  } finally {
    saving.value = false
  }
}

async function confirmUnlink() {
  saving.value = true
  try {
    await setIngredientSourcing(props.batchId, {
      ingredient_type: props.ingredientType,
      ingredient_name: props.ingredientName,
      supplier_product_id: null,
    })
    emit('unlinked')
    emit('update:open', false)
  } catch (error) {
    // Still linked: stay open, say why.
    toast.error(failureText(error, tx('Could not unlink the product')))
  } finally {
    saving.value = false
  }
}

// Load results on open, reset selection to current
watch(() => props.open, (val) => {
  if (val) {
    search.value = props.ingredientName
    selectedProductId.value = props.currentProductId ?? null
    addAsAlias.value = true
    setAsPreferred.value = false
    doSearch()
  }
})
</script>
