<template>
  <div class="bg-card rounded-lg border border-border p-6 shadow-sm">
    <div class="flex items-center justify-between mb-4">
      <div class="flex items-center gap-3">
        <div class="w-10 h-10 rounded-lg bg-green-100 dark:bg-green-900/30 flex items-center justify-center">
          <Icon name="lucide:hop" class="w-5 h-5 text-green-600 dark:text-green-400" />
        </div>
        <div>
          <h3 class="text-lg font-semibold text-card-foreground">Hops</h3>
          <span class="text-sm text-muted-foreground">
            {{ hops.length }} addition{{ hops.length !== 1 ? 's' : '' }}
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
            title="Not linked to an inventory item" data-testid="unlinked-badge-hops">
            <Icon name="lucide:unlink" class="w-3 h-3 mr-1" />
            {{ unlinkedCount }} unlinked
          </Badge>
        </div>
        <Button
          v-if="editable" variant="outline" size="sm" class="min-h-10"
          data-testid="ingredient-add-hop" @click="emit('add')">
          <Icon name="lucide:plus" class="w-4 h-4 mr-1" />
          Add hop
        </Button>
      </div>
    </div>

    <div class="space-y-2">
      <p v-if="!hops.length" class="text-sm text-muted-foreground py-2">
        No hops yet.
      </p>
      <div v-for="(hop, index) in sortedHops" :key="hop.id || index"
        class="group relative flex items-stretch rounded-lg border transition-colors" :class="[
          getLinkedItem(hop)
            ? 'border-green-200 dark:border-green-800 bg-green-50/50 dark:bg-green-900/10'
            : 'border-border bg-muted/30 hover:bg-muted/50'
        ]">
        <!-- Use/timing indicator -->
        <div class="w-2 rounded-l-lg flex-shrink-0" :style="{ backgroundColor: getUseColor(hop.use) }" />

        <div class="flex-1 p-3 flex items-center gap-3">
          <!-- Main info -->
          <div class="flex-1 min-w-0">
            <div class="flex items-center gap-2 flex-wrap">
              <span class="font-medium text-card-foreground">
                {{ hop.name || 'Unnamed Hop' }}
              </span>
              <Badge v-if="hop.type" variant="secondary" class="text-xs bg-green-100 text-green-800 dark:bg-green-900/40 dark:text-green-300">
                {{ hop.type }}
              </Badge>
              <Badge v-if="hop.form" variant="secondary" class="text-xs bg-blue-100 text-blue-800 dark:bg-blue-900/40 dark:text-blue-300">
                {{ hop.form }}
              </Badge>
            </div>

            <!-- Linked inventory item info -->
            <div v-if="getLinkedItem(hop)" class="mt-1 flex items-center gap-2 text-xs">
              <Icon name="lucide:link" class="w-3 h-3 text-green-600" />
              <NuxtLink
                :to="`/inventory/manage?category=hop&search=${encodeURIComponent(getLinkedItem(hop)?.name || '')}`"
                class="text-green-600 hover:underline font-medium">
                {{ getLinkedItem(hop)?.name }}
              </NuxtLink>
              <span
                v-if="getLinkedItem(hop)?.current_stock !== undefined && getLinkedItem(hop)?.current_stock !== null"
                class="text-muted-foreground"
              >
                • {{ getLinkedItem(hop)?.current_stock }} {{ getLinkedItem(hop)?.current_stock_unit || getLinkedItem(hop)?.default_unit || '' }}
              </span>
            </div>

            <!-- Recipe hop details -->
            <div class="mt-1 flex items-center gap-3 text-sm text-muted-foreground flex-wrap">
              <span v-if="hop.origin" class="flex items-center gap-1">
                <Icon name="lucide:map-pin" class="w-3 h-3" />
                {{ hop.origin }}
              </span>
              <span v-if="hop.alpha" class="flex items-center gap-1">
                <Icon name="lucide:activity" class="w-3 h-3" />
                {{ hop.alpha }}% α
              </span>
              <span v-if="hop.use" class="flex items-center gap-1 font-medium">
                <Icon name="lucide:clock" class="w-3 h-3" />
                {{ hop.use }}
              </span>
              <span v-if="hop.time != null" class="flex items-center gap-1">
                {{ formatTime(hop.time, hop.display_time) }}
              </span>
            </div>
          </div>

          <!-- Amount -->
          <div class="text-right flex-shrink-0">
            <div class="font-semibold text-card-foreground">
              {{ formatAmount(hop.amount, hop.display_amount) }}
            </div>
            <div v-if="hop.ibu_contribution" class="text-sm text-muted-foreground">
              {{ hop.ibu_contribution.toFixed(1) }} IBU
            </div>
          </div>

          <!-- Link button -->
          <Button v-if="showLinkingControls" variant="ghost" size="icon"
            class="flex-shrink-0 opacity-0 group-hover:opacity-100 pointer-coarse:opacity-100 transition-opacity"
            :class="getLinkedItem(hop) ? 'text-green-600' : 'text-muted-foreground'" @click="openLinkDialog(hop)">
            <Icon :name="getLinkedItem(hop) ? 'lucide:link' : 'lucide:link-2'" class="w-4 h-4" />
          </Button>
          <RecipeIngredientRowActions
            v-if="editable" :name="hop.name" :test-id="`hop-${hop.id}`"
            @edit="emit('edit', hop)" @remove="emit('remove', hop)" />
        </div>
      </div>
    </div>

    <!-- Summary -->
    <div class="mt-4 pt-4 border-t border-border">
      <div class="flex justify-between text-sm">
        <span class="text-muted-foreground">Total Hops:</span>
        <span class="font-medium text-card-foreground">{{ totalAmount.toFixed(1) }} g</span>
      </div>
      <div v-if="totalIbu > 0" class="flex justify-between text-sm mt-1">
        <span class="text-muted-foreground">Total IBU:</span>
        <span class="font-medium text-card-foreground">{{ totalIbu.toFixed(1) }}</span>
      </div>
    </div>

    <!-- Link dialog -->
    <IngredientLinkDialog v-model:open="linkDialogOpen" ingredient-type="hop" :recipe-name="selectedHop?.name || ''"
      :current-link-id="selectedHop?.stock_item_id ?? null" @link="handleLink" @unlink="handleUnlink"
      @create-new="handleCreateNew" />
  </div>
