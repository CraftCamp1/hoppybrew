<script setup lang="ts">
/**
 * Add or edit one recipe ingredient: a fermentable, hop, yeast or misc.
 *
 * Presentational: the form, the library and the save live in
 * `useRecipeIngredientEditor` on the page and come in as `v-model`s and props;
 * Save emits `save`. The name box suggests the ingredient library's entries
 * (a `<datalist>`, so free text always works -- a fresh install's library is
 * empty). Every keystroke emits `name-change`; when the name is now exactly a
 * library entry's (picked from the list, or typed in full) the editor
 * prefills the form from it.
 *
 * A cider recipe's fermentables are a must (`options.must`): a juice is
 * entered in litres with its gravity (SG or Brix) and what its label says,
 * anything else by weight with its sugar content. The selects offer the
 * recipe's beverage type's own words (`options`); without `options` this is
 * the beer dialog.
 *
 * Below `sm` the dialog is the app's bottom sheet (DialogContent), the boxes
 * are one to a row and 16px (no iOS zoom on focus), and the buttons are full
 * width.
 */
import { computed } from 'vue'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import {
  FERMENTABLE_TYPES,
  GRAVITY_UNITS,
  HOP_FORMS,
  HOP_USES,
  INGREDIENT_NOUN,
  MISC_TYPES,
  MISC_UNITS,
  MISC_USES,
  YEAST_FORMS,
  YEAST_TYPES,
  YEAST_UNITS,
  isJuiceType,
  withCurrent,
  type IngredientEditorOptions,
  type IngredientForm,
  type IngredientKind,
  type LibraryEntry,
} from '@/composables/recipeIngredientEditor'
import type { ColorUnit } from '@/composables/userPreferences/options'
import { PRESERVATIVE_WARNING } from '@/lib/must'
import { tx } from '@/lib/translate'

const props = defineProps<{
  kind: IngredientKind
  /** Editing a stored row (Save) rather than adding one (Add). */
  editing: boolean
  library: LibraryEntry[]
  colourUnit: ColorUnit
  error: string
  saving: boolean
  /** What the recipe's beverage type changes; left out, the beer dialog. */
  options?: IngredientEditorOptions
}>()

const open = defineModel<boolean>('open', { default: false })
const form = defineModel<IngredientForm>('form', { required: true })

const emit = defineEmits<{
  save: []
  'name-change': [name: string]
}>()

const fermentableTypes = computed(() => props.options?.fermentableTypes ?? FERMENTABLE_TYPES)
const miscTypes = computed(() => props.options?.miscTypes ?? MISC_TYPES)
const miscUses = computed(() => props.options?.miscUses ?? MISC_USES)
const yeastTypes = computed(() => props.options?.yeastTypes ?? YEAST_TYPES)
/** A must fermentable measured in litres (juice) rather than weighed. */
const isJuice = computed(() => form.value.must && isJuiceType(form.value.type))

const noun = computed(() =>
  props.kind === 'fermentable' && form.value.must
    ? isJuice.value ? tx('juice') : tx('sugar or sweetener')
    : props.kind === 'misc' && props.options?.must ? tx('additive') : INGREDIENT_NOUN[props.kind]
)
const title = computed(() => props.editing ? tx('Edit {0}', [noun.value]) : tx('Add {0}', [noun.value]))
const listId = computed(() => `ingredient-library-${props.kind}`)
const colourLabel = computed(() => tx('Colour ({0})', [props.colourUnit.toUpperCase()]))
const hopTimeLabel = computed(() =>
  form.value.use === 'Dry Hop' ? tx('Time (days)') : tx('Time (min)')
)

const INPUT = 'h-11 text-base sm:text-sm'
const SELECT =
  'flex h-11 w-full rounded-md border border-input bg-card dark:bg-secondary px-3 py-2 text-base sm:text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring'

const id = (field: string) => `ingredient-${props.kind}-${field}`
</script>

