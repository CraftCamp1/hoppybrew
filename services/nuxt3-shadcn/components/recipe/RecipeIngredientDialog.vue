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
  HOP_FORMS,
  HOP_USES,
  INGREDIENT_NOUN,
  MISC_TYPES,
  MISC_UNITS,
  MISC_USES,
  YEAST_FORMS,
  YEAST_TYPES,
  YEAST_UNITS,
  withCurrent,
  type IngredientForm,
  type IngredientKind,
  type LibraryEntry,
} from '@/composables/recipeIngredientEditor'
import type { ColorUnit } from '@/composables/userPreferences/options'

const props = defineProps<{
  kind: IngredientKind
  /** Editing a stored row (Save) rather than adding one (Add). */
  editing: boolean
  library: LibraryEntry[]
  colourUnit: ColorUnit
  error: string
  saving: boolean
}>()

const open = defineModel<boolean>('open', { default: false })
const form = defineModel<IngredientForm>('form', { required: true })

const emit = defineEmits<{
  save: []
  'name-change': [name: string]
}>()

const noun = computed(() => INGREDIENT_NOUN[props.kind])
const title = computed(() => `${props.editing ? 'Edit' : 'Add'} ${noun.value}`)
const listId = computed(() => `ingredient-library-${props.kind}`)
const colourLabel = computed(() => `Colour (${props.colourUnit.toUpperCase()})`)
const hopTimeLabel = computed(() =>
  form.value.use === 'Dry Hop' ? 'Time (days)' : 'Time (min)'
)

const INPUT = 'h-11 text-base sm:text-sm'
const SELECT =
  'flex h-11 w-full rounded-md border border-input bg-background px-3 py-2 text-base sm:text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring'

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

        <!-- Fermentable -->
        <template v-if="kind === 'fermentable'">
          <div class="space-y-2">
            <Label :for="id('amount')">Amount (kg)</Label>
            <Input :id="id('amount')" v-model="form.amount" type="number" inputmode="decimal" step="0.001" min="0" :class="INPUT" />
          </div>
          <div class="space-y-2">
            <Label :for="id('type')">Type</Label>
            <select :id="id('type')" v-model="form.type" :class="SELECT">
              <option value="">—</option>
              <option v-for="o in withCurrent(FERMENTABLE_TYPES, form.type)" :key="o" :value="o">{{ o }}</option>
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
            <Label :for="id('use')">Use</Label>
            <select :id="id('use')" v-model="form.use" :class="SELECT">
              <option v-for="o in withCurrent(HOP_USES, form.use)" :key="o" :value="o">{{ o }}</option>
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
              <option v-for="o in withCurrent(HOP_FORMS, form.form)" :key="o" :value="o">{{ o }}</option>
            </select>
          </div>
        </template>

        <!-- Yeast -->
        <template v-if="kind === 'yeast'">
          <div class="space-y-2">
            <Label :for="id('type')">Type</Label>
            <select :id="id('type')" v-model="form.type" :class="SELECT">
              <option value="">—</option>
              <option v-for="o in withCurrent(YEAST_TYPES, form.type)" :key="o" :value="o">{{ o }}</option>
            </select>
          </div>
          <div class="space-y-2">
            <Label :for="id('form')">Form</Label>
            <select :id="id('form')" v-model="form.form" :class="SELECT">
              <option value="">—</option>
              <option v-for="o in withCurrent(YEAST_FORMS, form.form)" :key="o" :value="o">{{ o }}</option>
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
                <option v-for="o in YEAST_UNITS" :key="o" :value="o">{{ o }}</option>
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
                <option v-for="o in MISC_UNITS" :key="o" :value="o">{{ o }}</option>
              </select>
            </div>
          </div>
          <div class="space-y-2">
            <Label :for="id('type')">Type</Label>
            <select :id="id('type')" v-model="form.type" :class="SELECT">
              <option value="">—</option>
              <option v-for="o in withCurrent(MISC_TYPES, form.type)" :key="o" :value="o">{{ o }}</option>
            </select>
          </div>
          <div class="space-y-2">
            <Label :for="id('use')">Use</Label>
            <select :id="id('use')" v-model="form.use" :class="SELECT">
              <option value="">—</option>
              <option v-for="o in withCurrent(MISC_USES, form.use)" :key="o" :value="o">{{ o }}</option>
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
