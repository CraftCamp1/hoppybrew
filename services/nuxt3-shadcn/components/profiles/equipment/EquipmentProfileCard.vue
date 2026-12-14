<script setup lang="ts">
/**
 * One equipment profile's card: what the pot holds, its losses, and what the
 * brews on it measured. Extracted from pages/profiles/equipment/index.vue
 * (#66); the buttons only say which action was asked for.
 *
 * Measured, offered, never overwritten (#457): where a figure the brews on
 * this gear measured differs from the one typed into the profile, the card
 * offers it with a "Use measured" button and asks once more before sending
 * `apply-measured`. The page saves only that one field.
 */
import { computed, ref } from 'vue'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import {
  equipmentMeasuredRows,
  hasEquipmentMeasurements,
  measuredSuggestions,
  type MeasuredSuggestion,
} from '@/composables/brewVolumes'
import {
  equipmentEstimatedEfficiency,
  equipmentLitres as litres,
  equipmentPercent as percent,
  equipmentUsableVolume,
  type EquipmentProfileRow,
} from '@/composables/equipmentProfilePage'

const props = defineProps<{ equipmentItem: EquipmentProfileRow }>()
const emit = defineEmits<{
  duplicate: [item: EquipmentProfileRow]
  edit: [item: EquipmentProfileRow]
  delete: [item: EquipmentProfileRow]
  'apply-measured': [item: EquipmentProfileRow, suggestion: MeasuredSuggestion]
}>()

const suggestions = computed(() => measuredSuggestions(props.equipmentItem))
/** The suggestion waiting for its "Set it", if any. */
const confirming = ref<string | null>(null)

function apply(suggestion: MeasuredSuggestion) {
  confirming.value = null
  emit('apply-measured', props.equipmentItem, suggestion)
}
</script>

