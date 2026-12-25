<template>
  <!-- The trigger is the one button (#642, #634): as-child hands the trigger's
       behaviour to the shared Button instead of wrapping a second button in it.
       v-model so Escape and Cancel close the dialog too. -->
  <AlertDialog v-model:open="open">
    <AlertDialogTrigger as-child>
      <Button variant="outline">
        <Icon name="mdi:download" class="mr-2 h-4 w-4" />
        Export References
      </Button>
    </AlertDialogTrigger>
    <AlertDialogContent>
      <AlertDialogHeader>
        <AlertDialogTitle>Export References to XML</AlertDialogTitle>
        <AlertDialogDescription
          >Click the button below to download an XML file of your references.
        </AlertDialogDescription>
      </AlertDialogHeader>
      <p v-if="error" role="status" aria-live="polite" class="text-sm text-destructive">
        {{ error }}
      </p>
      <AlertDialogFooter>
        <AlertDialogCancel>Cancel</AlertDialogCancel>
        <!-- A plain Button, not AlertDialogAction: that closes the dialog on
             click, which would hide a failed export's reason. -->
        <Button :disabled="exporting" @click="exportReferences">Export</Button>
      </AlertDialogFooter>
    </AlertDialogContent>
  </AlertDialog>
</template>

<script setup>
import { ref, watch } from 'vue'
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from '@/components/ui/alert-dialog'
import { Button } from '@/components/ui/button'
import { refusedAs } from '@/composables/useApi'
import { useReferences } from '@/composables/useReferences'
import { tx } from '@/lib/translate'

const { exportReferencesXml } = useReferences()
const open = ref(false)
const exporting = ref(false)
const error = ref('')

// Each opening starts without the last attempt's message.
watch(open, (isOpen) => {
  if (isOpen) error.value = ''
})

async function exportReferences() {
  exporting.value = true
  error.value = ''
  try {
    const blob = await exportReferencesXml().catch(
      refusedAs(tx('Failed to export references'))
    )
    const url = window.URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = 'references.xml'
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
    // Freed once the browser has started the download. The URL object is
    // taken now, so the late call doesn't look up `window` again: in the unit
    // tests the page is gone by then and that lookup threw after teardown.
    const urlApi = window.URL
    setTimeout(() => urlApi.revokeObjectURL(url), 1000)
    open.value = false
  } catch (err) {
    // Keep the dialog open so the failure stays visible.
    error.value = err?.message || tx('Failed to export references')
    console.error('Error exporting references:', err)
  } finally {
    exporting.value = false
  }
}
</script>
