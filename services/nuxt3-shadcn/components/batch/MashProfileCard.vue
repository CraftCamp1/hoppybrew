<script setup lang="ts">
/**
 * Mash profile card for the batch planning phase (#25).
 *
 * Presentational: profile picker + temperature chart + step list. Extracted
 * from the oversized BatchPlanningPhase.vue (#66). Data comes in via props; the
 * parent owns loading/selection state and handles the `select` / `refresh`
 * events (keeping fetch logic out of this component).
 */
import {
  Card,
  CardHeader,
  CardTitle,
  CardContent,
} from '@/components/ui/card'
import ProfileTemperatureChart from '@/components/batch/ProfileTemperatureChart.vue'
import type { ProfileStep } from '~/composables/profileTemperatureChart'
import { Button } from '@/components/ui/button'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'

interface MashProfile {
  id: number | string
  name: string
}

interface MashStep {
  name: string
  description?: string
  temperature: number
  time: number
}

defineProps<{
  mashProfiles: MashProfile[]
  mashSteps: MashStep[]
  totalMashTime: number
  loading: boolean
  mashChartSteps: ProfileStep[]
  selectedProfileId: number | string | null
  /** A viewer: the profile is shown, not chosen (#628). */
  readOnly?: boolean
}>()

defineEmits<{
  (e: 'select', id: number | string): void
  (e: 'refresh'): void
}>()
</script>

<template>
  <Card>
    <CardHeader class="pb-3">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <CardTitle class="flex items-center gap-2 min-w-0">
          <Icon name="mdi:thermometer" class="h-5 w-5 text-temperature shrink-0" />
          Mash Profile
        </CardTitle>
        <div class="flex flex-wrap items-center gap-x-3 gap-y-1">
          <span class="text-sm text-muted-foreground">
            Total: <strong>{{ mashSteps.length > 0 ? `${totalMashTime} min` : '—' }}</strong>
          </span>
          <Button variant="ghost" size="sm" class="h-7 px-2 text-xs" as-child>
            <NuxtLink to="/profiles/mash" title="Manage mash profiles">
              <Icon name="mdi:open-in-new" class="h-4 w-4 mr-1" />
              Profiles
            </NuxtLink>
          </Button>
        </div>
      </div>
    </CardHeader>
    <CardContent>
      <div class="mb-4">
        <div v-if="loading" class="text-sm text-muted-foreground">
          Loading mash profiles…
        </div>
        <div v-else-if="mashProfiles.length === 0" class="flex items-center justify-between gap-2">
          <p class="text-sm text-muted-foreground">No mash profiles yet.</p>
          <Button variant="outline" size="sm" class="h-8" as-child>
            <NuxtLink to="/profiles/mash/newMash" title="Create a mash profile">
              <Icon name="mdi:plus" class="h-4 w-4 mr-1" />
              Create
            </NuxtLink>
          </Button>
        </div>
        <div v-else class="flex items-center gap-2">
          <Select
            :model-value="selectedProfileId"
            :disabled="readOnly"
            @update:model-value="$emit('select', $event)"
          >
            <SelectTrigger class="h-8">
              <SelectValue placeholder="Select mash profile" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem v-for="p in mashProfiles" :key="p.id" :value="p.id">
                {{ p.name }}
              </SelectItem>
            </SelectContent>
          </Select>
          <Button variant="ghost" size="sm" class="h-8" title="Refresh mash profiles" @click="$emit('refresh')">
            <Icon name="mdi:refresh" class="h-4 w-4" />
          </Button>
        </div>
      </div>

      <div v-if="mashSteps.length === 0" class="rounded-lg border border-dashed p-4 text-sm text-muted-foreground">
        <div class="flex items-start gap-3">
          <Icon name="mdi:information-outline" class="h-5 w-5 mt-0.5" />
          <div class="space-y-1">
            <p class="font-medium text-foreground">No mash profile selected</p>
            <p>Select a mash profile above to view the schedule and temperature chart.</p>
          </div>
        </div>
      </div>

      <template v-else>
        <!-- Mash temperature profile (#99) -->
        <div class="mb-4 rounded-lg border bg-card p-2">
          <ProfileTemperatureChart :steps="mashChartSteps" time-unit="min" :height="180" />
        </div>

        <div class="space-y-2">
          <div
            v-for="(step, idx) in mashSteps"
            :key="idx"
            class="flex items-center justify-between p-3 rounded-lg"
            :class="idx === 0 ? 'bg-temperature/10' : 'bg-muted/50'"
          >
            <div class="flex items-center gap-3">
              <div class="w-8 h-8 rounded-full bg-temperature/15 flex items-center justify-center">
                <span class="text-sm font-medium text-temperature">{{ idx + 1 }}</span>
              </div>
              <div>
                <p class="font-medium">{{ step.name }}</p>
                <p class="text-xs text-muted-foreground">{{ step.description || 'Hold temperature' }}</p>
              </div>
            </div>
            <div class="flex items-center gap-4">
              <div class="text-right">
                <p class="text-lg font-semibold text-temperature">{{ step.temperature }}°C</p>
                <p class="text-xs text-muted-foreground">Target</p>
              </div>
              <div class="text-right">
                <p class="text-lg font-semibold">{{ step.time }}</p>
                <p class="text-xs text-muted-foreground">minutes</p>
              </div>
            </div>
          </div>
        </div>
      </template>
    </CardContent>
  </Card>
</template>
