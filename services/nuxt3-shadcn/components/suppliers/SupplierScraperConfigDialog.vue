<script setup lang="ts">
/**
 * The "Configure Scraper" dialog: scraper type, rate limit, base URL, CSS
 * selectors (generic scraper only), pagination, notes. Extracted from
 * pages/suppliers.vue (#66); the configuration object is the page's
 * (useSupplierConfigDialog), so the inputs write straight into it.
 *
 * The scraper types come from the server (`GET /suppliers/scraper-types`),
 * built-in and plugin ones alike. A new configuration starts on the type
 * whose shop the supplier's website is (else the server's first type), and
 * picking a type for a new configuration takes that type's rate limit.
 */
import { computed, watch } from 'vue'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Textarea } from '@/components/ui/textarea'
import type { ScraperConfiguration } from '@/composables/useSupplierScraper'
import {
  scraperTypeForUrl,
  scraperTypeLabel,
  useScraperTypes,
} from '@/composables/useScraperTypes'

const open = defineModel<boolean>('open', { default: false })
const props = defineProps<{
  config: Partial<ScraperConfiguration>
  configExists: boolean
  supplierName?: string
  loading: boolean
}>()
const emit = defineEmits<{ save: [] }>()

const { scraperTypes, error: typesError, loadScraperTypes } = useScraperTypes()

/** The server's types, plus the configuration's own if the server lacks it. */
const typeOptions = computed(() => {
  const options = scraperTypes.value.map(type => ({ value: type.name, label: type.label }))
  const current = props.config.scraper_type
  if (current && !options.some(option => option.value === current)) {
    options.push({ value: current, label: scraperTypeLabel(scraperTypes.value, current) })
  }
  return options
})

const known = (name: string | undefined) => scraperTypes.value.some(type => type.name === name)

const applyDefaults = (name: string) => {
  const type = scraperTypes.value.find(t => t.name === name)
  if (!type || props.configExists) return
  const defaults = type.default_config
  if (typeof defaults.rate_limit_seconds === 'number') {
    props.config.rate_limit_seconds = defaults.rate_limit_seconds
  }
  if (!props.config.base_url && defaults.base_url) props.config.base_url = defaults.base_url
}

const pickType = (name: string) => {
  props.config.scraper_type = name
  applyDefaults(name)
}

watch(
  open,
  async isOpen => {
    if (!isOpen) return
    if (!scraperTypes.value.length) await loadScraperTypes()
    if (props.configExists || known(props.config.scraper_type)) return
    // A new configuration: the type whose shop the website is, else the
    // server's first type (on a plain install, the generic sitemap one).
    const match =
      scraperTypeForUrl(scraperTypes.value, props.config.base_url) ?? scraperTypes.value[0]
    if (match) pickType(match.name)
  },
  { immediate: true }
)
</script>

<template>
  <Dialog v-model:open="open">
    <DialogContent class="max-w-2xl max-h-[90vh] overflow-y-auto">
      <DialogHeader>
        <DialogTitle>Configure Scraper</DialogTitle>
        <DialogDescription>
          Set up web scraping configuration for {{ supplierName }}
        </DialogDescription>
      </DialogHeader>

      <div class="space-y-4">
        <!-- Scraper Type -->
        <div class="grid grid-cols-2 gap-4">
          <div class="space-y-2">
            <Label for="scraper-type">Scraper Type</Label>
            <Select :model-value="config.scraper_type" @update:model-value="pickType(String($event))">
              <SelectTrigger id="scraper-type">
                <SelectValue placeholder="Select type" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem v-for="option in typeOptions" :key="option.value" :value="option.value">
                  {{ option.label }}
                </SelectItem>
              </SelectContent>
            </Select>
            <p v-if="typesError" class="text-xs text-destructive">{{ typesError }}</p>
          </div>

          <div class="space-y-2">
            <Label for="rate-limit">Rate Limit (seconds)</Label>
            <Input id="rate-limit" v-model.number="config.rate_limit_seconds" type="number" min="1" max="30" />
          </div>
        </div>

        <!-- Base URL -->
        <div class="space-y-2">
          <Label for="base-url">Base URL (starting page for scraping)</Label>
          <Input id="base-url" v-model="config.base_url" placeholder="https://example.com/products" />
        </div>

        <!-- CSS Selectors (for generic type) -->
        <div v-if="config.scraper_type === 'generic'" class="space-y-4">
          <h4 class="font-medium text-sm">CSS Selectors</h4>
          <div class="grid grid-cols-2 gap-4">
            <div class="space-y-2">
              <Label for="sel-card">Product Card</Label>
              <Input id="sel-card" v-model="config.selectors!.product_card" placeholder=".product-item" />
            </div>
            <div class="space-y-2">
              <Label for="sel-name">Product Name</Label>
              <Input id="sel-name" v-model="config.selectors!.product_name" placeholder="h2, .product-name" />
            </div>
            <div class="space-y-2">
              <Label for="sel-price">Price</Label>
              <Input id="sel-price" v-model="config.selectors!.price" placeholder=".price" />
            </div>
            <div class="space-y-2">
              <Label for="sel-url">Product URL</Label>
              <Input id="sel-url" v-model="config.selectors!.product_url" placeholder="a" />
            </div>
            <div class="space-y-2">
              <Label for="sel-image">Image</Label>
              <Input id="sel-image" v-model="config.selectors!.image" placeholder="img" />
            </div>
          </div>
        </div>

        <!-- Pagination -->
        <div class="space-y-2">
          <h4 class="font-medium text-sm">Pagination</h4>
          <div class="grid grid-cols-2 gap-4">
            <div class="space-y-2">
              <Label for="pagination-type">Type</Label>
              <Select v-model="config.pagination_config!.type">
                <SelectTrigger>
                  <SelectValue placeholder="Select type" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="numbered_pages">Numbered Pages</SelectItem>
                  <SelectItem value="infinite_scroll">Infinite Scroll</SelectItem>
                  <SelectItem value="load_more_button">Load More Button</SelectItem>
                  <SelectItem value="none">No Pagination</SelectItem>
                </SelectContent>
              </Select>
            </div>
            <div class="space-y-2">
              <Label for="max-pages">Max Pages</Label>
              <Input
                id="max-pages" v-model.number="config.pagination_config!.max_pages" type="number" min="1"
                max="100" />
            </div>
          </div>
        </div>

        <!-- Active Status -->
        <div class="flex items-center gap-2">
          <Switch id="config-active" v-model:checked="config.is_active" />
          <Label for="config-active">Scraper Active</Label>
        </div>

        <!-- Notes -->
        <div class="space-y-2">
          <Label for="config-notes">Notes</Label>
          <Textarea
            id="config-notes" v-model="config.notes"
            placeholder="Any notes about this scraper configuration..." rows="2" />
        </div>
      </div>

      <DialogFooter>
        <Button variant="outline" @click="open = false">Cancel</Button>
        <Button :disabled="!config.base_url || loading" @click="emit('save')">
          {{ configExists ? 'Update' : 'Create' }} Configuration
        </Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>
