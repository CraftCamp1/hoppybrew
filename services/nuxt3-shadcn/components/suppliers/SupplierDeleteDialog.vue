<script setup lang="ts">
/**
 * "Delete Supplier?" confirmation. Extracted from pages/suppliers.vue (#66).
 *
 * It names what the delete takes with it (#681): the products, the scrape
 * logs and -- what cannot be scraped again -- the price history, whose count
 * is on the Delete button. With price history to keep, an active supplier is
 * offered "Deactivate instead". `impact` is null while it is counted
 * (`loading`) or when the count could not be read; the server still refuses
 * a delete that would lose price history unasked.
 */
import { computed } from 'vue'
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog'
import { Button } from '@/components/ui/button'
import { supplierDeleteSummary } from '@/composables/supplierPage'
import type { SupplierDeleteImpact } from '@/composables/useSupplierScraper'

const open = defineModel<boolean>('open', { default: false })
const props = defineProps<{
  name?: string
  impact?: SupplierDeleteImpact | null
  loading?: boolean
  deactivating?: boolean
}>()
const emit = defineEmits<{ confirm: []; deactivate: [] }>()

const summary = computed(() => (props.impact ? supplierDeleteSummary(props.impact) : null))
</script>

<template>
  <AlertDialog v-model:open="open">
    <AlertDialogContent>
      <AlertDialogHeader>
        <AlertDialogTitle>Delete Supplier?</AlertDialogTitle>
        <AlertDialogDescription>
          <template v-if="loading">
            Counting what goes with <strong>{{ name }}</strong>…
          </template>
          <template v-else-if="summary">
            This will permanently delete <strong>{{ name }}</strong> with its {{ summary.takes }}.
            <template v-if="summary.priceRecords">
              Its products have <strong>{{ summary.priceRecords }}</strong>, which cannot be scraped again.
            </template>
            <template v-if="summary.stockItems">{{ summary.stockItems }}</template>
            This action cannot be undone.
          </template>
          <template v-else>
            This will permanently delete <strong>{{ name }}</strong>
            and all associated products and scraping logs. This action cannot be undone.
          </template>
        </AlertDialogDescription>
      </AlertDialogHeader>
      <p v-if="summary?.canDeactivate" class="text-sm text-muted-foreground">
        Deactivate instead to keep them: the supplier is no longer scraped, and its products and price history stay.
      </p>
      <AlertDialogFooter>
        <AlertDialogCancel>Cancel</AlertDialogCancel>
        <Button
          v-if="summary?.canDeactivate" variant="outline" :disabled="deactivating"
          @click="emit('deactivate')">
          Deactivate instead
        </Button>
        <AlertDialogAction
          class="bg-destructive text-destructive-foreground hover:bg-destructive/90"
          :disabled="loading || deactivating"
          @click="emit('confirm')">
          {{ summary?.confirmLabel ?? 'Delete' }}
        </AlertDialogAction>
      </AlertDialogFooter>
    </AlertDialogContent>
  </AlertDialog>
</template>
