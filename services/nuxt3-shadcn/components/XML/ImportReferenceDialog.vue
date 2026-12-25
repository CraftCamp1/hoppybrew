<template>
  <!-- The trigger is the one button (#642, #634): as-child hands the trigger's
       behaviour to the shared Button instead of wrapping a second button in it.
       v-model so Escape and Cancel close the dialog too. -->
  <AlertDialog v-model:open="open">
    <AlertDialogTrigger as-child>
      <Button variant="outline">
        <Icon name="mdi:upload" class="mr-2 h-4 w-4" />
        Import References
      </Button>
    </AlertDialogTrigger>
    <AlertDialogContent>
      <AlertDialogHeader>
        <AlertDialogTitle>Import References from XML</AlertDialogTitle>
        <AlertDialogDescription>
          Choose an XML file of references, such as one exported here. A
          reference whose URL is already saved is skipped.
        </AlertDialogDescription>
      </AlertDialogHeader>
      <input
        type="file"
        accept=".xml"
        aria-label="References XML file"
        class="block w-full text-sm"
        @change="handleFileChange"
      />
      <div v-if="importedReferences.length > 0" class="text-sm">
        <h2 class="font-medium">In this file:</h2>
        <ul class="list-disc pl-5">
          <li v-for="(reference, index) in importedReferences" :key="index">
            {{ reference.name }}
          </li>
        </ul>
      </div>
      <p
        v-if="importResult"
        role="status"
        aria-live="polite"
        class="text-sm"
        :class="importResult.ok ? 'text-muted-foreground' : 'text-destructive'"
      >
        {{ importResult.message }}
      </p>
      <AlertDialogFooter>
        <AlertDialogCancel>Cancel</AlertDialogCancel>
        <!-- A plain Button, not AlertDialogAction: that closes the dialog on
             click, before the upload has answered, which would hide a failed
             import's reason. -->
        <Button
          data-testid="references-import"
          :disabled="isLoading"
          @click="importReferences"
          >Import</Button
        >
      </AlertDialogFooter>
    </AlertDialogContent>
  </AlertDialog>
</template>

<script setup>
import { ref, watch } from 'vue'
import { parseString } from 'xml2js'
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
import { onRefused, uploadRefusalMessage } from '@/composables/useApi'
import { useReferences } from '@/composables/useReferences'
import { useUploadLimits } from '@/composables/useUploadLimits'
import { tx } from '@/lib/translate'

const emit = defineEmits(['imported'])

const { importReferencesXml } = useReferences()
const { checkUploadSize } = useUploadLimits()
const open = ref(false)
const importedReferences = ref([])
const selectedFile = ref(null)
const isLoading = ref(false) // Define the isLoading variable
// { ok, message } once an import attempt finishes.
const importResult = ref(null)

// Each opening starts clean: the dialog's content (and its file input) is
// rebuilt on open, so a file picked last time must not be imported again
// unseen, nor the last attempt's message shown.
watch(open, (isOpen) => {
  if (!isOpen) return
  selectedFile.value = null
  importedReferences.value = []
  importResult.value = null
})

function handleFileChange(event) {
  const file = event.target.files[0]
  if (!file) return
  selectedFile.value = file
  const reader = new FileReader()
  reader.onload = () => {
    const XMLContent = reader.result
    parseXML(XMLContent)
  }
  reader.readAsText(file)
}

function parseXML(XMLContent) {
  parseString(XMLContent, (err, result) => {
    if (err) {
      console.error('Error parsing XML:', err)
      return
    }

    if (!result.references || !result.references.reference) {
      console.error('No references found in XML')
      return
    }

    const references = result.references.reference

    importedReferences.value = references.map((reference) => ({
      id: reference.id ? reference.id[0] : '',
      name: reference.name ? reference.name[0] : '',
      url: reference.url ? reference.url[0] : '',
      description: reference.description ? reference.description[0] : '',
      category: reference.category ? reference.category[0] : '',
      favicon_url: reference.favicon_url ? reference.favicon_url[0] : '',
    }))
  })
}

async function importReferences() {
  if (!selectedFile.value) {
    importResult.value = { ok: false, message: tx('No file selected for import') }
    console.error('No file selected for import')
    return
  }

  isLoading.value = true
  importResult.value = null

  try {
    // Past the server's cap the upload would only come back as a 413 (#554).
    const refusal = await checkUploadSize(selectedFile.value, 'xml_import')
    if (refusal) throw new Error(refusal)
    await importReferencesXml(selectedFile.value).catch(
      onRefused((error) => {
        // The server's sentence, not its JSON body; a 413 with no sentence
        // (a proxy's page) still says the file is too large (#554).
        throw new Error(
          uploadRefusalMessage(
            error.status,
            error.body,
            tx('Failed to import references (HTTP {0}).', [error.status])
          )
        )
      })
    )
    // Re-fetch the list instead of a full page reload, then close.
    importResult.value = { ok: true, message: 'References imported successfully.' }
    emit('imported')
    open.value = false
  } catch (error) {
    // Keep the dialog open so the failure stays visible to the user.
    importResult.value = { ok: false, message: error.message }
    console.error(error.message)
  } finally {
    isLoading.value = false
  }
}
</script>
