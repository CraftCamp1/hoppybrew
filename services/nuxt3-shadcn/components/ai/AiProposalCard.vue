<template>
  <section
    class="rounded-md border border-border bg-background p-3 space-y-3 text-sm"
    :aria-label="`${title}: ${proposal.name}`"
    data-testid="ai-proposal"
  >
    <header class="space-y-1">
      <p class="text-xs text-muted-foreground">{{ title }}</p>
      <p class="font-semibold break-words">{{ proposal.name }}</p>
      <p class="break-words">{{ proposal.reason }}</p>
    </header>

    <!-- Worked out by the app from the ingredients, not by the AI. -->
    <dl v-if="figures.length" class="grid grid-cols-3 gap-2" data-testid="ai-proposal-figures">
      <div v-for="figure in figures" :key="figure.label">
        <dt class="text-xs text-muted-foreground">{{ figure.label }}</dt>
        <dd class="font-medium tabular-nums">{{ figure.after }}</dd>
        <dd v-if="figure.before" class="text-xs text-muted-foreground tabular-nums">
          was {{ figure.before }}
        </dd>
      </div>
    </dl>

    <ul v-if="proposal.warnings.length" class="space-y-1">
      <li v-for="warning in proposal.warnings" :key="warning" class="flex gap-2">
        <Icon name="lucide:alert-triangle" class="mt-0.5 h-4 w-4 shrink-0 text-warn" />
        <span class="min-w-0 break-words">{{ warning }}</span>
      </li>
    </ul>

    <div v-if="proposal.changes.length" class="space-y-2" data-testid="ai-proposal-changes">
      <p class="text-xs text-muted-foreground">What changes</p>
      <ul class="space-y-2">
        <li v-for="(change, index) in proposal.changes" :key="index" class="break-words">
          <p>
            <span class="font-medium">{{ change.label }}</span>
            <span class="text-muted-foreground"> · {{ changeWords[change.kind] }}</span>
          </p>
          <p v-if="change.before" class="whitespace-pre-line text-muted-foreground line-through">
            <span class="sr-only">Before: </span>{{ change.before }}
          </p>
          <p v-if="change.after" class="whitespace-pre-line">
            <span class="sr-only">After: </span>{{ change.after }}
          </p>
        </li>
      </ul>
    </div>

    <details v-else :open="proposal.status === 'open'" data-testid="ai-proposal-recipe">
      <summary class="cursor-pointer text-xs text-muted-foreground pointer-coarse:py-2">
        The recipe
      </summary>
      <ul class="mt-2 space-y-1">
        <li v-for="(row, index) in proposal.ingredients" :key="`i${index}`" class="break-words">
          <span class="font-medium">{{ row.label }}</span>
          <span class="text-muted-foreground"> · {{ row.text || row.group }}</span>
        </li>
        <li v-for="fact in proposal.facts" :key="fact.label" class="whitespace-pre-line break-words">
          <span class="text-muted-foreground">{{ fact.label }}: </span>{{ fact.text }}
        </li>
      </ul>
    </details>

    <p v-if="error && !proposal.stale" class="text-destructive" role="alert" data-testid="ai-proposal-error">{{ error }}</p>

    <template v-if="proposal.status === 'open'">
      <p v-if="readOnly" class="text-xs text-muted-foreground" data-testid="ai-proposal-viewer">
        You are signed in as a viewer. Only a brewer or an administrator can {{ forBatch ? 'change a batch' : 'save a recipe' }}.
      </p>
      <p v-else-if="proposal.stale" class="text-warn" :role="error ? 'alert' : undefined" data-testid="ai-proposal-stale">
        <template v-if="forBatch">
          The batch or a profile has changed since this was suggested, so it cannot be applied. Ask again.
        </template>
        <template v-else>
          The recipe has changed since this proposal was made, so it cannot be updated with it. Save it
          as a new recipe, or ask again.
        </template>
      </p>
      <p v-else-if="beingEdited" class="text-xs text-muted-foreground">
        You are editing this recipe. Save or cancel that first to update it from here.
      </p>
      <div class="flex flex-wrap gap-2">
        <Button
          v-if="forBatch && !readOnly && !proposal.stale"
          size="sm"
          :disabled="busy"
          data-testid="ai-accept-batch"
          @click="decide('update')"
        >
          Apply to this batch
        </Button>
        <template v-if="!forBatch && !readOnly">
          <Button
            v-if="proposal.kind === 'change' && !proposal.stale"
            size="sm"
            :disabled="busy || beingEdited"
            data-testid="ai-accept-update"
            @click="decide('update')"
          >
            Update this recipe
          </Button>
          <Button
            size="sm"
            :variant="proposal.kind === 'change' && !proposal.stale ? 'outline' : 'default'"
            :disabled="busy"
            data-testid="ai-accept-new"
            @click="decide('new')"
          >
            {{ proposal.kind === 'change' ? 'Save as a new recipe' : 'Accept and save' }}
          </Button>
        </template>
        <Button
          size="sm"
          variant="ghost"
          :disabled="busy"
          data-testid="ai-dismiss"
          @click="decide('dismiss')"
        >
          Dismiss
        </Button>
      </div>
    </template>
    <p v-else-if="proposal.status === 'accepted'" data-testid="ai-proposal-saved">
      {{ forBatch ? 'Applied to the batch.' : 'Saved.' }}
      <NuxtLink
        v-if="forBatch && proposal.batch_id && !onItsPage"
        :to="`/batches/${proposal.batch_id}`"
        class="underline"
        data-testid="ai-proposal-batch-link"
      >
        Open the batch
      </NuxtLink>
      <NuxtLink
        v-if="proposal.saved_recipe_id"
        :to="`/recipes/${proposal.saved_recipe_id}`"
        class="underline"
        data-testid="ai-proposal-link"
      >
        Open the recipe
      </NuxtLink>
    </p>
    <p v-else class="text-muted-foreground">
      {{ proposal.status === 'dismissed' ? 'Dismissed.' : 'Replaced by a later proposal.' }}
    </p>
  </section>
