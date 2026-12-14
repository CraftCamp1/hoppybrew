<script setup lang="ts">
/**
 * The supplier list as cards (the cards half of the table/cards toggle).
 * Extracted from pages/suppliers.vue (#66); every action is an event to the
 * page.
 */
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { formatSupplierDate } from '@/composables/supplierPage'
import type { ScrapingSupplier } from '@/composables/useSupplierScraper'
import { useSupplierScraper } from '@/composables/useSupplierScraper'
import { safeExternalUrl } from '@/lib/safeUrl'

defineProps<{
  suppliers: ScrapingSupplier[]
  scraping: boolean
}>()
const emit = defineEmits<{
  products: [supplier: ScrapingSupplier]
  scrape: [supplier: ScrapingSupplier, full: boolean]
  edit: [supplier: ScrapingSupplier]
  configure: [supplier: ScrapingSupplier]
  import: [supplier: ScrapingSupplier]
  delete: [supplier: ScrapingSupplier]
}>()

const { getCountryFlag } = useSupplierScraper()
</script>

<template>
  <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
    <Card v-if="!suppliers.length" class="col-span-full text-center py-8">
      <CardContent class="text-muted-foreground">
        No suppliers configured yet. Click "Add Supplier" to get started.
      </CardContent>
    </Card>
    <Card v-for="supplier in suppliers" :key="supplier.id" class="flex flex-col">
      <CardContent class="p-4 flex flex-col gap-3 flex-1">
        <div class="flex items-start justify-between gap-2">
          <div class="min-w-0">
            <!-- The supplier's page (#719). -->
            <NuxtLink
              :to="`/suppliers/${supplier.id}`" class="font-medium truncate block hover:text-primary hover:underline"
              :data-testid="`supplier-link-${supplier.id}`">
              {{ supplier.name }}
            </NuxtLink>
            <a
              :href="safeExternalUrl(supplier.website_url)" target="_blank" rel="noopener noreferrer"
              class="text-xs text-muted-foreground hover:text-primary truncate block">
              {{ supplier.website_url }}
            </a>
          </div>
          <Badge :variant="supplier.is_active ? 'default' : 'secondary'" class="flex-shrink-0">
            {{ supplier.is_active ? 'Active' : 'Inactive' }}
          </Badge>
        </div>
        <div class="flex items-center gap-4 text-sm text-muted-foreground">
          <span><span class="text-base mr-1">{{ getCountryFlag(supplier.country_code) }}</span>{{ supplier.country_code }}</span>
          <span>{{ supplier.currency }}</span>
        </div>
        <div class="text-xs text-muted-foreground">Last scraped: {{ formatSupplierDate(supplier.last_scraped_at) }}</div>
        <div class="flex items-center gap-2 mt-auto pt-2 border-t">
          <NuxtLink :to="`/products?supplier=${supplier.id}`" class="flex-1">
            <Button variant="outline" size="sm" class="w-full">
              <Icon name="lucide:package" class="w-4 h-4 mr-1" /> Products
            </Button>
          </NuxtLink>
          <Button variant="outline" size="sm" :disabled="scraping" title="Scrape" @click="emit('scrape', supplier, false)">
            <Icon
              :name="scraping ? 'lucide:loader-2' : 'lucide:refresh-cw'"
              :class="['w-4 h-4', { 'animate-spin': scraping }]" />
          </Button>
          <DropdownMenu>
            <DropdownMenuTrigger as-child>
              <Button variant="ghost" size="sm"><Icon name="lucide:more-horizontal" class="w-4 h-4" /></Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end">
              <DropdownMenuItem @click="emit('products', supplier)"><Icon name="lucide:list" class="w-4 h-4 mr-2" />Scraped Products</DropdownMenuItem>
              <DropdownMenuItem @click="emit('edit', supplier)"><Icon name="lucide:edit" class="w-4 h-4 mr-2" />Edit</DropdownMenuItem>
              <DropdownMenuItem @click="emit('configure', supplier)"><Icon name="lucide:settings" class="w-4 h-4 mr-2" />Configure Scraper</DropdownMenuItem>
              <DropdownMenuItem @click="emit('import', supplier)"><Icon name="lucide:upload" class="w-4 h-4 mr-2" />Import CSV</DropdownMenuItem>
              <DropdownMenuItem @click="emit('scrape', supplier, true)"><Icon name="lucide:refresh-cw" class="w-4 h-4 mr-2" />Full Scrape</DropdownMenuItem>
              <DropdownMenuSeparator />
              <DropdownMenuItem class="text-destructive" @click="emit('delete', supplier)"><Icon name="lucide:trash" class="w-4 h-4 mr-2" />Delete</DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        </div>
      </CardContent>
    </Card>
  </div>
</template>
