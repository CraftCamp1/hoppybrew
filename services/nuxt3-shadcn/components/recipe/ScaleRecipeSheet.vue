<template>
  <!--
    Full screen on a phone, a centred dialog from `sm` up -- the #303 shape the
    batch sheets use. Wider than those (`sm:max-w-2xl`) because the body is a
    before/after table, and squeezing that into `sm:max-w-xl` is exactly the
    cramped modal the owner asked us to stop making.

    The construction differs from its siblings in one way, and the preview run
    is why. They scroll the whole dialog, which is fine for a form of two
    inputs; this body is two tables and one of them has a row per ingredient --
    27 of them for one real recipe. Scrolled as one piece, the amounts table sat
    entirely below the fold with nothing to say it was there, and a sliver of
    the first row showed under the sticky action bar. So: a fixed header, a
    `flex-1 overflow-y-auto` body that is the only thing that scrolls, and a
    footer outside it that is genuinely pinned rather than stuck. Nothing can
    appear under the bar, and the body's own scrollbar says there is more.
  -->
  <AlertDialog :open="open" @update:open="onOpenChange">
    <AlertDialogContent
      class="flex w-full max-w-full h-[100dvh] flex-col gap-0 overflow-hidden
             rounded-none sm:h-auto sm:max-h-[85dvh] sm:max-w-2xl sm:rounded-lg"
      data-testid="scale-sheet"
    >
      <!--
        Only the title is pinned. The description is five lines on a 390px
        screen, and pinning it would spend a quarter of the phone's height on
        text the brewer has already read while they scroll 27 ingredient rows.
        `AlertDialogDescription` still wires up `aria-describedby` from inside
        the scroll area, so nothing is lost by moving it.
      -->
      <AlertDialogHeader class="shrink-0 pb-2">
        <AlertDialogTitle>Scale this recipe</AlertDialogTitle>
      </AlertDialogHeader>

      <!-- A recipe the app cannot scale explains itself rather than showing a
           dead button. -->
      <div v-if="scaling.blockedReason.value" class="flex-1 py-6">
        <!-- An `AlertDialogDescription` rather than a plain paragraph so this
             branch still has an `aria-describedby` target, as the normal
             branch does. -->
        <AlertDialogDescription data-testid="scale-blocked">
          {{ scaling.blockedReason.value }}
        </AlertDialogDescription>
      </div>

      <!-- `min-h-0` is what lets a flex child actually scroll: without it the
           item's min-content height wins and the overflow lands on the dialog
           again, which is the bug this layout exists to fix. -->
      <div v-else class="-mx-6 min-h-0 flex-1 space-y-6 overflow-y-auto px-6 py-4">
        <AlertDialogDescription>
          Pick the batch size you want to brew and every amount is multiplied
          to match. The beer itself does not change -- gravity, bitterness and
          colour come out the same, there is just more or less of it.
        </AlertDialogDescription>

        <div class="space-y-2">
          <Label for="scale-target">Batch size to scale to</Label>
          <div class="flex items-center gap-3">
            <Input
              id="scale-target"
              v-model="scaling.targetInput.value"
              type="number"
              inputmode="decimal"
              step="0.5"
              min="0.5"
              class="h-11 max-w-[10rem]"
              placeholder="e.g. 50"
              data-testid="scale-target"
            />
            <span class="text-sm text-muted-foreground">litres</span>
          </div>
          <p class="text-xs text-muted-foreground">
            Written for
            {{ formatQuantity(scaling.currentBatchSize.value, 'L') }}
            <template v-if="scaling.scaleFactor.value !== null">
              &middot; everything is multiplied by
              <span class="font-medium text-foreground" data-testid="scale-factor">
                {{ formatFactor(scaling.scaleFactor.value) }}
              </span>
            </template>
          </p>
        </div>

        <!-- Common batch sizes, because typing 50 every time is the kind of
             friction a button is meant to remove. -->
        <div class="flex flex-wrap gap-2">
          <Button
            v-for="size in quickSizes"
            :key="size"
            type="button"
            variant="outline"
            size="sm"
            class="h-9"
            :data-testid="`scale-quick-${size}`"
            @click="scaling.targetInput.value = String(size)"
          >
            {{ size }} L
          </Button>
        </div>

        <div v-if="scaling.previewing.value" class="py-4 text-sm text-muted-foreground">
          Working out the new amounts...
        </div>

        <template v-else-if="scaling.preview.value">
          <!--
            The estimates first, because "the beer did not change" is the thing
            worth checking before a single weight is read.
          -->
          <div class="space-y-2">
            <h3 class="text-sm font-semibold">The beer</h3>
            <div class="overflow-x-auto rounded-md border border-border">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Estimate</TableHead>
                    <TableHead class="text-right">Now</TableHead>
                    <TableHead class="text-right">After scaling</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  <TableRow v-for="row in scaling.metricComparison.value" :key="row.label">
                    <TableCell>{{ row.label }}</TableCell>
                    <TableCell class="text-right tabular-nums">
                      {{ formatMetric(row.before, row.digits) }}
                    </TableCell>
                    <TableCell class="text-right tabular-nums">
                      {{ formatMetric(row.after, row.digits) }}
                    </TableCell>
                  </TableRow>
                </TableBody>
              </Table>
            </div>
            <p
              v-if="scaling.beerIsUnchanged.value === true"
              class="text-xs text-muted-foreground"
              data-testid="scale-unchanged"
            >
              Unchanged, as it should be: scaling changes how much you brew,
              not what you brew.
            </p>
            <p
              v-else-if="scaling.beerIsUnchanged.value === false"
              class="text-xs text-destructive"
              data-testid="scale-changed"
            >
              These estimates moved, which scaling should not do. Check the
              recipe's amounts before you brew it.
            </p>
          </div>

          <div class="space-y-2">
            <h3 class="text-sm font-semibold">The amounts</h3>
            <div class="overflow-x-auto rounded-md border border-border">
              <Table data-testid="scale-amounts">
                <TableHeader>
                  <TableRow>
                    <TableHead>Ingredient</TableHead>
                    <TableHead class="text-right">Now</TableHead>
                    <TableHead class="text-right">After</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  <TableRow
                    v-for="(row, index) in scaling.amountRows.value"
                    :key="`${row.kind}-${row.name}-${index}`"
                  >
                    <TableCell>
                      <div class="font-medium">{{ row.name }}</div>
                      <div class="text-xs text-muted-foreground">{{ row.kind }}</div>
                    </TableCell>
                    <TableCell class="text-right tabular-nums">
                      {{ formatQuantity(row.before, row.unit) }}
                    </TableCell>
                    <TableCell class="text-right font-medium tabular-nums">
                      {{ formatQuantity(row.after, row.unit) }}
                    </TableCell>
                  </TableRow>
                  <TableRow v-if="!scaling.amountRows.value.length">
                    <TableCell colspan="3" class="text-sm text-muted-foreground">
                      This recipe has no ingredients to scale yet.
                    </TableCell>
                  </TableRow>
                </TableBody>
              </Table>
            </div>
          </div>

          <!--
            Said out loud rather than hidden in the yeast row. Pitching is not
            linear in packets, and a recipe that now says 1.4 packets would be
            a number the app invented.
          -->
          <div
            v-if="hasYeast"
            class="rounded-md border border-border bg-muted/40 p-3 text-xs
                   text-muted-foreground"
            data-testid="scale-yeast-note"
          >
            Yeast is scaled with everything else, but you cannot buy a
            fraction of a packet. Check the pitch against the new volume -- a
            bigger batch often wants a starter rather than simply more dry
            yeast.
          </div>

          <p class="text-xs text-muted-foreground">
            The recipe as it is now is saved to its version history first, so
            the original amounts can be read back.
          </p>
        </template>
      </div>

      <!--
        Cancel and Apply, outside the scroll area so they are always there.
        `-mx-6 px-6` makes the rule above them run the full width of the sheet
        rather than stopping at the content padding.
      -->
      <div
        class="-mx-6 -mb-6 shrink-0 border-t border-border bg-background px-6 py-4"
        data-testid="scale-actions"
      >
        <p
          v-if="scaling.errorMessage.value"
          class="mb-3 text-sm text-destructive"
          data-testid="scale-error"
        >
          {{ scaling.errorMessage.value }}
        </p>
        <AlertDialogFooter class="gap-2">
          <Button
            type="button"
            variant="outline"
            class="h-11 w-full sm:w-auto"
            data-testid="scale-cancel"
            @click="cancel"
          >
            Cancel
          </Button>
          <Button
            type="button"
            class="h-11 w-full sm:w-auto"
            :disabled="!scaling.canScale.value || scaling.applying.value || scaling.previewing.value"
            data-testid="scale-apply"
            @click="apply"
          >
            {{ applyLabel }}
          </Button>
        </AlertDialogFooter>
      </div>
    </AlertDialogContent>
  </AlertDialog>
