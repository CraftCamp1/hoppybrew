<script setup lang="ts">
/**
 * "Share this recipe" (docs/shared-recipes.md): shows, word for word, what
 * would be public before anything leaves the app, and then opens the shared
 * recipes' form on GitHub, filled in. The person submits it there themselves.
 *
 * Everything the server says is on screen: what is missing, somebody else's
 * name on the recipe ("did you write it?"), and the credit of the recipe a
 * copy came from, which cannot be edited. A recipe too long for an address
 * is copied or saved as a file, and pasted into the form.
 */
import { computed, ref, watch } from 'vue'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import { useShareRecipe } from '@/composables/useShareRecipe'
import { copyText, downloadText } from '@/lib/handOver'
import { sharedLicence, webAddress } from '@/lib/sharedRecipe'

const open = defineModel<boolean>('open', { default: false })
const props = defineProps<{
  recipeId: string | number
  recipeName?: string
}>()

const { form, preview, error, ready, start } = useShareRecipe(() => props.recipeId)
const formUrl = computed(() => webAddress(preview.value?.form_url))
const submitUrl = computed(() => webAddress(preview.value?.submit_url))

const textBox = ref<HTMLTextAreaElement | null>(null)
const copied = ref<'yes' | 'no' | null>(null)

watch(
  open,
  (now) => {
    if (!now) return
    copied.value = null
    start()
  },
  { immediate: true }
)
// A changed text is not the one on the clipboard.
watch(
  () => preview.value?.text,
  () => {
    copied.value = null
  }
)

async function copyFile() {
  const text = preview.value?.text
  if (!text) return
  copied.value = (await copyText(text, textBox.value)) ? 'yes' : 'no'
}

function saveFile() {
  const text = preview.value?.text
  if (text) downloadText(text, preview.value?.file_name || 'recipe.json')
}
</script>

