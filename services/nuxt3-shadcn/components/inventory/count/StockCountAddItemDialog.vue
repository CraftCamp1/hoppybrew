<script setup lang="ts">
/**
 * The stock count's Add an item dialog: name, category and unit, added to
 * the inventory at once with nothing on hand. The open state and the form
 * are the page's (`v-model:open`, `v-model:form`); a unit picked by hand is
 * reported (`unitChosen`) so the category stops changing it. Extracted from
 * pages/inventory/count.vue (#66).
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
import { Label } from '@/components/ui/label'
import { STOCK_COUNT_CATEGORIES } from '@/composables/stockCount'
import {
  STOCK_COUNT_CONTROL as control,
  STOCK_COUNT_UNITS as UNITS,
  type NewStockCountItem,
} from '@/composables/stockCountView'

defineProps<{ adding: boolean; error: string | null }>()

const open = defineModel<boolean>('open', { required: true })
const newItem = defineModel<NewStockCountItem>('form', { required: true })

const emit = defineEmits<{ save: []; unitChosen: [] }>()
</script>

<template>
  <Dialog v-model:open="open">
    <DialogContent class="max-w-md">
      <DialogHeader>
        <DialogTitle>Add an item</DialogTitle>
        <DialogDescription>It is added to the inventory straight away with nothing on hand. Then type how much there is, and it is saved with the rest of the count.</DialogDescription>
      </DialogHeader>
      <form class="space-y-4" data-testid="count-add-form" @submit.prevent="emit('save')">
        <div>
          <Label for="count-new-name">Name</Label>
          <input id="count-new-name" v-model="newItem.name" type="text" maxlength="255" autocomplete="off" placeholder="e.g. Cascade" :class="[control, 'mt-1 w-full px-3']" data-testid="count-new-name" />
        </div>
        <div class="grid grid-cols-2 gap-3">
          <div>
            <Label for="count-new-category">Category</Label>
            <select id="count-new-category" v-model="newItem.category" :class="[control, 'mt-1 w-full px-2']" data-testid="count-new-category">
              <option v-for="option in STOCK_COUNT_CATEGORIES" :key="option.value" :value="option.value">{{ option.label }}</option>
            </select>
          </div>
          <div>
            <Label for="count-new-unit">Counted in</Label>
            <select id="count-new-unit" v-model="newItem.default_unit" :class="[control, 'mt-1 w-full px-2']" data-testid="count-new-unit" @change="emit('unitChosen')">
              <option v-for="unit in UNITS" :key="unit" :value="unit">{{ unit }}</option>
            </select>
          </div>
        </div>
        <p v-if="error" class="text-sm text-destructive">{{ error }}</p>
        <div class="text-xs text-muted-foreground">
          <p>To add it from a supplier's product, or with a reorder point, use the full form. Your count is kept.</p>
          <NuxtLink to="/inventory/manage" class="inline-flex min-h-11 items-center text-sm font-medium text-foreground underline underline-offset-4" data-testid="count-new-full-form">Open the full form in Inventory</NuxtLink>
        </div>
        <DialogFooter class="gap-2">
          <Button type="button" variant="outline" class="h-11" @click="open = false">Cancel</Button>
          <Button type="submit" class="h-11" :disabled="!newItem.name.trim() || adding" data-testid="count-new-save">{{ adding ? 'Adding' : 'Add item' }}</Button>
        </DialogFooter>
      </form>
    </DialogContent>
  </Dialog>
</template>
