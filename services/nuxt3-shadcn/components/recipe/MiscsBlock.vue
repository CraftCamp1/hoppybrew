<template>
  <div class="bg-card rounded-lg border border-border p-6 shadow-sm">
    <div class="flex items-center justify-between mb-4">
      <div class="flex items-center gap-3">
        <div class="w-10 h-10 rounded-lg bg-teal-100 dark:bg-teal-900/30 flex items-center justify-center">
          <Icon name="lucide:flask-conical" class="w-5 h-5 text-teal-600 dark:text-teal-400" />
        </div>
        <div>
          <h3 class="text-lg font-semibold text-card-foreground">{{ title }}</h3>
          <span class="text-sm text-muted-foreground">
            {{ miscs.length }} item{{ miscs.length !== 1 ? 's' : '' }}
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
            title="Not linked to an inventory item" data-testid="unlinked-badge-miscs">
            <Icon name="lucide:unlink" class="w-3 h-3 mr-1" />
            {{ unlinkedCount }} unlinked
          </Badge>
        </div>
        <Button
          v-if="editable" variant="outline" size="sm" class="min-h-10"
          data-testid="ingredient-add-misc" @click="emit('add')">
          <Icon name="lucide:plus" class="w-4 h-4 mr-1" />
          {{ addLabel }}
        </Button>
      </div>
    </div>

    <div class="space-y-2">
      <p v-if="!miscs.length" class="text-sm text-muted-foreground py-2">
        No miscs yet.
      </p>
      <div v-for="(misc, index) in sortedMiscs" :key="misc.id || index"
        class="group relative flex items-stretch rounded-lg border transition-colors" :class="[
          getLinkedItem(misc)
            ? 'border-green-200 dark:border-green-800 bg-green-50/50 dark:bg-green-900/10'
            : 'border-border bg-muted/30 hover:bg-muted/50'
        ]">
        <!-- Type indicator -->
        <div class="w-2 rounded-l-lg flex-shrink-0" :style="{ backgroundColor: getMiscTypeColor(misc.type) }" />

        <div class="flex-1 p-3 flex items-center gap-3">
          <!-- Main info -->
          <div class="flex-1 min-w-0">
            <div class="flex items-center gap-2 flex-wrap">
              <span class="font-medium text-card-foreground">
                {{ misc.name || 'Unnamed Addition' }}
              </span>
              <Badge v-if="misc.type" variant="secondary" class="text-xs bg-yellow-100 text-yellow-800 dark:bg-yellow-900/40 dark:text-yellow-300">
                {{ misc.type }}
              </Badge>
            </div>

            <!-- Linked inventory item info -->
            <div v-if="getLinkedItem(misc)" class="mt-1 flex items-center gap-2 text-xs">
              <Icon name="lucide:link" class="w-3 h-3 text-green-600" />
              <NuxtLink
                :to="`/inventory/manage?category=misc&search=${encodeURIComponent(getLinkedItem(misc)?.name || '')}`"
                class="text-green-600 hover:underline font-medium">
                {{ getLinkedItem(misc)?.name }}
              </NuxtLink>
              <span
                v-if="getLinkedItem(misc)?.current_stock !== undefined && getLinkedItem(misc)?.current_stock !== null"
                class="text-muted-foreground"
              >
                • {{ getLinkedItem(misc)?.current_stock }} {{ getLinkedItem(misc)?.current_stock_unit || getLinkedItem(misc)?.default_unit || '' }}
              </span>
            </div>

            <!-- Recipe misc details -->
            <div class="mt-1 flex items-center gap-3 text-sm text-muted-foreground flex-wrap">
              <span v-if="misc.use" class="flex items-center gap-1 font-medium">
                <Icon name="lucide:clock" class="w-3 h-3" />
                {{ misc.use }}
              </span>
              <span v-if="misc.time != null" class="flex items-center gap-1">
                {{ formatTime(misc.time, misc.display_time) }}
              </span>
              <span v-if="misc.amount_is_weight === false" class="flex items-center gap-1 text-xs">
                <Icon name="lucide:droplet" class="w-3 h-3" />
                Volume
              </span>
              <span v-else-if="misc.amount_is_weight === true" class="flex items-center gap-1 text-xs">
                <Icon name="lucide:scale" class="w-3 h-3" />
                Weight
              </span>
            </div>

            <!-- Use for description -->
            <div v-if="misc.use_for" class="mt-1 text-xs text-muted-foreground truncate">
              {{ misc.use_for }}
            </div>
          </div>

          <!-- Amount -->
          <div class="text-right flex-shrink-0">
            <div class="font-semibold text-card-foreground">
              {{ formatAmount(misc.amount, misc.display_amount, misc.amount_is_weight) }}
            </div>
          </div>

          <!-- Link button -->
          <Button v-if="showLinkingControls" variant="ghost" size="icon"
            class="flex-shrink-0 opacity-0 group-hover:opacity-100 pointer-coarse:opacity-100 transition-opacity"
            :class="getLinkedItem(misc) ? 'text-green-600' : 'text-muted-foreground'" @click="openLinkDialog(misc)">
            <Icon :name="getLinkedItem(misc) ? 'lucide:link' : 'lucide:link-2'" class="w-4 h-4" />
          </Button>
          <RecipeIngredientRowActions
            v-if="editable" :name="misc.name" :test-id="`misc-${misc.id}`"
            @edit="emit('edit', misc)" @remove="emit('remove', misc)" />
        </div>
      </div>
    </div>

    <!-- Notes for miscs with descriptions -->
    <div v-if="miscsWithNotes.length > 0" class="mt-4 pt-4 border-t border-border space-y-2">
      <div v-for="misc in miscsWithNotes" :key="misc.name" class="text-sm">
        <div class="font-medium text-card-foreground">{{ misc.name }}:</div>
        <div class="text-muted-foreground ml-2">
          {{ misc.notes || misc.use_for }}
        </div>
      </div>
    </div>

    <!-- Link dialog -->
    <IngredientLinkDialog v-model:open="linkDialogOpen" ingredient-type="misc" :recipe-name="selectedMisc?.name || ''"
      :current-link-id="selectedMisc?.stock_item_id ?? null" @link="handleLink" @unlink="handleUnlink"
      @create-new="handleCreateNew" />
  </div>