</template>

<script setup lang="ts">
/**
 * A recipe or a batch's profiles, for a person to accept or dismiss. Nothing is
 * saved before a button here is pressed; the server checks everything again.
 */
import { computed, ref } from 'vue'
import { Button } from '@/components/ui/button'
import { useAiChat } from '@/composables/useAiChat'
import { useColourUnit, colourUnitLabel } from '@/composables/useColourUnit'
import { ebcToSrm } from '@/lib/colour'
import { errorMessage } from '@/lib/errors'
import type { AiFigures, AiProposal } from '@/types/aiChat'
import { tx } from '@/lib/translate'

const props = defineProps<{ proposal: AiProposal }>()

const { accept, dismiss, page } = useAiChat()
const { readOnly } = useCurrentUser()
const colourUnit = useColourUnit()
const busy = ref(false)
const error = ref('')

const changeWords = { added: 'added', removed: 'removed', changed: 'changed' }
const drink = computed(() => (props.proposal.beverage_type === 'cider' ? 'cider' : 'beer'))
const forBatch = computed(() => props.proposal.kind === 'batch')
const onItsPage = computed(
  () => page.value?.kind === 'batch' && page.value.id === props.proposal.batch_id
)
const title = computed(() =>
  forBatch.value ? tx('Suggested profiles') :
  props.proposal.kind === 'change' ? tx('Suggested change') : tx('Suggested {0} recipe', [drink.value])
)
const beingEdited = computed(
  () =>
    props.proposal.kind === 'change' &&
    page.value?.kind === 'recipe' &&
    page.value.id === props.proposal.recipe_id &&
    page.value.editing === true
)

type Key = keyof AiFigures
const written = (key: Key, value: number | null | undefined): string => {
  if (value === null || value === undefined) return ''
  if (key === 'og' || key === 'fg') return value.toFixed(3)
  if (key === 'abv') return `${value.toFixed(1)}%`
  if (key === 'ibu') return value.toFixed(0)
  const colour = colourUnit.value === 'srm' ? ebcToSrm(value) : value
  return `${colour.toFixed(0)} ${colourUnitLabel(colourUnit.value)}`
}
const figures = computed(() => {
  const { before, after } = props.proposal.figures
  const rows: [Key, string][] = [['og', 'OG'], ['fg', 'FG'], ['abv', 'ABV'], ['ibu', 'IBU'], ['colour_ebc', tx('Colour')]]
  return rows
    .map(([key, label]) => {
      const now = written(key, after[key])
      const old = written(key, before?.[key])
      return { label, after: now || 'none', before: old !== now ? old : '', empty: !now && !old }
    })
    .filter((row) => !row.empty)
})

async function decide(what: 'update' | 'new' | 'dismiss') {
  busy.value = true
  error.value = ''
  try {
    if (what === 'dismiss') await dismiss(props.proposal)
    else await accept(props.proposal, what)
  } catch (e) {
    error.value = errorMessage(e, tx('That did not work. Try again.'))
  } finally {
    busy.value = false
  }
}
</script>
