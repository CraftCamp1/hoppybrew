<script setup lang="ts">
/**
 * Manage Inventory's Add Inventory Item dialog: the From Product / Custom Item
 * tabs and the buttons. What goes in each tab comes in as the `product` and
 * `custom` slots (InventoryProductPicker, InventoryCustomItemForm).
 *
 * Extracted from pages/inventory/manage.vue (#66). The open state and the tab
 * are `v-model`s; the Create button is `create-custom` or `create-from-product`
 * depending on the tab, as before.
 */
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'

defineProps<{
  /** The custom item has the name it needs. */
  canCreateCustom: boolean
  /** A product is picked. */
  hasProduct: boolean
  creatingFromProduct: boolean
}>()

const open = defineModel<boolean>('open', { required: true })
const mode = defineModel<'product' | 'custom'>('mode', { required: true })

const emit = defineEmits<{
  'create-custom': []
  'create-from-product': []
}>()
</script>

<template>
  <Dialog v-model:open="open">
    <DialogContent class="max-w-xl">
      <DialogHeader>
        <DialogTitle>Add Inventory Item</DialogTitle>
        <DialogDescription>
          Add from the product catalog or create a custom item
        </DialogDescription>
      </DialogHeader>
      <Tabs v-model="mode" class="w-full">
        <TabsList class="grid w-full grid-cols-2">
          <TabsTrigger value="product">From Product</TabsTrigger>
          <TabsTrigger value="custom">Custom Item</TabsTrigger>
        </TabsList>

        <TabsContent value="product" class="mt-4 space-y-4">
          <slot name="product" />
        </TabsContent>

        <TabsContent value="custom" class="mt-4">
          <slot name="custom" />
        </TabsContent>
      </Tabs>
      <DialogFooter>
        <Button variant="outline" @click="open = false">Cancel</Button>
        <Button v-if="mode === 'custom'" @click="emit('create-custom')" :disabled="!canCreateCustom">
          Create Item
        </Button>
        <Button v-else @click="emit('create-from-product')"
          :disabled="!hasProduct || creatingFromProduct">
          {{ creatingFromProduct ? 'Creating...' : 'Create Item' }}
        </Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>