</template>

<script setup lang="ts">
import type { RecipeMisc as Misc } from '~/types/recipe'
import type { LinkedStockItem } from '~/types/inventory'

interface Props {
  miscs: Misc[]
  showLinkingControls?: boolean
  linkedItems?: Map<number, LinkedStockItem>
  /** Is there any stock item to link to? Without one, no "unlinked" count. */
  hasStock?: boolean
  /** Add, edit and remove controls: a writer editing the recipe. */
  editable?: boolean
  /** The block's heading and its add button; a cider calls these additives. */
  title?: string
  addLabel?: string
}

const props = withDefaults(defineProps<Props>(), {
  showLinkingControls: false,
  editable: false,
  hasStock: true,
  title: 'Miscellaneous',
  addLabel: 'Add misc',
  linkedItems: () => new Map()
})

const emit = defineEmits<{
  (e: 'link', miscId: number, stockItemId: number): void
  (e: 'unlink', miscId: number): void
  (e: 'create-new', misc: Misc): void
  (e: 'add'): void
  (e: 'edit', row: Misc): void
  (e: 'remove', row: Misc): void
}>()

// Link dialog state
const linkDialogOpen = ref(false)
const selectedMisc = ref<Misc | null>(null)

// Sort miscs by use and time
const sortedMiscs = computed(() => {
  return [...props.miscs].sort((a, b) => {
    const useOrder = {
      Boil: 1,
      Mash: 0,
      Fermentation: 2,
      Primary: 3,
      Secondary: 4,
    }
    const useA = useOrder[a.use as keyof typeof useOrder] ?? 5
    const useB = useOrder[b.use as keyof typeof useOrder] ?? 5

    if (useA !== useB) return useA - useB

    const timeA = a.time || 0
    const timeB = b.time || 0
    return timeB - timeA
  })
})

// Filter miscs that have notes or use descriptions
const miscsWithNotes = computed(() => {
  return props.miscs.filter((misc) => misc.notes || misc.use_for)
})

// Count linked/unlinked items
const linkedCount = computed(() => {
  return props.miscs.filter(m => m.stock_item_id || props.linkedItems.has(m.id || 0)).length
})

const unlinkedCount = computed(() => {
  return props.miscs.length - linkedCount.value
})

// Get linked inventory item for a misc (keyed by recipe ingredient id)
const getLinkedItem = (misc: Misc | null): LinkedStockItem | undefined => {
  if (!misc) return undefined

  if (misc.id && props.linkedItems.has(misc.id)) {
    return props.linkedItems.get(misc.id)
  }

  return undefined
}

// Get color based on misc type
const getMiscTypeColor = (type?: string): string => {
  if (!type) return '#E5E7EB'
  const lowerType = type.toLowerCase()
  if (lowerType.includes('spice')) return '#F97316' // Orange
  if (lowerType.includes('fining')) return '#06B6D4' // Cyan
  if (lowerType.includes('water')) return '#3B82F6' // Blue
  if (lowerType.includes('herb')) return '#22C55E' // Green
  if (lowerType.includes('flavor')) return '#EC4899' // Pink
  if (lowerType.includes('other')) return '#8B5CF6' // Purple
  return '#14B8A6' // Default teal
}

// Format amount display
const formatAmount = (
  amount?: number,
  displayAmount?: string,
  isWeight?: boolean
) => {
  if (displayAmount) return displayAmount
  if (amount) {
    const unit = isWeight ? 'g' : 'ml'
    return `${amount.toFixed(isWeight ? 1 : 0)} ${unit}`
  }
  return '1 item'
}

// Format time display
const formatTime = (time?: number, displayTime?: string) => {
  if (displayTime) return displayTime
  if (time !== undefined && time !== null) {
    if (time === 0) return 'Flameout'
    return `${time} min`
  }
  return ''
}

// Open link dialog
const openLinkDialog = (misc: Misc) => {
  selectedMisc.value = misc
  linkDialogOpen.value = true
}

// Handle link
const handleLink = (stockItemId: number) => {
  if (selectedMisc.value?.id) {
    emit('link', selectedMisc.value.id, stockItemId)
  }
}

// Handle unlink
const handleUnlink = () => {
  if (selectedMisc.value?.id) {
    emit('unlink', selectedMisc.value.id)
  }
}

// Handle create new
const handleCreateNew = () => {
  if (selectedMisc.value) {
    emit('create-new', selectedMisc.value)
  }
}
</script>
