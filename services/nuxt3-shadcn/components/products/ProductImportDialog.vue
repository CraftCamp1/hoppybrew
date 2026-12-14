<script setup lang="ts">
/**
 * The Product Catalog's "Import Products from CSV" dialog.
 *
 * Extracted from pages/products/index.vue (#66). Presentational: the supplier
 * is a `v-model`, and the page's useProductCsvImport keeps the file, the
 * progress and the error and does the import.
 */
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Alert, AlertDescription } from '@/components/ui/alert'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import type { ScrapingSupplier } from '~/composables/useSupplierScraper'
import { withIds } from '~/lib/withIds'

defineProps<{
  open: boolean
  suppliers: ScrapingSupplier[]
  file: File | null
  importing: boolean
  error: string | null
  getCountryFlag: (countryCode: string) => string
}>()

const supplierId = defineModel<number | null>('supplierId', { required: true })

const emit = defineEmits<{
  close: []
  'file-select': [event: Event]
  confirm: []
}>()
</script>

<template>
  <Dialog :open="open" @update:open="(val) => !val && emit('close')">
    <DialogContent class="sm:max-w-md">
      <DialogHeader>
        <DialogTitle>Import Products from CSV</DialogTitle>
        <DialogDescription>
          Select a supplier and upload a CSV file to import products.
        </DialogDescription>
      </DialogHeader>

      <div class="space-y-4 py-4">
        <!-- Supplier Selection -->
        <div class="space-y-2">
          <Label>Supplier *</Label>
          <Select v-model="supplierId">
            <SelectTrigger>
              <SelectValue placeholder="Select a supplier..." />
            </SelectTrigger>
            <SelectContent>
              <SelectItem v-for="supplier in withIds(suppliers)" :key="supplier.id" :value="supplier.id">
                {{ getCountryFlag(supplier.country_code) }} {{ supplier.name }}
              </SelectItem>
            </SelectContent>
          </Select>
          <p class="text-xs text-muted-foreground">
            Products will be imported under this supplier.
            <NuxtLink to="/suppliers" class="text-primary underline">Create new supplier</NuxtLink>
          </p>
        </div>

        <!-- File Upload -->
        <div class="space-y-2">
          <Label>CSV File *</Label>
          <div class="flex gap-2">
            <Input type="file" accept=".csv" @change="(event: Event) => emit('file-select', event)"
              class="cursor-pointer file:mr-4 file:py-1 file:px-3 file:rounded-md file:border-0 file:text-sm file:font-medium file:bg-primary file:text-primary-foreground hover:file:bg-primary/90" />
          </div>
          <p v-if="file" class="text-xs text-muted-foreground">
            Selected: {{ file.name }}
          </p>
        </div>

        <!-- Error Message -->
        <Alert v-if="error" variant="destructive">
          <Icon name="lucide:alert-circle" class="w-4 h-4" />
          <AlertDescription>{{ error }}</AlertDescription>
        </Alert>

        <!-- CSV Format Info -->
        <div class="text-xs text-muted-foreground bg-muted p-3 rounded-md">
          <p class="font-medium mb-1">Expected CSV columns:</p>
          <p>name, category, price, currency, manufacturer, product_url, in_stock</p>
        </div>
      </div>

      <DialogFooter>
        <Button variant="outline" @click="emit('close')">Cancel</Button>
        <Button @click="emit('confirm')" :disabled="importing || !supplierId || !file">
          <Icon v-if="importing" name="lucide:loader-2" class="w-4 h-4 mr-2 animate-spin" />
          {{ importing ? 'Importing...' : 'Import' }}
        </Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>
