<script setup lang="ts">
/**
 * The "Add Supplier" dialog. Extracted from pages/suppliers.vue (#66); the
 * form object is the page's, so the inputs write straight into it.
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
import type { NewSupplierForm } from '@/composables/supplierPage'
import { countryOptions as allCountries } from '@/lib/countries'

const open = defineModel<boolean>('open', { default: false })
defineProps<{
  form: NewSupplierForm
  currencyOptions: { value: string; label: string }[]
}>()
const emit = defineEmits<{ save: [] }>()
const countryOptions = allCountries()
</script>

<template>
  <Dialog v-model:open="open">
    <DialogContent class="max-w-md">
      <DialogHeader>
        <DialogTitle>Add Supplier</DialogTitle>
        <DialogDescription>
          Configure a new ingredient supplier for scraping
        </DialogDescription>
      </DialogHeader>

      <div class="space-y-4">
        <div class="space-y-2">
          <Label for="name">Name</Label>
          <Input id="name" v-model="form.name" placeholder="e.g., Example Homebrew Shop" />
        </div>

        <div class="space-y-2">
          <Label for="website">Website URL</Label>
          <Input id="website" v-model="form.website_url" placeholder="https://..." />
        </div>

        <div class="grid grid-cols-2 gap-4">
          <div class="space-y-2">
            <Label for="country">Country</Label>
            <Select v-model="form.country_code">
              <SelectTrigger>
                <SelectValue placeholder="Select country" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem v-for="opt in countryOptions" :key="opt.value" :value="opt.value">
                  {{ opt.label }}
                </SelectItem>
              </SelectContent>
            </Select>
          </div>

          <div class="space-y-2">
            <Label for="currency">Currency</Label>
            <Select v-model="form.currency">
              <SelectTrigger>
                <SelectValue placeholder="Select currency" />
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
          <Label for="notes">Notes</Label>
          <Textarea
            id="notes" v-model="form.notes" placeholder="Optional notes about this supplier..."
            rows="2" />
        </div>
      </div>

      <DialogFooter>
        <Button variant="outline" @click="open = false">Cancel</Button>
        <Button :disabled="!form.name || !form.website_url" @click="emit('save')">
          Add Supplier
        </Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>