</template>

<script setup lang="ts">
/**
 * The recipe scaling sheet (#452).
 *
 * Two things it does that a plain "set the batch size" box would not, and
 * which are the reason it is a sheet with a preview at all:
 *
 * 1. **It shows the estimates before and after.** The claim scaling makes is
 *    that the beer does not change, and an unchanged OG/IBU/colour row is how
 *    a brewer confirms the app did what it said. If they ever move, that is
 *    the loudest thing on the screen rather than something discovered on brew
 *    day.
 * 2. **Nothing is written until Apply.** The preview comes from
 *    `POST /recipes/{id}/scale`, which has always written nothing; the write
 *    is `POST /recipes/{id}/scale/apply`, added for this. Keeping them apart
 *    is what makes it safe to type a number and look.
 *
 * The rules and the arithmetic live in `useRecipeScaling`, not here, so they
 * can be unit-tested -- the same split as `useBatchEquipmentSelection`.
 */
import { computed, watch } from 'vue'
import {
  AlertDialog,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
// Imported rather than left to Nuxt's auto-import, matching the batch sheets:
// it keeps the component mountable in vitest, where there is no auto-import
// transform.
import { useApi } from '@/composables/useApi'
import { useToast } from '@/composables/useToast'
import {
  formatQuantity,
  useRecipeScaling,
  type ScalePreview,
} from '@/composables/useRecipeScaling'
import type { Recipe } from '~/types/recipe'
import { tx, uiLocale } from '@/lib/translate'

const props = defineProps<{
  open: boolean
  recipe: Recipe | null
}>()

const emit = defineEmits<{
  'update:open': [value: boolean]
  /** Applied; the parent refetches the recipe. */
  scaled: []
}>()

const api = useApi()
const toast = useToast()

const recipeRef = computed(() => props.recipe)
const scaling = useRecipeScaling(recipeRef)

/**
 * Common homebrew batch sizes, in litres: 10 and 20 for a small or test
 * batch, 25 for the size most kits and shop recipe packs are scaled to, and
 * 50 for a double of that. Any other size is typed into the field above.
 */
const quickSizes = [10, 20, 25, 50]

const hasYeast = computed(
  () => (props.recipe?.yeasts?.length ?? 0) > 0
)

const applyLabel = computed(() => {
  if (scaling.applying.value) return tx('Scaling...')
  const target = scaling.targetBatchSize.value
  return target === null
    ? tx('Scale recipe')
    : tx('Scale to {0}', [formatQuantity(target, 'L')])
})

/** Debounce handle for the preview, so each keystroke is not a request. */
let previewTimer: ReturnType<typeof setTimeout> | null = null

function clearPreviewTimer() {
  if (previewTimer !== null) {
    clearTimeout(previewTimer)
    previewTimer = null
  }
}

/** One call to the preview endpoint at a given batch size. */
function scaleAt(size: number) {
  return api.post<ScalePreview>(`/recipes/${props.recipe!.id}/scale`, {
    target_batch_size: size,
  })
}

async function fetchPreview() {
  const target = scaling.targetBatchSize.value
  const current = scaling.currentBatchSize.value
  if (!props.recipe?.id || target === null || current === null) {
    scaling.preview.value = null
    return
  }
  scaling.previewing.value = true
  scaling.errorMessage.value = null
  // Two calls, and the "Now" one is not redundant: it is the same calculator
  // at the size the recipe already is, which is what makes the two columns
  // comparable. The recipe's *stored* estimates come from Brewfather and do
  // not always agree with this app's -- live recipe 18 is 89.2 stored against
  // 96.9 computed -- so a stored-against-computed table would show a jump
  // scaling did not cause. See `useRecipeScaling`'s rule 6.
  const [now, after] = await Promise.all([scaleAt(current), scaleAt(target)])
  // A target that is no longer the one in the box is a stale answer: the
  // brewer kept typing while this was in flight, so dropping it is what keeps
  // the table from flickering back to an older number (the `useLatestRequest`
  // problem, solved locally because there are only these two requests).
  if (scaling.targetBatchSize.value !== target) return
  scaling.previewing.value = false
  const failure = after.error.value || now.error.value
  if (failure) {
    scaling.preview.value = null
    scaling.baseline.value = null
    scaling.errorMessage.value = failure
    return
  }
  scaling.baseline.value = now.data.value ?? null
  scaling.preview.value = after.data.value ?? null
}

watch(
  () => [props.open, scaling.targetBatchSize.value] as const,
  ([isOpen]) => {
    clearPreviewTimer()
    if (!isOpen) return
    if (!scaling.canScale.value) {
      scaling.preview.value = null
      return
    }
    previewTimer = setTimeout(fetchPreview, 250)
  }
)

watch(
  () => props.open,
  (isOpen) => {
    if (isOpen) scaling.reset()
  },
  { immediate: true }
)

function onOpenChange(value: boolean) {
  if (!value) cancel()
}

/** Close without writing anything. */
function cancel() {
  clearPreviewTimer()
  emit('update:open', false)
}

async function apply() {
  const target = scaling.targetBatchSize.value
  if (!props.recipe?.id || target === null || !scaling.canScale.value) return
  clearPreviewTimer()
  scaling.applying.value = true
  scaling.errorMessage.value = null
  const response = await api.post(
    `/recipes/${props.recipe.id}/scale/apply`,
    { target_batch_size: target }
  )
  scaling.applying.value = false
  if (response.error.value) {
    // Kept in the sheet rather than thrown as a toast: a refused scale means
    // the sheet stays open on the number that was refused.
    scaling.errorMessage.value = response.error.value
    return
  }
  toast.success(
    tx('Every amount is now for {0}. The previous version is in the recipe history.', [formatQuantity(target, 'L')]),
    { title: tx('Recipe scaled') }
  )
  emit('scaled')
  emit('update:open', false)
}

/** A factor as "3.33x", which reads better than 3.3333333333333335. */
function formatFactor(factor: number | null): string {
  if (factor === null) return '--'
  return `${formatQuantity(factor)}x`
}

/** An estimate at its own precision; `--` for one the recipe does not have. */
function formatMetric(value: number | null, digits: number): string {
  if (value === null) return '--'
  const locale = uiLocale()
  if (!locale) return value.toFixed(digits)
  return Number(value.toFixed(digits)).toLocaleString(locale, {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
    useGrouping: false,
  })
}
</script>
