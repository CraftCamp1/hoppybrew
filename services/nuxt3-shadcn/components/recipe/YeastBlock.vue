<template>
  <div class="bg-card rounded-lg border border-border p-6 shadow-sm">
    <div class="flex items-center justify-between mb-4">
      <div class="flex items-center gap-3">
        <div class="w-10 h-10 rounded-lg bg-purple-100 dark:bg-purple-900/30 flex items-center justify-center">
          <Icon name="lucide:circle-dot" class="w-5 h-5 text-purple-600 dark:text-purple-400" />
        </div>
        <div>
          <h3 class="text-lg font-semibold text-card-foreground">Yeast</h3>
          <span class="text-sm text-muted-foreground">
            {{ yeasts.length }} strain{{ yeasts.length !== 1 ? 's' : '' }}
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
            title="Not linked to an inventory item" data-testid="unlinked-badge-yeast">
            <Icon name="lucide:unlink" class="w-3 h-3 mr-1" />
            {{ unlinkedCount }} unlinked
          </Badge>
        </div>
        <YeastPitchCalculator :initial-batch-size="batchSize" :initial-o-g="og" :yeast-name="yeasts[0]?.name" />
        <Button
          v-if="editable" variant="outline" size="sm" class="min-h-10"
          data-testid="ingredient-add-yeast" @click="emit('add')">
          <Icon name="lucide:plus" class="w-4 h-4 mr-1" />
          Add yeast
        </Button>
      </div>
    </div>

    <div class="space-y-2">
      <p v-if="!yeasts.length" class="text-sm text-muted-foreground py-2">
        No yeast yet.
      </p>
      <div v-for="(yeast, index) in yeasts" :key="yeast.id || index"
        class="group relative flex items-stretch rounded-lg border transition-colors" :class="[
          getLinkedItem(yeast)
            ? 'border-green-200 dark:border-green-800 bg-green-50/50 dark:bg-green-900/10'
            : 'border-border bg-muted/30 hover:bg-muted/50'
        ]">
        <!-- Type indicator -->
        <div class="w-2 rounded-l-lg flex-shrink-0" :style="{ backgroundColor: getYeastTypeColor(yeast.type) }" />

        <div class="flex-1 p-3 flex items-center gap-3">
          <!-- Main info -->
          <div class="flex-1 min-w-0">
            <div class="flex items-center gap-2 flex-wrap">
              <span class="font-medium text-card-foreground">
                {{ yeast.name || 'Unnamed Yeast' }}
              </span>
              <Badge v-if="yeast.type" variant="secondary" class="text-xs bg-purple-100 text-purple-800 dark:bg-purple-900/40 dark:text-purple-300">
                {{ yeast.type }}
              </Badge>
              <Badge v-if="yeast.form" variant="secondary" class="text-xs bg-indigo-100 text-indigo-800 dark:bg-indigo-900/40 dark:text-indigo-300">
                {{ yeast.form }}
              </Badge>
            </div>

            <!-- Linked inventory item info -->
            <div v-if="getLinkedItem(yeast)" class="mt-1 flex items-center gap-2 text-xs">
              <Icon name="lucide:link" class="w-3 h-3 text-green-600" />
              <NuxtLink
                :to="`/inventory/manage?category=yeast&search=${encodeURIComponent(getLinkedItem(yeast)?.name || '')}`"
                class="text-green-600 hover:underline font-medium">
                {{ getLinkedItem(yeast)?.name }}
              </NuxtLink>
              <span
                v-if="getLinkedItem(yeast)?.current_stock !== undefined && getLinkedItem(yeast)?.current_stock !== null"
                class="text-muted-foreground"
              >
                • {{ getLinkedItem(yeast)?.current_stock }} {{ getLinkedItem(yeast)?.current_stock_unit || getLinkedItem(yeast)?.default_unit || '' }}
              </span>
            </div>

            <!-- Recipe yeast details -->
            <div class="mt-1 flex items-center gap-3 text-sm text-muted-foreground flex-wrap">
              <span v-if="yeast.laboratory" class="flex items-center gap-1">
                <Icon name="lucide:building" class="w-3 h-3" />
                {{ yeast.laboratory }}
              </span>
              <span v-if="yeast.product_id" class="flex items-center gap-1">
                <Icon name="lucide:hash" class="w-3 h-3" />
                {{ yeast.product_id }}
              </span>
              <span v-if="yeast.attenuation" class="flex items-center gap-1">
                <Icon name="lucide:percent" class="w-3 h-3" />
                {{ yeast.attenuation }}% att.
              </span>
            </div>

            <!-- Temperature range -->
            <div v-if="yeast.min_temperature || yeast.max_temperature"
              class="mt-1 flex items-center gap-1 text-sm text-muted-foreground">
              <Icon name="lucide:thermometer" class="w-3 h-3" />
              <span v-if="yeast.min_temperature && yeast.max_temperature">
                {{ yeast.min_temperature }}°C - {{ yeast.max_temperature }}°C
              </span>
              <span v-else-if="yeast.min_temperature">Min {{ yeast.min_temperature }}°C</span>
              <span v-else-if="yeast.max_temperature">Max {{ yeast.max_temperature }}°C</span>
            </div>
          </div>

          <!-- Amount -->
          <div class="text-right flex-shrink-0">
            <div class="font-semibold text-card-foreground">
              {{ formatAmount(yeast.amount, yeast.display_amount, yeast.amount_is_weight) }}
            </div>
            <div v-if="yeast.add_to_secondary" class="text-xs text-orange-600">
              Secondary
            </div>
          </div>

          <!-- Link button -->
          <Button v-if="showLinkingControls" variant="ghost" size="icon"
            class="flex-shrink-0 opacity-0 group-hover:opacity-100 pointer-coarse:opacity-100 transition-opacity"
            :class="getLinkedItem(yeast) ? 'text-green-600' : 'text-muted-foreground'" @click="openLinkDialog(yeast)">
            <Icon :name="getLinkedItem(yeast) ? 'lucide:link' : 'lucide:link-2'" class="w-4 h-4" />
          </Button>
          <RecipeIngredientRowActions
            v-if="editable" :name="yeast.name" :test-id="`yeast-${yeast.id}`"
            @edit="emit('edit', yeast)" @remove="emit('remove', yeast)" />
        </div>
      </div>
    </div>

    <!-- Yeast Details -->
    <div v-if="yeastsWithDetails.length > 0" class="mt-4 pt-4 border-t border-border space-y-2">
      <div v-for="yeast in yeastsWithDetails" :key="yeast.name" class="text-sm">
        <div v-if="yeast.flocculation" class="flex justify-between">
          <span class="text-muted-foreground">Flocculation:</span>
          <span class="font-medium text-card-foreground">{{ yeast.flocculation }}</span>
        </div>
        <div v-if="yeast.max_reuse" class="flex justify-between">
          <span class="text-muted-foreground">Max Reuse:</span>
          <span class="font-medium text-card-foreground">{{ plural(Number(yeast.max_reuse), 'time') }}</span>
        </div>
      </div>
    </div>

    <!-- Link dialog -->
    <IngredientLinkDialog v-model:open="linkDialogOpen" ingredient-type="yeast" :recipe-name="selectedYeast?.name || ''"
      :current-link-id="selectedYeast?.stock_item_id ?? null" @link="handleLink" @unlink="handleUnlink"
      @create-new="handleCreateNew" />
  </div>
