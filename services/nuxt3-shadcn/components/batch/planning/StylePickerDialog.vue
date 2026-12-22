<script setup lang="ts">
/**
 * The "Select Style" picker of the planning phase.
 *
 * Extracted from BatchPlanningPhase.vue (#66). The style list, the sources
 * and the selection are shared with the comparison card, so they come in as
 * props from `useBatchStylePicker` in the parent; picking a style emits
 * `select`, Confirm (or Enter) emits `confirm`, a source chip emits
 * `toggle-source`. What only the picker uses lives here: the search box, the
 * "hide incomplete" switch, the hover/tap preview and the keyboard highlight.
 */
import { computed, ref, watch } from 'vue'
import type { BeerStyle } from '~/types/beer-style'
import { formatStyleGravityRange } from '@/composables/beerStyleList'
import { beverageHasFigure } from '@/lib/beverageTypes'
import { safeExternalUrl } from '@/lib/safeUrl'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import { Input } from '@/components/ui/input'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import type {
  GuidelineSource,
  RecipeStats,
  ScoredBeerStyle,
} from '@/composables/useBatchStylePicker'

const props = defineProps<{
  styles: ScoredBeerStyle[]
  loading: boolean
  guidelineSources: GuidelineSource[]
  activeSourceIds: Set<number>
  selectedStyle: ScoredBeerStyle | null
  recipeStats: RecipeStats
  /** The batch's `beverage_type`: a cider's styles have no IBU to show or to miss. */
  beverageType?: string | null
}>()

// Whether the batch's drink has an IBU figure at all (lib/beverageTypes.ts).
const hasIbu = computed(() => beverageHasFigure(props.beverageType, 'ibu'))

const open = defineModel<boolean>('open', { default: false })

const emit = defineEmits<{
  select: [style: ScoredBeerStyle]
  confirm: []
  'toggle-source': [id: number]
}>()

const styleSearch = ref('')
const previewStyle  = ref<ScoredBeerStyle | null>(null)

const detailStyle = computed(() => previewStyle.value ?? props.selectedStyle)

// "bjcp.org": where the previewed style is written down, when it comes as
// numbers and a link (the BJCP cider styles), for the line that says so.
const detailSourceHost = computed(() => {
  try {
    return new URL(safeExternalUrl(detailStyle.value?.source_url) || '').hostname.replace(/^www\./, '')
  } catch {
    return ''
  }
})
const highlightedStyleIndex = ref(0)
const styleListRef = ref<HTMLElement | null>(null)
const hideIncompleteStyles = ref(false)

// Helper functions for data quality
function hasCompleteData(style: BeerStyle): boolean {
  return style.abv_min != null && style.abv_max != null &&
         (!hasIbu.value || (style.ibu_min != null && style.ibu_max != null)) &&
         style.og_min != null && style.og_max != null
}

function formatRange(min: number | null | undefined, max: number | null | undefined, suffix: string = ''): string {
  if (min == null && max == null) return '?–?'
  if (min == null) return `?–${max}${suffix}`
  if (max == null) return `${min}–?${suffix}`
  return `${min}–${max}${suffix}`
}

const filteredStyles = computed(() => {
  let styles = props.styles

  // Filter by active guideline sources
  if (props.activeSourceIds.size > 0) {
    styles = styles.filter(s =>
      s.guideline_source_id == null || props.activeSourceIds.has(s.guideline_source_id)
    )
  }

  // Filter by search term
  if (styleSearch.value.trim()) {
    const search = styleSearch.value.toLowerCase()
    styles = styles.filter(s => s.name.toLowerCase().includes(search))
  }

  // Filter out incomplete styles if checkbox is checked
  if (hideIncompleteStyles.value) {
    styles = styles.filter(s => hasCompleteData(s))
  }

  return styles.slice(0, 50) // Limit for performance
})

// Reset highlight when search changes
watch(styleSearch, () => {
  highlightedStyleIndex.value = 0
})