<template>
  <Dialog v-model:open="open">
    <DialogContent class="sm:max-h-[90dvh] sm:max-w-2xl sm:overflow-y-auto" data-testid="share-dialog">
      <DialogHeader>
        <DialogTitle>Share {{ recipeName ? `"${recipeName}"` : 'this recipe' }}</DialogTitle>
        <DialogDescription>
          Shared recipes are public. Anyone can read, copy and brew them, under the licence CC BY 4.0, as long as they
          credit you. Nothing leaves HoppyBrew until you open the form below.
        </DialogDescription>
      </DialogHeader>

      <!-- Refused, or no answer: only the reason, there is nothing to fill in. -->
      <template v-if="error && !preview">
        <Alert data-testid="share-refused">
          <Icon name="lucide:info" class="h-4 w-4" aria-hidden="true" />
          <AlertTitle>This recipe cannot be shared</AlertTitle>
          <AlertDescription>{{ error }}</AlertDescription>
        </Alert>
      </template>

      <div v-else-if="!preview" role="status" class="flex justify-center py-8">
        <Icon name="lucide:loader-2" class="h-6 w-6 animate-spin text-muted-foreground" aria-hidden="true" />
        <span class="sr-only">Preparing the recipe…</span>
      </div>

      <!-- `min-w-0`: a grid item grows to its widest line otherwise. -->
      <div v-else class="min-w-0 space-y-5">
        <div
          v-if="preview.written_by"
          class="space-y-2 rounded-lg border border-amber-300 p-4 text-sm dark:border-amber-700"
          data-testid="share-did-you-write"
        >
          <p class="font-medium">Did you write this recipe?</p>
          <p class="break-words text-muted-foreground">
            It names {{ preview.written_by }}. A recipe from a book, a website or another brewer is not yours to share
            unless they agree.
          </p>
          <Checkbox id="share-confirmed" v-model:checked="form.confirmed" class="items-start leading-snug">
            I wrote it, or its author lets me share it
          </Checkbox>
        </div>

        <p v-if="preview.based_on" class="break-words text-sm text-muted-foreground" data-testid="share-based-on">
          This is your version of "{{ preview.based_on.name }}" by {{ preview.based_on.author }}
          ({{ sharedLicence(preview.based_on.licence)?.label }}). That credit goes with it and cannot be taken out.
        </p>

        <div class="space-y-2">
          <Label for="share-author">Name to credit</Label>
          <Input id="share-author" v-model="form.author" maxlength="60" autocomplete="off" data-testid="share-author" />
          <p class="text-xs text-muted-foreground">Shown next to the recipe. It does not have to be your real name.</p>
        </div>

        <div class="space-y-2">
          <Label for="share-description">Description</Label>
          <Textarea
            id="share-description" v-model="form.description" rows="3" maxlength="1000"
            placeholder="What does it taste like, and who is it for?" data-testid="share-description" />
        </div>

        <div class="space-y-3">
          <Checkbox id="share-brewed" v-model:checked="form.brewed" class="flex leading-snug">
            I have brewed this recipe
          </Checkbox>
          <Checkbox
            v-if="preview.has_notes" id="share-notes" v-model:checked="form.include_notes"
            class="flex leading-snug">
            Include the notes. Read them below first
          </Checkbox>
        </div>

        <div class="space-y-2">
          <Label for="share-text">This is exactly what will be public</Label>
          <textarea
            id="share-text" ref="textBox" readonly rows="10" spellcheck="false" :value="preview.text ?? ''"
            class="block w-full resize-y rounded-md border border-input bg-muted/40 p-3 font-mono text-xs leading-relaxed focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            data-testid="share-text" />
          <p class="text-xs text-muted-foreground">
            Left out: your account, prices, suppliers, stock, batches, pictures,
            {{ preview.has_notes && !form.include_notes ? 'the notes and tasting notes.' : 'tasting notes.' }}
          </p>
        </div>

        <Alert v-if="error || preview.problems.length" data-testid="share-problems">
          <Icon name="lucide:alert-triangle" class="h-4 w-4" aria-hidden="true" />
          <AlertTitle>Before you can share it</AlertTitle>
          <AlertDescription>
            <p v-if="error">{{ error }}</p>
            <ul class="list-disc space-y-1 pl-4">
              <li v-for="problem in preview.problems" :key="problem">{{ problem }}</li>
            </ul>
          </AlertDescription>
        </Alert>

        <template v-if="preview.ready">
          <Alert v-if="preview.too_long && formUrl" data-testid="share-too-long">
            <Icon name="lucide:clipboard-copy" class="h-4 w-4" aria-hidden="true" />
            <AlertTitle>This recipe is too long to fill in for you</AlertTitle>
            <AlertDescription>
              <ol class="list-decimal space-y-1 pl-4">
                <li>Copy the text, or save it as a file.</li>
                <li>Open the form on GitHub and paste the whole text into the box "Recipe".</li>
                <li>Fill in the name to credit, tick the licence box and submit it.</li>
              </ol>
            </AlertDescription>
          </Alert>
          <p v-else-if="formUrl" class="text-sm text-muted-foreground" data-testid="share-next">
            The next step opens a form on GitHub with this text filled in. You need a GitHub account, and the form will
            show its name. The recipe is sent when you submit the form, and published after somebody has checked it.
          </p>
          <p v-else class="text-sm text-muted-foreground" data-testid="share-no-form">
            This server uses a collection of its own, which has no form HoppyBrew knows. Copy the text or save it as a
            file, and send it to whoever runs the collection.
          </p>
        </template>
        <p v-if="copied" role="status" class="text-sm font-medium" data-testid="share-copied">
          {{
            copied === 'yes'
              ? 'Copied. Paste it into the box "Recipe" of the form.'
              : 'Your browser did not allow copying. Select the text above and copy it, or save it as a file.'
          }}
        </p>
      </div>

      <DialogFooter>
        <Button variant="outline" @click="open = false">{{ error && !preview ? 'Close' : 'Cancel' }}</Button>
        <template v-if="preview">
          <Button variant="outline" :disabled="!ready" data-testid="share-download" @click="saveFile">
            <Icon name="lucide:download" class="mr-2 h-4 w-4" />
            Save as file
          </Button>
          <Button variant="outline" :disabled="!ready" data-testid="share-copy" @click="copyFile">
            <Icon name="lucide:copy" class="mr-2 h-4 w-4" />
            Copy text
          </Button>
          <Button v-if="ready && (submitUrl || formUrl)" as-child>
            <a
              :href="(submitUrl || formUrl)!" target="_blank" rel="noopener noreferrer"
              data-testid="share-open-form">
              <Icon name="lucide:external-link" class="mr-2 h-4 w-4" />
              {{ submitUrl ? 'Open the form on GitHub' : 'Open the empty form' }}
            </a>
          </Button>
          <Button v-else-if="!ready" disabled data-testid="share-open-form-off">
            <Icon name="lucide:external-link" class="mr-2 h-4 w-4" />
            Open the form on GitHub
          </Button>
        </template>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>
