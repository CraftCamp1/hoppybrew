<template>
  <div class="bg-card rounded-lg border border-border p-6 shadow-sm">
    <div class="flex items-center justify-between mb-4">
      <div class="flex items-center gap-3">
        <div class="w-10 h-10 rounded-lg bg-amber-100 dark:bg-amber-900/30 flex items-center justify-center">
          <Icon :name="must ? 'mdi:food-apple' : 'lucide:wheat'" class="w-5 h-5 text-amber-600 dark:text-amber-400" />
        </div>
        <div>
          <h3 class="text-lg font-semibold text-card-foreground">{{ title }}</h3>
          <span class="text-sm text-muted-foreground">
            {{ fermentables.length }} item{{ fermentables.length !== 1 ? 's' : '' }}
          </span>
        </div>
      </div>
      <div class="flex items-center gap-2 flex-wrap justify-end">
        <div v-if="showLinkingControls" class="flex items-center gap-2">
          <Badge v-if="linkedCount > 0" variant="outline" class="text-green-600 border-green-300">
            <Icon name="lucide:link" class="w-3 h-3 mr-1" />
            {{ linkedCount }} linked
          </Badge>
          <!-- "Unlinked" only when there is stock to link to: on an install
               without stock items it pointed at nothing. -->
          <Badge
            v-if="hasStock && unlinkedCount > 0" variant="outline" class="text-amber-600 border-amber-300"
            title="Not linked to an inventory item" data-testid="unlinked-badge-fermentables">
            <Icon name="lucide:unlink" class="w-3 h-3 mr-1" />
            {{ unlinkedCount }} unlinked
          </Badge>
        </div>
        <Button
          v-if="editable" variant="outline" size="sm" class="min-h-10"
          data-testid="ingredient-add-fermentable" @click="emit('add')">
          <Icon name="lucide:plus" class="w-4 h-4 mr-1" />
          {{ must ? 'Add juice or sugar' : 'Add fermentable' }}
        </Button>
      </div>
    </div>

    <div class="space-y-2">
      <p v-if="!fermentables.length" class="text-sm text-muted-foreground py-2">
        {{ must ? 'No juice or sugar yet.' : 'No fermentables yet.' }}
      </p>
      <div
        v-for="(fermentable, index) in fermentables" :key="fermentable.id || index"
        class="group relative flex items-stretch rounded-lg border transition-colors" :class="[
          getLinkedItem(fermentable)
            ? 'border-green-200 dark:border-green-800 bg-green-50/50 dark:bg-green-900/10'
            : 'border-border bg-muted/30 hover:bg-muted/50'
        ]">
        <!-- Color indicator -->
        <div class="w-2 rounded-l-lg flex-shrink-0" :style="{ backgroundColor: getEbcColor(must ? null : maltEbc(fermentable.color)) }" />

        <div class="flex-1 p-3 flex items-center gap-3">
          <!-- Main info -->
          <div class="flex-1 min-w-0">
            <div class="flex items-center gap-2 flex-wrap">
              <span class="font-medium text-card-foreground">
                {{ fermentable.name || 'Unnamed Fermentable' }}
              </span>
              <Badge v-if="fermentable.type" variant="secondary" class="text-xs">
                {{ fermentable.type }}
              </Badge>
              <!-- A must (cider): what the juice's label says, and a
                   sweetener the yeast leaves alone. -->
              <template v-if="must">
                <Badge v-if="fermentable.pasteurised" variant="outline" class="text-xs">pasteurised</Badge>
                <Badge
                  v-if="fermentable.has_preservatives" variant="outline"
                  class="text-xs border-amber-400 text-amber-700 dark:text-amber-300"
                  :title="PRESERVATIVE_WARNING" :data-testid="`preservatives-${fermentable.id}`">
                  <Icon name="lucide:alert-triangle" class="w-3 h-3 mr-1" />
                  preservatives
                </Badge>
                <Badge v-if="fermentable.not_fermentable" variant="outline" class="text-xs">not fermented</Badge>
              </template>
            </div>

            <!-- Linked inventory item info -->
            <div v-if="getLinkedItem(fermentable)" class="mt-1 flex items-center gap-2 text-xs">
              <Icon name="lucide:link" class="w-3 h-3 text-green-600" />
              <NuxtLink
                :to="`/inventory/manage?category=fermentable&search=${encodeURIComponent(getLinkedItem(fermentable)?.name || '')}`"
                class="text-green-600 hover:underline font-medium">
                {{ getLinkedItem(fermentable)?.name }}
              </NuxtLink>
              <span
                v-if="getLinkedItem(fermentable)?.current_stock !== undefined && getLinkedItem(fermentable)?.current_stock !== null"
                class="text-muted-foreground"
              >
                • {{ getLinkedItem(fermentable)?.current_stock }} {{ getLinkedItem(fermentable)?.current_stock_unit || getLinkedItem(fermentable)?.default_unit || '' }}
              </span>
            </div>

            <!-- Recipe ingredient details -->
            <div class="mt-1 flex items-center gap-3 text-sm text-muted-foreground flex-wrap">
              <span v-if="fermentable.origin" class="flex items-center gap-1">
                <Icon name="lucide:map-pin" class="w-3 h-3" />
                {{ fermentable.origin }}
              </span>
              <span v-if="must && isLitres(fermentable) && fermentable.potential" class="flex items-center gap-1">
                SG {{ fermentable.potential.toFixed(3) }}
              </span>
              <span v-if="fermentable.yield_" class="flex items-center gap-1">
                <Icon name="lucide:percent" class="w-3 h-3" />
                {{ fermentable.yield_ }}% {{ must ? 'sugar' : 'yield' }}
              </span>
              <span v-if="!must && fermentable.color" class="flex items-center gap-1">
                <Icon name="lucide:palette" class="w-3 h-3" />
                {{ Math.round(storedColourIn(fermentable.color, colourUnit) ?? 0) }} {{ colourUnitLabel(colourUnit) }}
              </span>
            </div>
          </div>

          <!-- Amount -->
          <div class="text-right flex-shrink-0">
            <div class="font-semibold text-card-foreground">
              {{ must ? mustAmount(fermentable) : formatAmount(fermentable.amount, fermentable.display_amount) }}
            </div>
            <div v-if="fermentable.percentage" class="text-sm text-muted-foreground">
              {{ fermentable.percentage.toFixed(1) }}%
            </div>
          </div>

          <!-- Link button -->
          <Button
            v-if="showLinkingControls" variant="ghost" size="icon"
            class="flex-shrink-0 opacity-0 group-hover:opacity-100 pointer-coarse:opacity-100 transition-opacity"
            :class="getLinkedItem(fermentable) ? 'text-green-600' : 'text-muted-foreground'"
            @click="openLinkDialog(fermentable)">
            <Icon :name="getLinkedItem(fermentable) ? 'lucide:link' : 'lucide:link-2'" class="w-4 h-4" />
          </Button>
          <RecipeIngredientRowActions
            v-if="editable" :name="fermentable.name" :test-id="`fermentable-${fermentable.id}`"
            @edit="emit('edit', fermentable)" @remove="emit('remove', fermentable)" />
        </div>
      </div>
    </div>

    <!-- Summary -->
    <div class="mt-4 pt-4 border-t border-border">
      <div v-if="must" class="flex justify-between text-sm" data-testid="must-totals">
        <span class="text-muted-foreground">Total:</span>
        <span class="font-medium text-card-foreground">
          {{ totals.litres.toFixed(1) }} L juice<template v-if="totals.kg > 0">, {{ totals.kg.toFixed(2) }} kg weighed</template>
        </span>
      </div>
      <div v-else class="flex justify-between text-sm">
        <span class="text-muted-foreground">Total Fermentables:</span>
        <span class="font-medium text-card-foreground">{{ totalAmount.toFixed(2) }} kg</span>
      </div>
    </div>

    <!-- Link dialog -->
    <IngredientLinkDialog
      v-model:open="linkDialogOpen" ingredient-type="fermentable"
      :recipe-name="selectedFermentable?.name || ''" :current-link-id="selectedFermentable?.stock_item_id ?? null"
      @link="handleLink" @unlink="handleUnlink" @create-new="handleCreateNew" />
  </div>