<template>
  <Card class="hover:shadow-lg transition-shadow">
    <CardHeader>
      <div class="flex justify-between items-start">
        <div>
          <CardTitle class="flex items-center gap-2">
            {{ equipmentItem.name }}
            <Badge v-if="equipmentItem.version" variant="secondary">
              v{{ equipmentItem.version }}
            </Badge>
          </CardTitle>
          <CardDescription v-if="equipmentItem.notes">
            {{ equipmentItem.notes }}
          </CardDescription>
        </div>

        <div class="flex gap-1">
          <Button
            variant="ghost"
            size="sm"
            title="Duplicate"
            @click="emit('duplicate', equipmentItem)"
          >
            <Icon name="lucide:copy" class="h-3 w-3" />
          </Button>
          <Button
            variant="ghost"
            size="sm"
            title="Edit"
            @click="emit('edit', equipmentItem)"
          >
            <Icon name="lucide:pen-line" class="h-3 w-3" />
          </Button>
          <Button
            variant="ghost"
            size="sm"
            title="Delete"
            @click="emit('delete', equipmentItem)"
          >
            <Icon name="lucide:trash" class="h-3 w-3 text-destructive" />
          </Button>
        </div>
      </div>
    </CardHeader>

    <CardContent class="space-y-4">
      <!--
        What the pot is, not what you brew in it (#451). Batch size and
        boil size used to be the first two tiles here, and they are the
        reason this page listed 40 near-identical copies of five kettles:
        they belong to the recipe.
      -->
      <div class="grid grid-cols-2 gap-4 text-sm">
        <div>
          <div class="text-muted-foreground">Holds up to</div>
          <div class="font-medium" data-testid="equipment-capacity">
            {{ litres(equipmentItem.max_volume) }}
          </div>
        </div>
        <div>
          <div class="text-muted-foreground">Usable per brew</div>
          <div class="font-medium">
            {{ litres(equipmentUsableVolume(equipmentItem)) }}
          </div>
        </div>
        <div>
          <div class="text-muted-foreground">Mash tun</div>
          <div class="font-medium">
            {{ litres(equipmentItem.tun_volume) }}
          </div>
        </div>
        <div>
          <div class="text-muted-foreground">Est. Efficiency</div>
          <div class="font-medium">
            {{ equipmentEstimatedEfficiency(equipmentItem).toFixed(1) }}%
          </div>
        </div>
      </div>

      <!-- Loss Summary -->
      <div class="pt-2 border-t">
        <div class="text-sm text-muted-foreground mb-2">Loss Profile</div>
        <div class="grid grid-cols-2 gap-2 text-xs">
          <!--
            `litres()` rather than a bare `{{ value }}L`: a null rendered
            "Deadspace: L", which is neither a number nor an admission
            that there is not one.
          -->
          <div>Trub/Chiller: {{ litres(equipmentItem.trub_chiller_loss) }}</div>
          <div>Deadspace: {{ litres(equipmentItem.lauter_deadspace) }}</div>
          <div>
            Hop Utilization:
            {{ percent(equipmentItem.hop_utilization) }}
          </div>
          <div>Evaporation: {{ percent(equipmentItem.evap_rate, '/hr') }}</div>
        </div>
      </div>

      <!--
        Measured, not typed in (#457). The figures above are what someone
        entered (or what an import said: 0 %/hr evaporation on every
        profile); these are what the brew-day volumes of the brews on this
        gear add up to, with how many brews each one rests on.
      -->
      <div class="pt-2 border-t" data-testid="equipment-measured">
        <div class="text-sm text-muted-foreground mb-2">Measured on brew days</div>
        <p
          v-if="!hasEquipmentMeasurements(equipmentItem.measured_from_brews)"
          class="text-xs text-muted-foreground"
        >
          Not measured yet. Record the volumes on a batch brewed on this
          gear and the real evaporation, losses and efficiency show up here.
        </p>
        <dl v-else class="space-y-1 text-xs">
          <div
            v-for="row in equipmentMeasuredRows(equipmentItem.measured_from_brews)"
            :key="row.key"
            class="flex items-baseline justify-between gap-3"
          >
            <dt class="min-w-0">{{ row.label }}</dt>
            <dd class="shrink-0 text-right">
              <span v-if="row.value" class="font-medium tabular-nums">{{ row.value }}</span>
              <span class="text-muted-foreground" :class="row.value ? 'ml-1' : 'italic'">{{
                row.basis
              }}</span>
            </dd>
          </div>
        </dl>

        <!-- The measured figures that differ from the typed ones, offered. -->
        <div
          v-if="suggestions.length"
          class="mt-3 space-y-2"
          data-testid="equipment-suggestions"
        >
          <p class="text-xs text-muted-foreground">
            Your brews measured something different from what this profile
            says. The batch planner already plans with the measured figures;
            copy one across to make it the profile's own setting too.
          </p>
          <div
            v-for="s in suggestions"
            :key="s.field"
            class="rounded-md border p-2 text-xs"
            :data-testid="`equipment-suggestion-${s.field}`"
          >
            <div class="flex flex-wrap items-baseline justify-between gap-x-3">
              <span class="font-medium">{{ s.label }}</span>
              <span class="tabular-nums">
                {{ s.measured }}
                <span class="text-muted-foreground">{{ s.basis }}</span>
              </span>
            </div>
            <p class="text-muted-foreground">Profile says {{ s.current }}.</p>
            <div v-if="confirming === s.field" class="mt-2 space-y-2">
              <p>Set {{ s.label.toLowerCase() }} to {{ s.measured }} on this profile?</p>
              <div class="flex gap-2">
                <Button
                  size="sm"
                  class="h-10 flex-1 sm:flex-none"
                  :data-testid="`equipment-suggestion-confirm-${s.field}`"
                  @click="apply(s)"
                >
                  Set it
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  class="h-10 flex-1 sm:flex-none"
                  @click="confirming = null"
                >
                  Cancel
                </Button>
              </div>
            </div>
            <Button
              v-else
              variant="outline"
              size="sm"
              class="mt-2 h-10 w-full sm:w-auto"
              :data-testid="`equipment-suggestion-use-${s.field}`"
              @click="confirming = s.field"
            >
              Use measured
            </Button>
          </div>
        </div>
      </div>
    </CardContent>
  </Card>
</template>