<template>
  <Dialog v-model:open="open">
    <DialogContent class="sm:max-w-lg" data-testid="ingredient-dialog">
      <DialogHeader>
        <DialogTitle>{{ title }}</DialogTitle>
        <DialogDescription>
          Saved to the recipe straight away.
          <template v-if="library.length">Start typing to pick from the ingredient library, or type any name.</template>
        </DialogDescription>
      </DialogHeader>

      <form class="grid grid-cols-1 sm:grid-cols-2 gap-4" novalidate @submit.prevent="emit('save')">
        <div class="space-y-2 sm:col-span-2">
          <Label :for="id('name')">Name</Label>
          <Input
            :id="id('name')"
            v-model="form.name"
            :list="library.length ? listId : undefined"
            autocomplete="off"
            required
            :class="INPUT"
            @update:model-value="(value: string | number) => emit('name-change', String(value))"
          />
          <datalist v-if="library.length" :id="listId">
            <option v-for="entry in library" :key="entry.id" :value="entry.name" />
          </datalist>
        </div>

        <!-- A must: juice in litres, sugar and sweeteners by weight -->
        <template v-if="kind === 'fermentable' && form.must">
          <div class="space-y-2">
            <Label :for="id('type')">Type</Label>
            <select :id="id('type')" v-model="form.type" :class="SELECT" data-testid="must-type">
              <option v-for="o in withCurrent(fermentableTypes, form.type)" :key="o" :value="o">{{ tx(o) }}</option>
            </select>
          </div>
          <div class="space-y-2">
            <Label :for="id('amount')">{{ isJuice ? 'Amount (L)' : 'Amount (kg)' }}</Label>
            <Input :id="id('amount')" v-model="form.amount" type="number" inputmode="decimal" step="0.001" min="0" :class="INPUT" />
          </div>
          <template v-if="isJuice">
            <div class="grid grid-cols-[1fr_6rem] gap-2">
              <div class="space-y-2">
                <Label :for="id('potential')">Gravity</Label>
                <Input
                  :id="id('potential')" v-model="form.potential" type="number" inputmode="decimal" step="0.001"
                  :placeholder="form.gravityUnit === 'Brix' ? '12.4' : '1.050'" :class="INPUT" />
              </div>
              <div class="space-y-2">
                <Label :for="id('gravity-unit')">Unit</Label>
                <select :id="id('gravity-unit')" v-model="form.gravityUnit" :class="SELECT">
                  <option v-for="o in GRAVITY_UNITS" :key="o" :value="o">{{ tx(o) }}</option>
                </select>
              </div>
            </div>
            <div class="space-y-3 sm:col-span-2">
              <label class="flex min-h-11 items-center gap-3 text-base sm:text-sm">
                <input :id="id('pasteurised')" v-model="form.pasteurised" type="checkbox" class="h-5 w-5" />
                Pasteurised
              </label>
              <label class="flex min-h-11 items-center gap-3 text-base sm:text-sm">
                <input :id="id('preservatives')" v-model="form.hasPreservatives" type="checkbox" class="h-5 w-5" />
                The label lists a preservative (sorbate E202, benzoate E211)
              </label>
              <p
                v-if="form.hasPreservatives" role="alert" data-testid="ingredient-preservative-warning"
                class="rounded-md border border-warn/40 bg-warn/10 p-3 text-sm text-foreground">
                {{ PRESERVATIVE_WARNING }}
              </p>
            </div>
          </template>
          <template v-else>
            <div class="space-y-2">
              <Label :for="id('yield')">Sugar content (%)</Label>
              <Input
                :id="id('yield')" v-model="form.yield" type="number" inputmode="decimal" step="1" min="0" max="100"
                placeholder="100" :class="INPUT" />
              <p class="text-xs text-muted-foreground">
                100 for sugar (and when left blank), about 80 for honey, the Brix for a syrup.
              </p>
            </div>
            <label class="flex min-h-11 items-center gap-3 text-base sm:col-span-2 sm:text-sm">
              <input :id="id('not-fermentable')" v-model="form.notFermentable" type="checkbox" class="h-5 w-5" />
              Yeast does not ferment it (lactose, erythritol, xylitol, stevia): it stays and sweetens
            </label>
          </template>
        </template>

        <!-- Fermentable -->
        <template v-if="kind === 'fermentable' && !form.must">
          <div class="space-y-2">
            <Label :for="id('amount')">Amount (kg)</Label>
            <Input :id="id('amount')" v-model="form.amount" type="number" inputmode="decimal" step="0.001" min="0" :class="INPUT" />
          </div>
          <div class="space-y-2">
            <Label :for="id('type')">Type</Label>
            <select :id="id('type')" v-model="form.type" :class="SELECT">
              <option value="">—</option>
              <option v-for="o in withCurrent(fermentableTypes, form.type)" :key="o" :value="o">{{ tx(o) }}</option>
            </select>
          </div>
          <div class="space-y-2">
            <Label :for="id('colour')">{{ colourLabel }}</Label>
            <Input :id="id('colour')" v-model="form.colour" type="number" inputmode="decimal" step="0.1" min="0" :class="INPUT" />
          </div>
          <div class="space-y-2">
            <Label :for="id('yield')">Yield (%)</Label>
            <Input :id="id('yield')" v-model="form.yield" type="number" inputmode="decimal" step="0.1" min="0" max="100" :class="INPUT" />
          </div>
          <div class="space-y-2">
            <Label :for="id('potential')">Potential (SG)</Label>
            <Input :id="id('potential')" v-model="form.potential" type="number" inputmode="decimal" step="0.001" placeholder="1.037" :class="INPUT" />
          </div>
        </template>

        <!-- Hop -->
        <template v-if="kind === 'hop'">
          <div class="space-y-2">
            <Label :for="id('amount')">Amount (g)</Label>
            <Input :id="id('amount')" v-model="form.amount" type="number" inputmode="decimal" step="0.1" min="0" :class="INPUT" />
          </div>
          <div class="space-y-2">
            <Label :for="id('alpha')">Alpha acid (%)</Label>
            <Input :id="id('alpha')" v-model="form.alpha" type="number" inputmode="decimal" step="0.1" min="0" max="100" :class="INPUT" />
          </div>
          <div class="space-y-2">
            <Label :for="id('use')">{{ tx('Use##when') }}</Label>
            <select :id="id('use')" v-model="form.use" :class="SELECT">
              <option v-for="o in withCurrent(HOP_USES, form.use)" :key="o" :value="o">{{ tx(o) }}</option>
            </select>
          </div>
          <div class="space-y-2">
            <Label :for="id('time')">{{ hopTimeLabel }}</Label>
            <Input :id="id('time')" v-model="form.time" type="number" inputmode="decimal" step="1" min="0" :class="INPUT" />
          </div>
          <div class="space-y-2">
            <Label :for="id('form')">Form</Label>
            <select :id="id('form')" v-model="form.form" :class="SELECT">
              <option value="">—</option>
              <option v-for="o in withCurrent(HOP_FORMS, form.form)" :key="o" :value="o">{{ tx(o) }}</option>
            </select>
          </div>
        </template>

        <!-- Yeast -->
        <template v-if="kind === 'yeast'">
          <div class="space-y-2">
            <Label :for="id('type')">Type</Label>
            <select :id="id('type')" v-model="form.type" :class="SELECT">
              <option value="">—</option>
              <option v-for="o in withCurrent(yeastTypes, form.type)" :key="o" :value="o">{{ tx(o) }}</option>
            </select>
          </div>
          <div class="space-y-2">
            <Label :for="id('form')">Form</Label>
            <select :id="id('form')" v-model="form.form" :class="SELECT">
              <option value="">—</option>
              <option v-for="o in withCurrent(YEAST_FORMS, form.form)" :key="o" :value="o">{{ tx(o) }}</option>
            </select>
          </div>
          <div class="space-y-2">
            <Label :for="id('attenuation')">Attenuation (%)</Label>
            <Input :id="id('attenuation')" v-model="form.attenuation" type="number" inputmode="decimal" step="1" min="0" max="100" :class="INPUT" />
          </div>
          <div class="grid grid-cols-[1fr_6rem] gap-2">
            <div class="space-y-2">
              <Label :for="id('amount')">Amount</Label>
              <Input :id="id('amount')" v-model="form.amount" type="number" inputmode="decimal" step="0.5" min="0" :class="INPUT" />
            </div>
            <div class="space-y-2">
              <Label :for="id('unit')">Unit</Label>
              <select :id="id('unit')" v-model="form.unit" :class="SELECT">
                <option v-for="o in YEAST_UNITS" :key="o" :value="o">{{ tx(o) }}</option>
              </select>
            </div>
          </div>
        </template>

        <!-- Misc -->
        <template v-if="kind === 'misc'">
          <div class="grid grid-cols-[1fr_6rem] gap-2">
            <div class="space-y-2">
              <Label :for="id('amount')">Amount</Label>
              <Input :id="id('amount')" v-model="form.amount" type="number" inputmode="decimal" step="0.1" min="0" :class="INPUT" />
            </div>
            <div class="space-y-2">
              <Label :for="id('unit')">Unit</Label>
              <select :id="id('unit')" v-model="form.unit" :class="SELECT">
                <option v-for="o in MISC_UNITS" :key="o" :value="o">{{ tx(o) }}</option>
              </select>
            </div>
          </div>
          <div class="space-y-2">
            <Label :for="id('type')">Type</Label>
            <select :id="id('type')" v-model="form.type" :class="SELECT">
              <option value="">—</option>
              <option v-for="o in withCurrent(miscTypes, form.type)" :key="o" :value="o">{{ tx(o) }}</option>
            </select>
          </div>
          <div class="space-y-2">
            <Label :for="id('use')">{{ tx('Use##when') }}</Label>
            <select :id="id('use')" v-model="form.use" :class="SELECT">
              <option value="">—</option>
              <option v-for="o in withCurrent(miscUses, form.use)" :key="o" :value="o">{{ tx(o) }}</option>
            </select>
          </div>
          <div class="space-y-2">
            <Label :for="id('time')">Time (min)</Label>
            <Input :id="id('time')" v-model="form.time" type="number" inputmode="decimal" step="1" min="0" :class="INPUT" />
          </div>
        </template>

        <p
          v-if="error"
          class="sm:col-span-2 text-sm text-destructive"
          role="alert"
          data-testid="ingredient-error"
        >
          {{ error }}
        </p>

        <!-- Lets Enter in a box submit, as in any form. -->
        <button type="submit" class="hidden" tabindex="-1" aria-hidden="true" />
      </form>

      <DialogFooter class="flex-col-reverse gap-2 sm:flex-row">
        <Button variant="outline" class="min-h-11 w-full sm:w-auto" :disabled="saving" @click="open = false">
          Cancel
        </Button>
        <Button class="min-h-11 w-full sm:w-auto" :disabled="saving" data-testid="ingredient-save" @click="emit('save')">
          {{ saving ? 'Saving…' : editing ? 'Save' : 'Add' }}
        </Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>