</template>

<script setup lang="ts">
import type { RecipeFermentable as Fermentable } from '~/types/recipe'
import type { LinkedStockItem } from '~/types/inventory'
// `color` is stored in SRM; it is swatched in EBC (#427) and shown in the
// brewer's EBC/SRM setting.
import { storedColourIn, storedColourToEbc as maltEbc } from '@/lib/colour'
import { colourUnitLabel, useColourUnit } from '@/composables/useColourUnit'
import { PRESERVATIVE_WARNING, isLitres, mustAmount, mustTotals } from '@/lib/must'

interface Props {
  fermentables: Fermentable[]
  /**
   * The rows are a must (a cider recipe): juice in litres with its gravity,
   * the rest by weight, and no malt colour (`lib/must.ts`).
   */
  must?: boolean
  /** The block's heading; "Fermentables" unless the page says otherwise. */
  title?: string
  showLinkingControls?: boolean
  linkedItems?: Map<number, LinkedStockItem>
  /** Is there any stock item to link to? Without one, no "unlinked" count. */
  hasStock?: boolean
  /** Add, edit and remove controls: a writer editing the recipe. */
  editable?: boolean
}

const props = withDefaults(defineProps<Props>(), {
  showLinkingControls: false,
  editable: false,
  hasStock: true,
  must: false,
  title: 'Fermentables',
  linkedItems: () => new Map()
})

