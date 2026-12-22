<script setup lang="ts">
/**
 * The "Import Beer Styles from CSV" dialog. Extracted from
 * pages/beer-styles/index.vue (#66); the file, the import and its error live
 * in `useBeerStyleImport` on the page.
 */
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'

defineProps<{
  open: boolean
  file: File | null
  importing: boolean
  error: string | null
}>()
const emit = defineEmits<{
  close: []
  'file-select': [event: Event]
  confirm: []
}>()
</script>

<template>
  <Dialog :open="open" @update:open="(val: boolean) => !val && emit('close')">
    <DialogContent class="sm:max-w-md">
      <DialogHeader>
        <DialogTitle>Import Styles from CSV</DialogTitle>
        <DialogDescription> Upload a CSV file to import styles. </DialogDescription>
      </DialogHeader>

      <div class="space-y-4 py-4">
        <!-- File Upload -->
        <div class="space-y-2">
          <Label>CSV File *</Label>
          <div class="flex gap-2">
            <Input
              type="file"
              accept=".csv"
              class="cursor-pointer file:mr-4 file:py-1 file:px-3 file:rounded-md file:border-0 file:text-sm file:font-medium file:bg-primary file:text-primary-foreground hover:file:bg-primary/90"
              @change="(e: Event) => emit('file-select', e)"
            />
          </div>
          <p v-if="file" class="text-xs text-muted-foreground">Selected: {{ file.name }}</p>
        </div>

        <!-- Error Message -->
        <Alert v-if="error" variant="destructive">
          <Icon name="lucide:alert-circle" class="w-4 h-4" />
          <AlertDescription>{{ error }}</AlertDescription>
        </Alert>

        <!-- CSV Format Info -->
        <div class="text-xs text-muted-foreground bg-muted p-3 rounded-md">
          <p class="font-medium mb-1">Expected CSV columns:</p>
          <p>name, source, style_code, abv_min, abv_max, og_min, og_max, fg_min, fg_max, ibu_min, ibu_max, ebc_min, ebc_max, srm_min, srm_max, description, category, beverage, source_url</p>
          <p class="mt-1">
            A style is matched by source and name: one already filed under that source is
            updated, so this page's own export re-imports in place. Rows without a source go
            under "CSV Import". The beverage is beer or cider; left out, it is read from the
            category.
          </p>
        </div>
      </div>

      <DialogFooter>
        <Button variant="outline" @click="emit('close')">Cancel</Button>
        <Button :disabled="importing || !file" @click="emit('confirm')">
          <Icon v-if="importing" name="lucide:loader-2" class="w-4 h-4 mr-2 animate-spin" />
          {{ importing ? 'Importing...' : 'Import' }}
        </Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>
