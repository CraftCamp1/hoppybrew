<script setup lang="ts">
import { plural } from '~/lib/plural'
/**
 * The Product Catalog's title, product count and action buttons.
 *
 * Extracted from pages/products/index.vue (#66). Presentational: each button
 * is an emit, and the page does the work.
 *
 * At phone width the five buttons did not fit in one row, and "Load Images"
 * and "Add Product" ran off the screen (#528). Below `sm` the four occasional
 * actions (import, export, match, images) fold into a "More product actions"
 * menu and only "Add Product" stays a button. From `sm` up they are a row
 * that wraps rather than overflowing.
 *
 * Laid out by the shared list-page header (#122).
 */
import { computed } from 'vue'
import { Button } from '@/components/ui/button'
import ListPageHeader from '@/components/list/ListPageHeader.vue'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { tx } from '@/lib/translate'

const props = defineProps<{
  /**
   * Products the filters leave (on every page, not only this one: #705),
   * and all products (the selected supplier's, when one is).
   */
  shownCount: number
  totalCount: number
  /** The grouped view: `shownCount` counts product groups. */
  grouped?: boolean
  loading: boolean
  exporting: boolean
  matching: boolean
  refreshingImages: boolean
  /** A viewer: only Export CSV is offered; the API refuses the rest (#767). */
  readOnly?: boolean
}>()

const count = computed(() =>
  props.grouped
    ? `${plural(props.shownCount, 'product group')} · ${plural(props.totalCount, 'product')}`
    : tx('{0} of {1}', [props.shownCount, plural(props.totalCount, 'product')])
)

const emit = defineEmits<{
  import: []
  export: []
  'match-all': []
  'refresh-images': []
  create: []
}>()
</script>

<template>
  <ListPageHeader
    title="Product Catalog"
    icon="lucide:package"
    :count="count"
  >
    <template #actions>
      <!-- Import/Export, matching and images: a row from sm up -->
      <div class="hidden sm:flex sm:flex-wrap sm:gap-2" data-testid="product-actions-row">
        <Button v-if="!readOnly" variant="outline" :disabled="loading" @click="emit('import')">
          <Icon name="lucide:upload" class="w-4 h-4 mr-2" />
          Import CSV
        </Button>
        <Button variant="outline" :disabled="exporting || loading" @click="emit('export')">
          <Icon name="lucide:download" class="w-4 h-4 mr-2" />
          {{ exporting ? 'Exporting...' : 'Export CSV' }}
        </Button>
        <Button v-if="!readOnly" variant="outline" :disabled="matching || loading" @click="emit('match-all')">
          <Icon name="lucide:link" class="w-4 h-4 mr-2" />
          {{ matching ? 'Matching...' : 'Match All' }}
        </Button>
        <Button
          v-if="!readOnly"
          variant="outline"
          :disabled="refreshingImages || loading"
          title="Fetch and store the pictures of products that have none stored yet (a batch at a time, politely)"
          @click="emit('refresh-images')"
        >
          <Icon name="lucide:image" class="w-4 h-4 mr-2" :class="{ 'animate-pulse': refreshingImages }" />
          {{ refreshingImages ? 'Loading images...' : 'Load Images' }}
        </Button>
      </div>

      <!-- ...and the same four in a menu on a phone -->
      <div class="sm:hidden" data-testid="product-actions-menu">
        <DropdownMenu>
          <DropdownMenuTrigger as-child>
            <Button variant="outline" size="icon" aria-label="More product actions">
              <Icon name="lucide:more-horizontal" class="w-4 h-4" />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" class="w-56">
            <DropdownMenuItem v-if="!readOnly" :disabled="loading" @click="emit('import')">
              <Icon name="lucide:upload" class="w-4 h-4 mr-2" />
              Import CSV
            </DropdownMenuItem>
            <DropdownMenuItem :disabled="exporting || loading" @click="emit('export')">
              <Icon name="lucide:download" class="w-4 h-4 mr-2" />
              {{ exporting ? 'Exporting...' : 'Export CSV' }}
            </DropdownMenuItem>
            <DropdownMenuItem v-if="!readOnly" :disabled="matching || loading" @click="emit('match-all')">
              <Icon name="lucide:link" class="w-4 h-4 mr-2" />
              {{ matching ? 'Matching...' : 'Match All' }}
            </DropdownMenuItem>
            <DropdownMenuItem v-if="!readOnly" :disabled="refreshingImages || loading" @click="emit('refresh-images')">
              <Icon name="lucide:image" class="w-4 h-4 mr-2" />
              {{ refreshingImages ? 'Loading images...' : 'Load Images' }}
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>

      <Button v-if="!readOnly" @click="emit('create')">
        <Icon name="lucide:plus" class="w-4 h-4 mr-2" />
        Add Product
      </Button>
    </template>
  </ListPageHeader>
</template>