const colourUnit = useColourUnit()
const totals = computed(() => mustTotals(props.fermentables))

const emit = defineEmits<{
  (e: 'link', fermentableId: number, stockItemId: number): void
  (e: 'unlink', fermentableId: number): void
  (e: 'create-new', fermentable: Fermentable): void
  (e: 'add'): void
  (e: 'edit', row: Fermentable): void
  (e: 'remove', row: Fermentable): void
}>()

// Link dialog state
const linkDialogOpen = ref(false)
const selectedFermentable = ref<Fermentable | null>(null)

// Calculate total amount
const totalAmount = computed(() => {
  return props.fermentables.reduce((total, fermentable) => {
    return total + (fermentable.amount || 0)
  }, 0)
})

// Count linked/unlinked items
const linkedCount = computed(() => {
  return props.fermentables.filter(f =>
    f.stock_item_id || props.linkedItems.has(f.id || 0)
  ).length
})

const unlinkedCount = computed(() => {
  return props.fermentables.length - linkedCount.value
})

// Get linked inventory item for a fermentable (keyed by recipe ingredient id)
const getLinkedItem = (fermentable: Fermentable | null): LinkedStockItem | undefined => {
  if (!fermentable) return undefined

  if (fermentable.id && props.linkedItems.has(fermentable.id)) {
    return props.linkedItems.get(fermentable.id)
  }

  return undefined
}

// Get EBC color
const getEbcColor = (ebc?: number | null): string => {
  if (!ebc) return '#E5E7EB'
  if (ebc <= 4) return '#F8DE7E'
  if (ebc <= 8) return '#F0C850'
  if (ebc <= 15) return '#E09E2C'
  if (ebc <= 25) return '#C67F21'
  if (ebc <= 40) return '#9B5D1E'
  if (ebc <= 60) return '#6E3D14'
  if (ebc <= 100) return '#4A2408'
  return '#1A0A02'
}

// Format amount display
const formatAmount = (amount?: number, displayAmount?: string) => {
  if (displayAmount) return displayAmount
  if (amount) return `${amount.toFixed(2)} kg`
  return '0 kg'
}

// Open link dialog
const openLinkDialog = (fermentable: Fermentable) => {
  selectedFermentable.value = fermentable
  linkDialogOpen.value = true
}

// Handle link
const handleLink = (stockItemId: number) => {
  if (selectedFermentable.value?.id) {
    emit('link', selectedFermentable.value.id, stockItemId)
  }
}

// Handle unlink
const handleUnlink = () => {
  if (selectedFermentable.value?.id) {
    emit('unlink', selectedFermentable.value.id)
  }
}

// Handle create new
const handleCreateNew = () => {
  if (selectedFermentable.value) {
    emit('create-new', selectedFermentable.value)
  }
}
</script>