// Keyboard navigation for style list
function handleStyleKeydown(event: KeyboardEvent) {
  const styles = filteredStyles.value
  if (styles.length === 0) return

  switch (event.key) {
    case 'ArrowDown':
      event.preventDefault()
      highlightedStyleIndex.value = Math.min(highlightedStyleIndex.value + 1, styles.length - 1)
      break
    case 'ArrowUp':
      event.preventDefault()
      highlightedStyleIndex.value = Math.max(highlightedStyleIndex.value - 1, 0)
      break
    case 'Enter':
      event.preventDefault()
      if (highlightedStyleIndex.value >= 0 && highlightedStyleIndex.value < styles.length) {
        emit('select', styles[highlightedStyleIndex.value])
        emit('confirm')
      }
      break
    case 'Escape':
      open.value = false
      break
  }
}

// Scroll highlighted item into view
function scrollToStyle(el: HTMLElement) {
  el?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
}
</script>

<template>
  <Dialog v-model:open="open">
    <!-- On a phone the sheet takes the whole screen (`max-sm:` below): the
         list and the detail pane share what is left under the search box,
         and 90vh of a small phone left the list under two rows. -->
    <DialogContent class="!w-[90vw] !max-w-none !max-h-[90vh] !h-[90vh] max-sm:!h-[100dvh] max-sm:!max-h-[100dvh] overflow-hidden flex flex-col" @keydown="handleStyleKeydown">
      <DialogHeader>
        <DialogTitle>Select Style</DialogTitle>
        <DialogDescription>
          Styles ranked by similarity to your recipe (ABV: {{ recipeStats.abv }}%<template v-if="hasIbu">, IBU: {{ recipeStats.ibu }}</template>, OG: {{ recipeStats.og }})
        </DialogDescription>
      </DialogHeader>

      <!-- Search and filter controls -->
      <div class="flex gap-2 flex-wrap">
        <div class="relative flex-1 min-w-[200px]">
          <Icon name="lucide:search" class="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
          <Input
            v-model="styleSearch"
            placeholder="Search styles... (↑↓ to navigate, Enter to select)"
            class="pl-9"
            @keydown="handleStyleKeydown"
          />
        </div>
        <div class="flex items-center gap-2 flex-wrap">
          <!-- Source chips -->
          <template v-if="guidelineSources.length > 0">
            <button
              v-for="src in guidelineSources"
              :key="src.id"
              type="button"
              class="px-2 py-0.5 rounded-full text-xs border transition-colors"
              :class="activeSourceIds.has(src.id)
                ? 'bg-primary text-primary-foreground border-primary'
                : 'border-border text-muted-foreground hover:border-primary/50'"
              @click="emit('toggle-source', src.id)"
            >
              {{ src.abbreviation }} {{ src.year }}
            </button>
          </template>
          <label class="flex items-center gap-1 text-xs text-muted-foreground cursor-pointer ml-1">
            <input type="checkbox" v-model="hideIncompleteStyles" class="rounded" />
            Hide incomplete
          </label>
        </div>
      </div>

      <!-- Two-column body: list left, detail right.

           Below `sm` the two are stacked instead (#303): on a 390px phone
           the fixed 260px list left the detail pane about 66px, one word
           per line. Stacked, each is the full width of the sheet and they
           share its height two to three; each still scrolls by itself. The
           `max-sm:` classes are the whole of that mode; from `sm` up the
           layout is the same two columns as before. -->
      <div class="flex gap-4 flex-1 min-h-0 overflow-hidden max-sm:flex-col max-sm:gap-2" data-testid="style-picker-body">

        <!-- Left: style list -->
        <div ref="styleListRef" class="w-[260px] flex-shrink-0 overflow-y-auto space-y-1 pr-1 max-sm:w-full max-sm:min-h-0 max-sm:flex-[2]" data-testid="style-picker-list">
          <div v-if="loading" class="text-center py-8 text-muted-foreground">
            <Icon name="lucide:loader-2" class="h-6 w-6 animate-spin mx-auto mb-2" />
            Loading styles...
          </div>
          <div v-else-if="filteredStyles.length === 0" class="text-center py-8 text-muted-foreground">
            No matching styles found
          </div>
          <div
            v-else
            v-for="(style, index) in filteredStyles"
            :key="style.id"
            :ref="el => { if (el && index === highlightedStyleIndex) scrollToStyle(el as HTMLElement) }"
            class="px-3 py-2 rounded-lg border cursor-pointer transition-colors"
            :class="[
              selectedStyle?.id === style.id ? 'border-amber-500 bg-amber-50 dark:bg-amber-950' : 'hover:bg-muted/50 border-transparent',
              index === highlightedStyleIndex ? 'ring-2 ring-primary' : '',
              !hasCompleteData(style) ? 'opacity-60' : ''
            ]"
            @mouseenter="previewStyle = style"
            @mouseleave="previewStyle = null"
            @click="emit('select', style)"
          >
            <div class="flex items-center justify-between gap-2">
              <div class="flex-1 min-w-0">
                <div class="text-sm font-medium truncate flex items-center gap-1">
                  {{ style.name }}
                  <Icon v-if="!hasCompleteData(style)" name="lucide:alert-circle" class="h-3 w-3 text-amber-500 flex-shrink-0" title="Incomplete data" />
                </div>
                <div class="text-xs text-muted-foreground">
                  {{ formatRange(style.abv_min, style.abv_max, '%') }} ABV
                  <template v-if="hasIbu">· {{ formatRange(style.ibu_min, style.ibu_max) }} IBU</template>
                  <template v-else>· {{ formatStyleGravityRange(style.og_min, style.og_max, '–') }} OG</template>
                </div>
              </div>
              <Badge
                :variant="(style.matchScore ?? 0) >= 80 ? 'default' : (style.matchScore ?? 0) >= 50 ? 'secondary' : 'outline'"
                :class="(style.matchScore ?? 0) >= 80 ? 'bg-green-600' : (style.matchScore ?? 0) >= 50 ? 'bg-amber-500' : ''"
                class="flex-shrink-0"
              >
                {{ style.matchScore?.toFixed(0) || '?' }}%
              </Badge>
            </div>
          </div>
        </div>

        <!-- Right: detail panel -->
        <div class="flex-1 overflow-y-auto border rounded-lg bg-muted/20 min-w-0 max-sm:min-h-0 max-sm:flex-[3]" data-testid="style-picker-detail">
          <div v-if="!detailStyle" class="h-full flex items-center justify-center text-sm text-muted-foreground px-4 text-center">
            <span class="max-sm:hidden">Hover over a style to preview details</span>
            <span class="sm:hidden">Tap a style to see its details</span>
          </div>
          <div v-else class="p-4 space-y-4">
            <!-- Header -->
            <div class="flex items-start justify-between gap-2">
              <div>
                <h3 class="font-semibold text-base">{{ detailStyle.name }}</h3>
                <div class="flex items-center gap-2 mt-1 flex-wrap">
                  <span v-if="detailStyle.style_code" class="text-xs bg-muted rounded px-1.5 py-0.5 font-mono">{{ detailStyle.style_code }}</span>
                  <span v-if="detailStyle.subcategory" class="text-xs text-muted-foreground">{{ detailStyle.subcategory }}</span>
                  <Badge
                    :variant="(detailStyle.matchScore ?? 0) >= 80 ? 'default' : (detailStyle.matchScore ?? 0) >= 50 ? 'secondary' : 'outline'"
                    :class="(detailStyle.matchScore ?? 0) >= 80 ? 'bg-green-600' : (detailStyle.matchScore ?? 0) >= 50 ? 'bg-amber-500' : ''"
                  >
                    {{ detailStyle.matchScore?.toFixed(0) || '?' }}% match
                  </Badge>
                </div>
              </div>
            </div>

            <!-- Numeric parameters grid (two across on a phone: a range
                 such as 1.040–1.060 does not fit a quarter of it) -->
            <div class="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs">
              <div class="bg-background rounded p-2 space-y-0.5">
                <div class="text-muted-foreground font-medium uppercase tracking-wide text-[10px]">ABV</div>
                <div class="font-mono whitespace-nowrap">{{ formatRange(detailStyle.abv_min, detailStyle.abv_max, '%') }}</div>
              </div>
              <div v-if="hasIbu" class="bg-background rounded p-2 space-y-0.5">
                <div class="text-muted-foreground font-medium uppercase tracking-wide text-[10px]">IBU</div>
                <div class="font-mono whitespace-nowrap">{{ formatRange(detailStyle.ibu_min, detailStyle.ibu_max) }}</div>
              </div>
              <div class="bg-background rounded p-2 space-y-0.5">
                <div class="text-muted-foreground font-medium uppercase tracking-wide text-[10px]">OG</div>
                <div class="font-mono whitespace-nowrap">{{ formatStyleGravityRange(detailStyle.og_min, detailStyle.og_max, '–') }}</div>
              </div>
              <div class="bg-background rounded p-2 space-y-0.5">
                <div class="text-muted-foreground font-medium uppercase tracking-wide text-[10px]">FG</div>
                <div class="font-mono whitespace-nowrap">{{ formatStyleGravityRange(detailStyle.fg_min, detailStyle.fg_max, '–') }}</div>
              </div>
              <div v-if="detailStyle.color_min_ebc || detailStyle.color_max_ebc" class="bg-background rounded p-2 space-y-0.5 col-span-2">
                <div class="text-muted-foreground font-medium uppercase tracking-wide text-[10px]">EBC</div>
                <div class="font-mono whitespace-nowrap">{{ formatRange(detailStyle.color_min_ebc, detailStyle.color_max_ebc) }}</div>
              </div>
              <div v-if="detailStyle.color_min_srm || detailStyle.color_max_srm" class="bg-background rounded p-2 space-y-0.5 col-span-2">
                <div class="text-muted-foreground font-medium uppercase tracking-wide text-[10px]">SRM</div>
                <div class="font-mono whitespace-nowrap">{{ formatRange(detailStyle.color_min_srm, detailStyle.color_max_srm) }}</div>
              </div>
            </div>

            <!-- Text sections -->
            <template v-if="detailStyle.overall_impression || detailStyle.description">
              <div class="space-y-1">
                <div class="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Overall Impression</div>
                <p class="text-sm leading-relaxed">{{ detailStyle.overall_impression || detailStyle.description }}</p>
              </div>
            </template>

            <template v-if="detailStyle.aroma">
              <div class="space-y-1">
                <div class="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Aroma</div>
                <p class="text-sm leading-relaxed">{{ detailStyle.aroma }}</p>
              </div>
            </template>

            <template v-if="detailStyle.flavor">
              <div class="space-y-1">
                <div class="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Flavor</div>
                <p class="text-sm leading-relaxed">{{ detailStyle.flavor }}</p>
              </div>
            </template>

            <template v-if="detailStyle.appearance">
              <div class="space-y-1">
                <div class="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Appearance</div>
                <p class="text-sm leading-relaxed">{{ detailStyle.appearance }}</p>
              </div>
            </template>

            <template v-if="detailStyle.mouthfeel">
              <div class="space-y-1">
                <div class="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Mouthfeel</div>
                <p class="text-sm leading-relaxed">{{ detailStyle.mouthfeel }}</p>
              </div>
            </template>

            <template v-if="detailStyle.comments">
              <div class="space-y-1">
                <div class="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Comments</div>
                <p class="text-sm leading-relaxed">{{ detailStyle.comments }}</p>
              </div>
            </template>

            <template v-if="detailStyle.history">
              <div class="space-y-1">
                <div class="text-xs font-semibold uppercase tracking-wide text-muted-foreground">History</div>
                <p class="text-sm leading-relaxed">{{ detailStyle.history }}</p>
              </div>
            </template>

            <template v-if="detailStyle.ingredients">
              <div class="space-y-1">
                <div class="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Characteristic Ingredients</div>
                <p class="text-sm leading-relaxed">{{ detailStyle.ingredients }}</p>
              </div>
            </template>

            <template v-if="detailStyle.examples">
              <div class="space-y-1">
                <div class="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Commercial Examples</div>
                <p class="text-sm leading-relaxed">{{ detailStyle.examples }}</p>
              </div>
            </template>

            <div
              v-if="!detailStyle.description && !detailStyle.overall_impression && !detailStyle.aroma && !detailStyle.flavor"
              class="text-sm text-muted-foreground italic" data-testid="style-picker-no-text"
            >
              <template v-if="detailSourceHost">The full description is on {{ detailSourceHost }}.</template>
              <template v-else>No descriptive text available for this style.</template>
            </div>
          </div>
        </div>
      </div>

      <DialogFooter>
        <Button variant="outline" @click="open = false">Cancel</Button>
        <Button @click="emit('confirm')" :disabled="!selectedStyle">Confirm</Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>
