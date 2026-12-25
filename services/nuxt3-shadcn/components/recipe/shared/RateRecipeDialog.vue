<script setup lang="ts">
/**
 * "Rate it" (docs/shared-recipes.md): a score and a note for a shared recipe.
 * There is no server for ratings, so this only fills in the collection's form
 * on GitHub; the person sends it there, under their own name.
 */
import { computed, ref, watch } from 'vue'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import { RATING_NOTE_MAX, ratingFormUrl, ratingNoteProblem } from '@/lib/sharedRecipe'
import { tx } from '@/lib/translate'

const open = defineModel<boolean>('open', { default: false })
const props = defineProps<{
  /** The recipe's page in the collection. */
  url: string
  name: string
}>()

const SCORES = [
  { value: 1, label: tx('Not again') },
  { value: 2, label: tx('Not great') },
  { value: 3, label: tx('Good') },
  { value: 4, label: tx('Very good') },
  { value: 5, label: tx('Excellent') },
] as const

const score = ref<number | null>(null)
const note = ref('')
watch(open, (now) => {
  if (!now) return
  score.value = null
  note.value = ''
})

const problem = computed(() => ratingNoteProblem(note.value))
const label = computed(() => SCORES.find((s) => s.value === score.value)?.label ?? tx('Tap a star'))
const formUrl = computed(() =>
  score.value && !problem.value
    ? ratingFormUrl(props.url, { name: props.name, score: score.value, note: note.value })
    : null
)
</script>

<template>
  <Dialog v-model:open="open">
    <DialogContent class="sm:max-w-lg" data-testid="rate-dialog">
      <DialogHeader>
        <DialogTitle>Rate "{{ name }}"</DialogTitle>
        <DialogDescription>
          For a recipe you have brewed. Your rating is public, under your GitHub name. Nothing leaves HoppyBrew until
          you send the form on GitHub.
        </DialogDescription>
      </DialogHeader>

      <div class="min-w-0 space-y-5">
        <fieldset>
          <legend class="text-sm font-medium">How was it?</legend>
          <div class="mt-1 flex flex-wrap items-center gap-x-3">
            <div class="flex">
              <label
                v-for="s in SCORES" :key="s.value"
                class="flex h-11 w-11 cursor-pointer items-center justify-center rounded-md hover:bg-accent has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-ring">
                <input
                  v-model="score" type="radio" name="shared-recipe-score" :value="s.value" class="sr-only"
                  :data-testid="`rate-${s.value}`">
                <span class="sr-only">{{ s.value }} of 5: {{ s.label }}</span>
                <Icon
                  name="mdi:star" class="h-7 w-7" aria-hidden="true"
                  :class="score && s.value <= score ? 'text-primary' : 'text-muted-foreground/40'" />
              </label>
            </div>
            <span class="text-sm text-muted-foreground" aria-hidden="true" data-testid="rate-label">{{ label }}</span>
          </div>
        </fieldset>

        <div class="space-y-2">
          <Label for="rate-note">Note (optional)</Label>
          <Textarea
            id="rate-note" v-model="note" rows="4" :maxlength="RATING_NOTE_MAX"
            placeholder="How did it go, and what did you change?" aria-describedby="rate-note-help"
            data-testid="rate-note" />
          <p id="rate-note-help" class="text-xs" :class="problem ? 'text-destructive' : 'text-muted-foreground'">
            {{ problem ?? 'Shown with the recipe after somebody has read it. The score counts at once.' }}
          </p>
        </div>

        <p class="text-sm text-muted-foreground">
          You need a GitHub account. On the form, tick that you brewed the recipe and send it. To change your rating
          later, rate it again.
        </p>
      </div>

      <DialogFooter>
        <Button variant="outline" @click="open = false">Cancel</Button>
        <Button v-if="formUrl" as-child>
          <a :href="formUrl" target="_blank" rel="noopener noreferrer" data-testid="rate-open-form">
            <Icon name="lucide:external-link" class="mr-2 h-4 w-4" />
            Open the form on GitHub
          </a>
        </Button>
        <Button v-else disabled data-testid="rate-open-form-off">
          <Icon name="lucide:external-link" class="mr-2 h-4 w-4" />
          Open the form on GitHub
        </Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>
