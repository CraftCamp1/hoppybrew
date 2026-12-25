<script setup lang="ts">
/**
 * The Miscellaneous card of the planning phase: the non-water misc additions
 * with stock and shopping-list status, and the form that adds a forgotten
 * misc to this batch.
 *
 * Extracted from BatchPlanningPhase.vue (#66). The rows (with their `_idx`
 * into the parent's misc list) come in as a prop and the shopping-list and
 * pairing actions go out as events. The add-a-misc form was used by this
 * card only, so it moved here whole: it loads the ingredient library when it
 * opens, POSTs the misc and emits `refetch`, as before; a refusal is toasted.
 *
 * The form's option lists, its defaults and the card's title are the batch's
 * beverage type's (`ingredients.batchMisc` in lib/beverageTypes.ts): a beer's
 * are what this file used to hold itself, a cider's are its additives.
 */
import { computed, ref, watch } from 'vue'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import { Input } from '@/components/ui/input'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { failureReason, type MiscPlanningRow } from '@/composables/useBatchIngredientRows'
import { onRefused } from '@/composables/useApi'
import { useInventory } from '@/composables/useInventory'
import { useToast } from '@/composables/useToast'
import { batchMiscTypeFor, batchMiscUseFor, beverageTypeDefinition } from '@/lib/beverageTypes'
import { tx } from '@/lib/translate'

const props = defineProps<{
  batchId?: number | string | null
  /** The non-water-agent miscs, each with its index in the full misc list. */
  miscs: (MiscPlanningRow & { _idx: number })[]
  /** A viewer: the miscs are shown, with nothing to add, link or order (#628). */
  readOnly?: boolean
  /** The batch's `beverage_type`; none is a beer. */
  beverageType?: string | null
}>()

const emit = defineEmits<{
  pair: [name: string, type: string, currentProductId: number | undefined]
  order: [idx: number]
  'remove-order': [idx: number]
  refetch: []
}>()

const { listLibraryMiscs, addBatchMisc } = useInventory()
const toast = useToast()

// ── Add a misc to THIS batch (planning correction, e.g. forgotten Campden /
// yeast nutrient). POSTs a batch-linked inventory misc, then asks the parent to
// refetch so it flows into brew day too. Types here are non-"Water Agent" so the
// new item always shows in this card. #66
const options = computed(() => beverageTypeDefinition(props.beverageType).ingredients.batchMisc)
const showAddMisc = ref(false)
const savingMisc = ref(false)
const newMiscName = ref('')
const newMiscType = ref(options.value.defaultType)
const newMiscUse = ref(options.value.defaultUse)
const newMiscAmount = ref('')
const newMiscTime = ref('')

// Pick the misc from the ingredient library ("inventory") rather than typing it.
/** The fields this form reads from a `GET /api/library/miscs` entry. */
type LibraryMiscOption = {
  id: number
  name: string
  type?: string | null
  use?: string | null
  amount_typical?: number | null
}
const libraryMiscs = ref<LibraryMiscOption[]>([])
const libraryMiscsLoaded = ref(false)
const selectedLibraryMiscId = ref('')
async function loadLibraryMiscs() {
  if (libraryMiscsLoaded.value) return
  try {
    // A refused list counts as loaded-and-empty; no answer at all retries.
    libraryMiscs.value = await listLibraryMiscs<LibraryMiscOption>().catch(onRefused(() => []))
    libraryMiscsLoaded.value = true
  } catch {
    libraryMiscs.value = []
  }
}
// Library "type" vocab (spice/fining/water agent/…) → the curated options above.
// For a beer "water agent" maps to "Water Treatment" so the addition still
// shows in this card (regular miscs hide Water Agents, which live in the water
// section); an unknown word becomes the form's default.
const mapLibraryMiscType = (t?: string | null) => batchMiscTypeFor(props.beverageType, t)
const mapLibraryMiscUse = (u?: string | null) => batchMiscUseFor(props.beverageType, u)
function onSelectLibraryMisc(id: string) {
  selectedLibraryMiscId.value = id
  const m = libraryMiscs.value.find((x) => String(x.id) === String(id))
  if (!m) return
  newMiscName.value = m.name || ''
  newMiscType.value = mapLibraryMiscType(m.type)
  newMiscUse.value = mapLibraryMiscUse(m.use)
  newMiscAmount.value = m.amount_typical != null ? String(m.amount_typical) : ''
}
watch(showAddMisc, (open) => { if (open) loadLibraryMiscs() })

