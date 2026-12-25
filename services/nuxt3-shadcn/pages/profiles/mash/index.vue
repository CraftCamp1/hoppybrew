<script setup lang="ts">
import { computed, ref, onMounted } from 'vue'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent } from '@/components/ui/card'
import { useApi } from '@/composables/useApi'
import ListPage from '@/components/list/ListPage.vue'
import ListToolbar from '@/components/list/ListToolbar.vue'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import { plural } from '~/lib/plural'
import { tx } from '@/lib/translate'

// Define interface for mash profile
interface MashProfile {
  id: string
  name: string
  version: number
  grain_temp: number
  tun_temp: number
  sparge_temp: number
  ph: number
  notes: string
}

const mashProfiles = ref<MashProfile[]>([])
const loading = ref(false)
// `error` is a list that could not be loaded (shown instead of the list);
// `actionError` a delete that failed (shown above the list, which stays).
const error = ref('')
const actionError = ref('')
const api = useApi()
const searchQuery = ref('')
// Asks before a profile is deleted, in the app (#709); was the browser's
// confirm().
const confirmDialog = ref<InstanceType<typeof ConfirmDialog> | null>(null)

const filteredProfiles = computed(() => {
  const q = searchQuery.value.trim().toLowerCase()
  if (!q) return mashProfiles.value
  return mashProfiles.value.filter(
    (p) => p.name?.toLowerCase().includes(q) || p.notes?.toLowerCase().includes(q)
  )
})

async function fetchMashProfiles() {
  loading.value = true
  error.value = ''

  try {
    const response = await api.get<MashProfile[]>('/api/mash')

    if (response.error.value) {
      throw new Error(response.error.value)
    }

    mashProfiles.value = response.data.value || []
  } catch (err: any) {
    error.value = err.message || tx('Failed to fetch mash profiles')
    console.error('Error fetching mash profiles:', err)
  } finally {
    loading.value = false
  }
}

async function deleteMashProfile(id: string, name: string) {
  const ok = await confirmDialog.value?.ask({
    title: tx('Delete this mash profile?'),
    description: tx('"{0}" is deleted. This cannot be undone.', [name]),
  })
  if (!ok) return
  actionError.value = ''

  try {
    const response = await api.delete(`/api/mash/${id}`)

    if (response.error.value) {
      throw new Error(response.error.value)
    }

    // Remove from list
    mashProfiles.value = mashProfiles.value.filter(
      (profile) => profile.id !== id
    )
  } catch (err: any) {
    actionError.value = err.message || tx('Failed to delete mash profile')
    console.error('Error deleting mash profile:', err)
  }
}

onMounted(fetchMashProfiles)
</script>

<template>
  <ListPage
    title="Mash Profiles"
    icon="lucide:thermometer"
    description="Manage your mash schedules and brewing profiles"
    :count="`${filteredProfiles.length} of ${plural(mashProfiles.length, 'profile')}`"
    :loading="loading"
    loading-label="Loading mash profiles…"
    :error="error"
    :empty="mashProfiles.length === 0"
    :no-matches="filteredProfiles.length === 0"
    empty-icon="lucide:thermometer"
    empty-title="No Mash Profiles Yet"
    empty-description="Create your first mash profile to get started"
    no-matches-title="No mash profiles match"
    @clear-filters="searchQuery = ''"
  >
    <template #actions>
      <Button as-child>
        <NuxtLink href="/profiles/mash/newMash">
          <Icon name="lucide:plus" class="mr-2 h-4 w-4" />
          Create New Profile
        </NuxtLink>
      </Button>
    </template>

    <!-- A failed delete: the list stays, the reason shows above it -->
    <template #notices>
      <div
        v-if="actionError"
        role="alert"
        class="bg-destructive/10 text-destructive border border-destructive rounded-lg p-4"
      >
        {{ actionError }}
      </div>
    </template>

    <template #toolbar>
      <ListToolbar v-model:search="searchQuery" placeholder="Search mash profiles..." />
    </template>

    <template #empty-action>
      <Button as-child>
        <NuxtLink href="/profiles/mash/newMash">
          Create Your First Profile
        </NuxtLink>
      </Button>
    </template>

    <!-- Profiles table -->
    <Card>
      <CardContent class="p-0">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Name</TableHead>
              <TableHead>Grain Temp</TableHead>
              <TableHead>Sparge Temp</TableHead>
              <TableHead>pH</TableHead>
              <TableHead>Notes</TableHead>
              <TableHead class="text-right">Actions</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            <TableRow v-for="profile in filteredProfiles" :key="profile.id">
              <TableCell class="font-medium">
                <NuxtLink
                  :href="`/profiles/mash/${profile.id}`"
                  class="hover:underline text-primary"
                >
                  {{ profile.name }}
                </NuxtLink>
              </TableCell>
              <TableCell>
                <Badge variant="outline">{{ profile.grain_temp }}°C</Badge>
              </TableCell>
              <TableCell>
                <Badge variant="outline">{{ profile.sparge_temp }}°C</Badge>
              </TableCell>
              <TableCell>
                <Badge variant="outline">{{ profile.ph }}</Badge>
              </TableCell>
              <TableCell class="max-w-xs truncate">
                <span class="text-sm text-muted-foreground">
                  {{ profile.notes || '-' }}
                </span>
              </TableCell>
              <TableCell class="text-right">
                <div class="flex justify-end gap-2">
                  <Button as-child size="sm" variant="outline">
                    <NuxtLink :href="`/profiles/mash/${profile.id}`">
                      Edit
                    </NuxtLink>
                  </Button>
                  <Button
                    size="sm"
                    variant="destructive"
                    @click="deleteMashProfile(profile.id, profile.name)"
                  >
                    Delete
                  </Button>
                </div>
              </TableCell>
            </TableRow>
          </TableBody>
        </Table>
      </CardContent>
    </Card>

    <ConfirmDialog ref="confirmDialog" />
  </ListPage>
</template>
