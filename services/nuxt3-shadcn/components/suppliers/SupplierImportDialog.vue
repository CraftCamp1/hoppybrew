<script setup lang="ts">
import { plural } from '~/lib/plural'
/**
 * "Import Products from CSV": the file picker, the refusal or the server's
 * error, and the imported / updated / errors summary. Extracted from
 * pages/suppliers.vue (#66); the upload and its result live in
 * useSupplierCsvImport on the page.
 */
import { ref } from 'vue'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import type { SupplierImportResult } from '@/composables/useSupplierCsvImport'

const open = defineModel<boolean>('open', { default: false })
defineProps<{
  supplierName?: string
  importing: boolean
  importError: string | null
  importResult: SupplierImportResult | null
}>()
const emit = defineEmits<{ 'file-change': [event: Event] }>()
const csvFileInput = ref<HTMLInputElement | null>(null)
</script>

<template>
  <Dialog v-model:open="open">
    <DialogContent class="max-w-md">
      <DialogHeader>
        <DialogTitle>Import Products from CSV</DialogTitle>
        <DialogDescription>
          Upload a CSV file of products for {{ supplierName }}
        </DialogDescription>
      </DialogHeader>

      <div class="space-y-4">
        <div class="border-2 border-dashed rounded-lg p-6 text-center">
          <Icon name="lucide:upload-cloud" class="w-12 h-12 mx-auto mb-4 text-muted-foreground" />
          <p class="text-sm text-muted-foreground mb-4">
            CSV should have columns: name, category, price, currency, url, image_url
          </p>
          <input ref="csvFileInput" type="file" accept=".csv" class="hidden" @change="emit('file-change', $event)" />
          <Button variant="outline" :disabled="importing" @click="csvFileInput?.click()">
            <Icon
              :name="importing ? 'lucide:loader-2' : 'lucide:file-up'"
              :class="['w-4 h-4 mr-2', { 'animate-spin': importing }]" />
            {{ importing ? 'Importing...' : 'Select CSV File' }}
          </Button>
        </div>

        <Alert v-if="importError" variant="destructive" data-testid="csv-import-error">
          <Icon name="lucide:alert-circle" class="w-4 h-4" />
          <AlertTitle>Import failed</AlertTitle>
          <AlertDescription>{{ importError }}</AlertDescription>
        </Alert>

        <!-- Import Results -->
        <div v-if="importResult" class="space-y-2">
          <div class="flex items-center gap-2 text-green-600 dark:text-green-400">
            <Icon name="lucide:check-circle" class="w-5 h-5" />
            <span>Import completed!</span>
          </div>
          <div class="grid grid-cols-2 gap-2 text-sm">
            <div class="bg-green-100 dark:bg-green-900/30 p-2 rounded">
              <span class="font-medium">{{ importResult.imported }}</span> new products
            </div>
            <div class="bg-blue-100 dark:bg-blue-900/30 p-2 rounded">
              <span class="font-medium">{{ importResult.updated }}</span> updated
            </div>
          </div>
          <div v-if="importResult.errors.length > 0" class="mt-2">
            <p class="text-sm text-destructive font-medium">{{ plural(importResult.errors.length, 'error') }}:</p>
            <ul class="text-xs text-muted-foreground mt-1 space-y-1">
              <li v-for="err in importResult.errors.slice(0, 5)" :key="err">{{ err }}</li>
              <li v-if="importResult.errors.length > 5">... and {{ importResult.errors.length - 5 }} more</li>
            </ul>
          </div>
        </div>
      </div>

      <DialogFooter>
        <Button variant="outline" @click="open = false">
          {{ importResult ? 'Done' : 'Cancel' }}
        </Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>