function resetNewMisc() {
  selectedLibraryMiscId.value = ''
  newMiscName.value = ''
  newMiscType.value = options.value.defaultType
  newMiscUse.value = options.value.defaultUse
  newMiscAmount.value = ''
  newMiscTime.value = ''
}
// A refused or failed add keeps the form open with what was typed, and the
// toast says why (#667): it used to say nothing, and log a network failure to
// the console only.
async function addMisc() {
  const name = newMiscName.value.trim()
  if (!name || !props.batchId || savingMisc.value) return
  savingMisc.value = true
  try {
    await addBatchMisc({
      name,
      type: newMiscType.value,
      use: newMiscUse.value,
      amount: newMiscAmount.value === '' ? null : Number(newMiscAmount.value),
      time: newMiscTime.value === '' ? null : Number(newMiscTime.value),
      batch_id: props.batchId,
    })
  } catch (error) {
    toast.error(tx('{0} was not added to the batch{1}', [name, failureReason(error)]))
    return
  } finally {
    savingMisc.value = false
  }
  resetNewMisc()
  showAddMisc.value = false
  emit('refetch')
}
</script>

<template>
  <Card>
    <CardHeader class="pb-3">
      <div class="flex items-center justify-between gap-2">
        <CardTitle class="flex items-center gap-2 text-base">
          <Icon name="mdi:flask" class="h-5 w-5 text-extra" />
          {{ options.title }}
        </CardTitle>
        <Button v-if="!readOnly" variant="ghost" size="sm" class="h-7 gap-1 text-xs" @click="showAddMisc = !showAddMisc">
          <Icon :name="showAddMisc ? 'mdi:close' : 'mdi:plus'" class="h-4 w-4" />
          {{ showAddMisc ? 'Cancel' : 'Add' }}
        </Button>
      </div>
    </CardHeader>
    <CardContent>
      <!-- Add a forgotten misc (Campden, yeast nutrient, …) to this batch -->
      <div v-if="showAddMisc && !readOnly" class="mb-3 space-y-2 rounded-md border bg-muted/30 p-3">
        <!-- Pick from the ingredient library; type/use/amount pre-fill and stay editable -->
        <Select :model-value="selectedLibraryMiscId" @update:modelValue="(v) => onSelectLibraryMisc(String(v))">
          <SelectTrigger class="h-8 text-sm">
            <SelectValue placeholder="Select a misc from your inventory…" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem v-for="m in libraryMiscs" :key="m.id" :value="String(m.id)">
              {{ m.name }}<span v-if="m.type" class="text-muted-foreground"> · {{ tx(m.type || '') }}</span>
            </SelectItem>
            <p v-if="libraryMiscsLoaded && !libraryMiscs.length" class="px-2 py-1.5 text-xs text-muted-foreground">
              No miscs in your library yet — add some under Inventory.
            </p>
          </SelectContent>
        </Select>
        <div class="grid grid-cols-2 gap-2 sm:grid-cols-4">
          <Select v-model="newMiscType">
            <SelectTrigger class="h-8 text-xs"><SelectValue placeholder="Type" /></SelectTrigger>
            <SelectContent>
              <SelectItem v-for="t in options.types" :key="t" :value="t">{{ t }}</SelectItem>
            </SelectContent>
          </Select>
          <Select v-model="newMiscUse">
            <SelectTrigger class="h-8 text-xs"><SelectValue placeholder="Use" /></SelectTrigger>
            <SelectContent>
              <SelectItem v-for="u in options.uses" :key="u" :value="u">{{ u }}</SelectItem>
            </SelectContent>
          </Select>
          <Input v-model="newMiscAmount" type="number" inputmode="decimal" placeholder="Amount (g)" class="h-8 text-xs" @keyup.enter="addMisc" />
          <Input v-model="newMiscTime" type="number" inputmode="numeric" placeholder="Time (min)" class="h-8 text-xs" @keyup.enter="addMisc" />
        </div>
        <div class="flex justify-end">
          <Button size="sm" class="h-7 text-xs" :disabled="!newMiscName.trim() || savingMisc" @click="addMisc">
            <Icon name="mdi:plus" class="mr-1 h-3.5 w-3.5" />
            {{ savingMisc ? 'Adding…' : 'Add to batch' }}
          </Button>
        </div>
      </div>

      <div class="space-y-2">
        <div
          v-for="misc in miscs"
          :key="misc._idx"
          class="flex items-center justify-between py-2 border-b last:border-0"
        >
          <div>
            <button
              :disabled="readOnly"
              class="font-medium text-sm enabled:hover:underline text-left flex items-center gap-1 pointer-coarse:min-h-10 pointer-coarse:min-w-10"
              :title="misc.supplierProductId ? `Linked to product #${misc.supplierProductId} · click to change` : `Click to link a supplier product`"
              @click="emit('pair', misc.name, 'misc', misc.supplierProductId)"
            >
              {{ misc.name }}
              <Icon v-if="misc.supplierProductId" name="lucide:link" class="h-3 w-3 text-good flex-shrink-0" />
              <Icon v-else name="lucide:link-2-off" class="h-3 w-3 text-muted-foreground/50 flex-shrink-0" />
            </button>
            <p class="text-xs text-muted-foreground">{{ tx(misc.type || '') }}</p>
          </div>
          <div class="flex items-center gap-3">
            <div class="text-right">
              <p class="text-sm font-medium">{{ misc.amount }}{{ misc.unit }}</p>
              <div class="flex items-center justify-end gap-2 mt-1">
                <Badge variant="outline" class="text-xs">
                  {{ tx(misc.use || '') }} {{ misc.time ? `@ ${misc.time}min` : '' }}
                </Badge>
                <Badge
                  v-if="misc.stockAmount >= misc.amount"
                  variant="default"
                  class="text-xs bg-good text-good-foreground"
                >
                  <Icon name="mdi:check" class="h-3 w-3" />
                </Badge>
                <Badge
                  v-else-if="misc.onOrder"
                  variant="default"
                  class="text-xs bg-neutral text-neutral-foreground"
                >
                  <Icon name="mdi:truck-delivery" class="h-3 w-3 mr-1" />
                  Incoming
                </Badge>
                <Badge v-else variant="destructive" class="text-xs">
                  Need
                </Badge>
              </div>
            </div>
            <Button
              v-if="!readOnly && !misc.onOrder"
              variant="ghost"
              size="sm"
              class="h-7 w-7 p-0"
              @click="emit('order', misc._idx)"
              :title="tx('Add {0} to shopping list', [misc.name])"
            >
              <Icon name="mdi:cart-plus" class="h-4 w-4 text-muted-foreground hover:text-primary" />
            </Button>
            <Button
              v-else-if="!readOnly"
              variant="ghost"
              size="sm"
              class="h-7 w-7 p-0"
              @click="emit('remove-order', misc._idx)"
              :title="tx('Remove {0} from shopping list', [misc.name])"
            >
              <Icon name="mdi:cart-remove" class="h-4 w-4 text-neutral hover:text-destructive" />
            </Button>
          </div>
        </div>
        <div v-if="miscs.length === 0" class="text-center text-sm text-muted-foreground py-4">
          {{ options.emptyText }}
        </div>
      </div>
    </CardContent>
  </Card>
</template>
