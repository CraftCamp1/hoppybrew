<script setup lang="ts">
import { plural } from '~/lib/plural'
/**
 * The beer-style list's title, counts and actions menu (Import CSV, Export
 * CSV, Refresh from Source). Extracted from pages/beer-styles/index.vue
 * (#66); every menu item is an event. Laid out by the shared list-page header
 * (#122).
 */
import { Button } from '@/components/ui/button'
import ListPageHeader from '@/components/list/ListPageHeader.vue'
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from '@/components/ui/dropdown-menu'

defineProps<{
  shownCount: number
  totalCount: number
  sourceCount: number
  loading: boolean
  exporting: boolean
  refreshInProgress: boolean
}>()
const emit = defineEmits<{ import: []; export: []; refresh: [] }>()
</script>

<template>
  <ListPageHeader
    title="Beer Style Guidelines"
    icon="lucide:beer"
    :count="`${shownCount} of ${plural(totalCount, 'style')}${sourceCount > 0 ? ` from ${plural(sourceCount, 'source')}` : ''}`"
  >
    <template #actions>
      <!-- Colour unit (EBC/SRM) is now a global setting on the Settings page -->

      <!-- Import / Export / Refresh consolidated into one actions menu -->
      <DropdownMenu>
        <DropdownMenuTrigger as-child>
          <Button variant="outline" size="icon" title="Actions" aria-label="Style actions">
            <Icon name="mdi:dots-vertical" class="w-5 h-5" />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" class="w-52">
          <DropdownMenuItem :disabled="loading" @click="emit('import')">
            <Icon name="lucide:upload" class="mr-2 h-4 w-4" />
            Import CSV
          </DropdownMenuItem>
          <DropdownMenuItem :disabled="exporting || loading" @click="emit('export')">
            <Icon name="lucide:download" class="mr-2 h-4 w-4" />
            {{ exporting ? 'Exporting…' : 'Export CSV' }}
          </DropdownMenuItem>
          <DropdownMenuItem :disabled="refreshInProgress" @click="emit('refresh')">
            <Icon :name="refreshInProgress ? 'lucide:loader-2' : 'lucide:refresh-cw'" :class="['mr-2 h-4 w-4', refreshInProgress ? 'animate-spin' : '']" />
            {{ refreshInProgress ? 'Refreshing…' : 'Refresh from Source' }}
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
    </template>
  </ListPageHeader>
</template>
