<script setup lang="ts">
import { plural } from '~/lib/plural'
import { formatBar, formatPsi, psiToBar } from '~/lib/pressure'
import { usePressureUnit } from '@/composables/usePressureUnit'
/**
 * Fermentation profile card for the batch planning phase.
 *
 * Presentational: profile picker + temperature chart + step schedule (with
 * optional pressure targets). Extracted from the oversized
 * BatchPlanningPhase.vue (#66). Data via props; the parent keeps loading/
 * selection state and handles the `select` / `refresh` events.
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
import { Badge } from '@/components/ui/badge'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'

interface FermentationProfile {
  id: number | string
  name: string
  is_pressurized?: boolean
}

interface FermentationStep {
  stepOrder: number
  name: string
  notes?: string
  stepTypeLabel?: string
  temperature: number
  durationDays: number
  pressurePsi?: number | null
}

defineProps<{
  fermentationProfiles: FermentationProfile[]
  fermentationSteps: FermentationStep[]
  fermentationChartSteps: ProfileStep[]
  isPressurized: boolean
  totalDays: number
  loading: boolean
  selectedProfileId: string | number | null
  /** A viewer: the profile is shown, not chosen (#628). */
  readOnly?: boolean
}>()

defineEmits<{
  (e: 'select', id: string): void
  (e: 'refresh'): void
}>()

// Both units, the preferred one big (`lib/pressure`).
const pressureFirst = usePressureUnit()
const pressureLines = (psi: number) => {
  const p = formatPsi(psi)
  const b = formatBar(psiToBar(psi) ?? 0)
  return pressureFirst.value === 'bar' ? [b, p] : [p, b]
}
</script>

<template>
  <Card>
    <CardHeader class="pb-3">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <CardTitle class="flex items-center gap-2 text-base min-w-0">
          <Icon name="lucide:timer" class="h-4 w-4 text-temperature shrink-0" />
          Fermentation Profile
        </CardTitle>
        <div class="flex flex-wrap items-center gap-x-3 gap-y-1">
          <Badge v-if="isPressurized" variant="secondary" class="text-[10px]">
            Pressure
          </Badge>
          <span class="text-sm text-muted-foreground">
            Total: <strong>{{ totalDays > 0 ? plural(totalDays, 'day') : '—' }}</strong>
          </span>
          <Button variant="ghost" size="sm" class="h-7 px-2 text-xs" as-child>
            <NuxtLink to="/profiles/fermentation" title="Manage fermentation profiles">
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
          Loading fermentation profiles…
        </div>
        <div v-else-if="fermentationProfiles.length === 0" class="flex items-center justify-between gap-2">
          <p class="text-sm text-muted-foreground">No fermentation profiles yet.</p>
          <Button variant="outline" size="sm" class="h-8" as-child>
            <NuxtLink to="/profiles/fermentation/new" title="Create a fermentation profile">
              <Icon name="mdi:plus" class="h-4 w-4 mr-1" />
              Create
            </NuxtLink>
          </Button>
        </div>
        <div v-else class="flex items-center gap-2">
          <Select
            :model-value="selectedProfileId"
            :disabled="readOnly"
            @update:model-value="$emit('select', String($event))"
          >
            <SelectTrigger class="h-8">
              <SelectValue placeholder="Select fermentation profile" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem v-for="p in fermentationProfiles" :key="p.id" :value="String(p.id)">
                {{ p.name }}<span v-if="p.is_pressurized"> (Pressure)</span>
              </SelectItem>
            </SelectContent>
          </Select>
          <Button variant="ghost" size="sm" class="h-8" title="Refresh fermentation profiles" @click="$emit('refresh')">
            <Icon name="mdi:refresh" class="h-4 w-4" />
          </Button>
        </div>
      </div>

      <div v-if="fermentationSteps.length === 0" class="rounded-lg border border-dashed p-4 text-sm text-muted-foreground">
        <div class="flex items-start gap-3">
          <Icon name="mdi:information-outline" class="h-5 w-5 mt-0.5" />
          <div class="space-y-1">
            <p class="font-medium text-foreground">No fermentation profile selected</p>
            <p>Select a profile above to see an Inkbird step schedule.</p>
          </div>
        </div>
      </div>

      <template v-else>
        <!-- Fermentation temperature profile (#99) -->
        <div class="mb-4 rounded-lg border bg-card p-2">
          <ProfileTemperatureChart :steps="fermentationChartSteps" time-unit="days" :height="180" />
        </div>

        <div class="space-y-2">
          <div
            v-for="(step, idx) in fermentationSteps"
            :key="`${step.stepOrder}-${idx}`"
            class="flex items-center justify-between gap-2 p-3 rounded-lg bg-muted/50"
          >
            <div class="flex items-center gap-3 min-w-0 flex-1">
              <div class="w-8 h-8 shrink-0 rounded-full bg-temperature/15 flex items-center justify-center">
                <span class="text-sm font-medium text-temperature">{{ idx + 1 }}</span>
              </div>
              <div class="min-w-0">
                <p class="font-medium truncate">{{ step.name }}</p>
                <p class="text-xs text-muted-foreground truncate">
                  {{ step.notes || step.stepTypeLabel }}
                </p>
              </div>
            </div>
            <div class="flex items-center gap-2 shrink-0">
              <div v-if="isPressurized" class="text-right">
                <p class="text-lg font-semibold text-water" :data-testid="`step-pressure-main-${idx}`">
                  <template v-if="step.pressurePsi != null">
                    {{ pressureLines(step.pressurePsi)[0] }}
                  </template>
                  <template v-else>—</template>
                </p>
                <p class="text-[10px] text-muted-foreground" :data-testid="`step-pressure-other-${idx}`">
                  <template v-if="step.pressurePsi != null">
                    {{ pressureLines(step.pressurePsi)[1] }}
                  </template>
                </p>
              </div>
              <div class="text-right">
                <p class="text-lg font-semibold text-temperature">{{ step.temperature }}°C</p>
                <p class="text-xs text-muted-foreground">Target</p>
              </div>
              <div class="text-right">
                <p class="text-lg font-semibold">{{ step.durationDays }}</p>
                <p class="text-xs text-muted-foreground">days</p>
              </div>
            </div>
          </div>
        </div>
        <p v-if="isPressurized" class="text-xs text-muted-foreground mt-3">
          Pressure targets are informational (Inkbird controls temperature only). Use a spunding valve/regulator to match the profile.
        </p>
      </template>
    </CardContent>
  </Card>
</template>