</template>

<script setup lang="ts">
import type { RecipeHop as Hop } from '~/types/recipe'
import type { LinkedStockItem } from '~/types/inventory'

interface Props {
  hops: Hop[]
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
  linkedItems: () => new Map()
})

const emit = defineEmits<{
  (e: 'link', hopId: number, stockItemId: number): void
  (e: 'unlink', hopId: number): void
  (e: 'create-new', hop: Hop): void
  (e: 'add'): void
  (e: 'edit', row: Hop): void
  (e: 'remove', row: Hop): void
}>()

// Link dialog state
const linkDialogOpen = ref(false)
const selectedHop = ref<Hop | null>(null)

// Sort hops by time (boil time descending for traditional order)
const sortedHops = computed(() => {
  return [...props.hops].sort((a, b) => {
    const timeA = a.time || 0
    const timeB = b.time || 0
    return timeB - timeA
  })
})

// Calculate total amount
const totalAmount = computed(() => {
  return props.hops.reduce((total, hop) => {
    return total + (hop.amount || 0)
  }, 0)
})

// Calculate total IBU (if provided)
const totalIbu = computed(() => {
  return props.hops.reduce((total, hop) => {
    return total + (hop.ibu_contribution || 0)
  }, 0)
})

// Count linked/unlinked items
const linkedCount = computed(() => {
  return props.hops.filter(h => h.stock_item_id || props.linkedItems.has(h.id || 0)).length
})

const unlinkedCount = computed(() => {
  return props.hops.length - linkedCount.value
})

// Get linked inventory item for a hop (keyed by recipe ingredient id)
const getLinkedItem = (hop: Hop | null): LinkedStockItem | undefined => {
  if (!hop) return undefined

  if (hop.id && props.linkedItems.has(hop.id)) {
    return props.linkedItems.get(hop.id)
  }

  return undefined
}

// Get color based on hop use type
const getUseColor = (use?: string): string => {
  if (!use) return '#E5E7EB'
  const lowerUse = use.toLowerCase()
  if (lowerUse.includes('first wort')) return '#10B981' // Emerald
  if (lowerUse.includes('boil')) return '#22C55E' // Green
  if (lowerUse.includes('aroma') || lowerUse.includes('late')) return '#84CC16' // Lime
  if (lowerUse.includes('dry hop')) return '#A3E635' // Light lime
  if (lowerUse.includes('whirlpool')) return '#34D399' // Emerald lighter
  return '#86EFAC' // Default green
}

// Format amount display
const formatAmount = (amount?: number, displayAmount?: string) => {
  if (displayAmount) return displayAmount
  if (amount) return `${amount.toFixed(1)} g`
  return '0 g'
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
const openLinkDialog = (hop: Hop) => {
  selectedHop.value = hop
  linkDialogOpen.value = true
}

// Handle link
const handleLink = (stockItemId: number) => {
  if (selectedHop.value?.id) {
    emit('link', selectedHop.value.id, stockItemId)
  }
}

// Handle unlink
const handleUnlink = () => {
  if (selectedHop.value?.id) {
    emit('unlink', selectedHop.value.id)
  }
}

// Handle create new
const handleCreateNew = () => {
  if (selectedHop.value) {
    emit('create-new', selectedHop.value)
  }
}
</script>
