<script setup lang="ts">
/**
 * The "Edit Supplier" dialog. Extracted from pages/suppliers.vue (#66); the
 * supplier is the page's copy of the row, so the inputs write straight into
 * it and Save sends it.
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
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Textarea } from '@/components/ui/textarea'
import { SUPPLIER_COUNTRY_OPTIONS } from '@/composables/supplierPage'
import type { ScrapingSupplier } from '@/composables/useSupplierScraper'

const open = defineModel<boolean>('open', { default: false })
defineProps<{
  supplier: ScrapingSupplier | null
  currencyOptions: { value: string; label: string }[]
}>()
const emit = defineEmits<{ save: [] }>()
const countryOptions = SUPPLIER_COUNTRY_OPTIONS
</script>

<template>
  <Dialog v-model:open="open">
    <DialogContent class="max-w-md">
      <DialogHeader>
        <DialogTitle>Edit Supplier</DialogTitle>
        <DialogDescription>
          Update supplier configuration
        </DialogDescription>
      </DialogHeader>

      <div v-if="supplier" class="space-y-4">
        <div class="space-y-2">
          <Label for="edit-name">Name</Label>
          <Input id="edit-name" v-model="supplier.name" />
        </div>

        <div class="space-y-2">
          <Label for="edit-website">Website URL</Label>
          <Input id="edit-website" v-model="supplier.website_url" />
        </div>

        <div class="grid grid-cols-2 gap-4">
          <div class="space-y-2">
            <Label for="edit-country">Country</Label>
            <Select v-model="supplier.country_code">
              <SelectTrigger>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem v-for="opt in countryOptions" :key="opt.value" :value="opt.value">
                  {{ opt.label }}
                </SelectItem>
              </SelectContent>
            </Select>
          </div>

          <div class="space-y-2">
            <Label for="edit-currency">Currency</Label>
            <Select v-model="supplier.currency">
              <SelectTrigger>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem v-for="opt in currencyOptions" :key="opt.value" :value="opt.value">
                  {{ opt.label }}
                </SelectItem>
              </SelectContent>
            </Select>
          </div>
        </div>

        <div class="space-y-2">
          <Label for="edit-notes">Notes</Label>
          <Textarea id="edit-notes" v-model="supplier.notes" rows="2" />
        </div>

        <div class="flex items-center space-x-2">
          <Switch
            id="edit-active" :checked="supplier.is_active"
            @update:checked="supplier.is_active = $event" />
          <Label for="edit-active">Active</Label>
        </div>
      </div>

      <DialogFooter>
        <Button variant="outline" @click="open = false">Cancel</Button>
        <Button @click="emit('save')">
          Save Changes
        </Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>