</template>

<script setup lang="ts">
import { plural } from '~/lib/plural'
	import YeastPitchCalculator from './YeastPitchCalculator.vue'

import type { RecipeYeast as Yeast } from '~/types/recipe'
import type { LinkedStockItem } from '~/types/inventory'

interface Props {
  yeasts: Yeast[]
  batchSize?: number
  og?: number
  showLinkingControls?: boolean
  linkedItems?: Map<number, LinkedStockItem>
  /** Is there any stock item to link to? Without one, no "unlinked" count. */
  hasStock?: boolean
  /** Add, edit and remove controls: a writer editing the recipe. */
  editable?: boolean
}

const props = withDefaults(defineProps<Props>(), {
  batchSize: 20,
  og: 1.050,
  showLinkingControls: false,
  editable: false,
  hasStock: true,
  linkedItems: () => new Map()
})

const emit = defineEmits<{
  (e: 'link', yeastId: number, stockItemId: number): void
  (e: 'unlink', yeastId: number): void
  (e: 'create-new', yeast: Yeast): void
  (e: 'add'): void
  (e: 'edit', row: Yeast): void
  (e: 'remove', row: Yeast): void
}>()

// Link dialog state
const linkDialogOpen = ref(false)
const selectedYeast = ref<Yeast | null>(null)

// Filter yeasts that have additional details to show
const yeastsWithDetails = computed(() => {
  return props.yeasts.filter((yeast) => yeast.flocculation || yeast.max_reuse)
})

// Count linked/unlinked items
const linkedCount = computed(() => {
  return props.yeasts.filter(y => y.stock_item_id || props.linkedItems.has(y.id || 0)).length
})

const unlinkedCount = computed(() => {
  return props.yeasts.length - linkedCount.value
})

// Get linked inventory item for a yeast (keyed by recipe ingredient id)
const getLinkedItem = (yeast: Yeast | null): LinkedStockItem | undefined => {
  if (!yeast) return undefined

  if (yeast.id && props.linkedItems.has(yeast.id)) {
    return props.linkedItems.get(yeast.id)
  }

  return undefined
}

// Get color based on yeast type
const getYeastTypeColor = (type?: string): string => {
  if (!type) return '#E5E7EB'
  const lowerType = type.toLowerCase()
  if (lowerType.includes('ale')) return '#8B5CF6' // Purple
  if (lowerType.includes('lager')) return '#3B82F6' // Blue
  if (lowerType.includes('wheat')) return '#F59E0B' // Amber
  if (lowerType.includes('wine')) return '#EF4444' // Red
  if (lowerType.includes('champagne')) return '#F472B6' // Pink
  if (lowerType.includes('brett') || lowerType.includes('wild')) return '#10B981' // Green
  return '#A78BFA' // Default purple
}

// Format amount display
// A whole number of something that is not a weight is packs: what the recipe
// ingredient editor writes for "pkg", and what Brewfather stores. Anything
// else reads as before.
const formatAmount = (amount?: number, displayAmount?: string, isWeight?: boolean | null) => {
  if (displayAmount) return displayAmount
  if (amount && isWeight === false && Number.isInteger(amount)) return `${amount} pkg`
  if (amount) return `${amount.toFixed(2)} g`
  return '1 pkg'
}

// Open link dialog
const openLinkDialog = (yeast: Yeast) => {
  selectedYeast.value = yeast
  linkDialogOpen.value = true
}

// Handle link
const handleLink = (stockItemId: number) => {
  if (selectedYeast.value?.id) {
    emit('link', selectedYeast.value.id, stockItemId)
  }
}

// Handle unlink
const handleUnlink = () => {
  if (selectedYeast.value?.id) {
    emit('unlink', selectedYeast.value.id)
  }
}

// Handle create new
const handleCreateNew = () => {
  if (selectedYeast.value) {
    emit('create-new', selectedYeast.value)
  }
}
</script>
