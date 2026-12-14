<script setup lang="ts">
/**
 * The supplier list as a table: name and website, country, currency, status,
 * last scrape, and the Products / Scrape buttons with the row menu. Extracted
 * from pages/suppliers.vue (#66); every action is an event to the page.
 */
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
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
  <Card>
    <CardHeader>
      <CardTitle>Suppliers</CardTitle>
      <CardDescription>
        Configure and manage your ingredient suppliers
      </CardDescription>
    </CardHeader>
    <CardContent>
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Supplier</TableHead>
            <TableHead>Country</TableHead>
            <TableHead>Currency</TableHead>
            <TableHead>Status</TableHead>
            <TableHead>Last Scraped</TableHead>
            <TableHead class="text-right">Actions</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          <TableRow v-for="supplier in suppliers" :key="supplier.id">
            <TableCell>
              <div class="flex flex-col">
                <!-- The supplier's page (#719). -->
                <NuxtLink
                  :to="`/suppliers/${supplier.id}`" class="font-medium hover:text-primary hover:underline"
                  :data-testid="`supplier-link-${supplier.id}`">
                  {{ supplier.name }}
                </NuxtLink>
                <a
                  :href="safeExternalUrl(supplier.website_url)" target="_blank" rel="noopener noreferrer"
                  class="text-sm text-muted-foreground hover:text-primary">
                  {{ supplier.website_url }}
                </a>
              </div>
            </TableCell>
            <TableCell class="whitespace-nowrap">
              <span class="text-lg mr-1">{{ getCountryFlag(supplier.country_code) }}</span>
              {{ supplier.country_code }}
            </TableCell>
            <TableCell>{{ supplier.currency }}</TableCell>
            <TableCell>
              <Badge :variant="supplier.is_active ? 'default' : 'secondary'">
                {{ supplier.is_active ? 'Active' : 'Inactive' }}
              </Badge>
            </TableCell>
            <TableCell>
              <span class="text-sm text-muted-foreground">
                {{ formatSupplierDate(supplier.last_scraped_at) }}
              </span>
            </TableCell>
            <TableCell class="text-right">
              <div class="flex justify-end gap-2">
                <NuxtLink :to="`/products?supplier=${supplier.id}`">
                  <Button variant="outline" size="sm">
                    <Icon name="lucide:package" class="w-4 h-4 mr-1" />
                    Products
                  </Button>
                </NuxtLink>
                <Button variant="outline" size="sm" :disabled="scraping" @click="emit('scrape', supplier, false)">
                  <Icon
                    :name="scraping ? 'lucide:loader-2' : 'lucide:refresh-cw'"
                    :class="['w-4 h-4 mr-1', { 'animate-spin': scraping }]" />
                  Scrape
                </Button>
                <DropdownMenu>
                  <DropdownMenuTrigger as-child>
                    <Button variant="ghost" size="sm">
                      <Icon name="lucide:more-horizontal" class="w-4 h-4" />
                    </Button>
                  </DropdownMenuTrigger>
                  <DropdownMenuContent align="end">
                    <DropdownMenuItem @click="emit('products', supplier)">
                      <Icon name="lucide:list" class="w-4 h-4 mr-2" />
                      Scraped Products
                    </DropdownMenuItem>
                    <DropdownMenuItem @click="emit('edit', supplier)">
                      <Icon name="lucide:edit" class="w-4 h-4 mr-2" />
                      Edit
                    </DropdownMenuItem>
                    <DropdownMenuItem @click="emit('configure', supplier)">
                      <Icon name="lucide:settings" class="w-4 h-4 mr-2" />
                      Configure Scraper
                    </DropdownMenuItem>
                    <DropdownMenuItem @click="emit('import', supplier)">
                      <Icon name="lucide:upload" class="w-4 h-4 mr-2" />
                      Import CSV
                    </DropdownMenuItem>
                    <DropdownMenuItem @click="emit('scrape', supplier, true)">
                      <Icon name="lucide:refresh-cw" class="w-4 h-4 mr-2" />
                      Full Scrape
                    </DropdownMenuItem>
                    <DropdownMenuSeparator />
                    <DropdownMenuItem class="text-destructive" @click="emit('delete', supplier)">
                      <Icon name="lucide:trash" class="w-4 h-4 mr-2" />
                      Delete
                    </DropdownMenuItem>
                  </DropdownMenuContent>
                </DropdownMenu>
              </div>
            </TableCell>
          </TableRow>
          <TableRow v-if="!suppliers.length">
            <TableCell colspan="6" class="text-center py-8 text-muted-foreground">
              No suppliers configured yet. Click "Add Supplier" to get started.
            </TableCell>
          </TableRow>
        </TableBody>
      </Table>
    </CardContent>
  </Card>
</template>
