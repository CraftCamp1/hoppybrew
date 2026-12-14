<script setup lang="ts">
/**
 * "New Profile" and its "Create Equipment Profile" dialog. Extracted from
 * pages/profiles/equipment/index.vue (#66); the form object is the page's,
 * so the inputs write straight into it.
 */
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Separator } from '@/components/ui/separator'
import { Textarea } from '@/components/ui/textarea'
import type { EquipmentProfileRow } from '@/composables/equipmentProfilePage'

const open = defineModel<boolean>('open', { default: false })
// `error`: why the last create was refused, shown here rather than in the
// list's place (#626).
defineProps<{
  form: Partial<EquipmentProfileRow>
  error?: string | null
}>()
const emit = defineEmits<{ create: [] }>()
</script>

<template>
  <Dialog v-model:open="open">
    <DialogTrigger as-child>
      <Button class="flex items-center gap-2">
        <Icon name="lucide:plus" class="h-4 w-4" />
        New Profile
      </Button>
    </DialogTrigger>
    <!-- `sm:max-w-…`, not a bare `max-w-4xl`: the shared dialog's own
         `max-w-lg` comes later in the stylesheet than `max-w-2xl` and
         wider, so the bare class had no effect and this form's three- and
         four-column rows were squeezed into 512px. See
         test/components/DialogDesktopWidth.spec.ts. -->
    <DialogContent class="sm:max-w-[min(56rem,calc(100vw-2rem))] max-h-[90vh] overflow-y-auto">
      <DialogHeader>
        <DialogTitle>Create Equipment Profile</DialogTitle>
        <DialogDescription>
          Set up a new brewing equipment configuration
        </DialogDescription>
      </DialogHeader>

      <div class="grid gap-6">
        <!-- Basic Information -->
        <div class="space-y-4">
          <h3 class="text-lg font-medium flex items-center gap-2">
            <Icon name="lucide:beaker" class="h-5 w-5" />
            Basic Information
          </h3>

          <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <Label for="new-name">Equipment Name</Label>
              <Input
                id="new-name"
                v-model="form.name"
                placeholder="e.g., 65 L all-in-one"
              />
            </div>

            <div>
              <Label for="new-version">Version</Label>
              <!-- A whole number: the API takes an integer, and the old
                   "e.g., v1.0" placeholder invited a 422 (#626). -->
              <Input
                id="new-version"
                v-model.number="form.version"
                type="number"
                inputmode="numeric"
                min="1"
                step="1"
                placeholder="e.g., 1"
              />
            </div>
          </div>

          <div>
            <!-- Saved as the profile's notes: there is no separate
                 description field, and a "description" key was dropped
                 unsaved (now a 422, #430). -->
            <Label for="new-notes">Description</Label>
            <Textarea
              id="new-notes"
              v-model="form.notes"
              placeholder="Brief description of this equipment setup"
              rows="3"
            />
          </div>
        </div>

        <Separator />

        <!-- Volume Management -->
        <div class="space-y-4">
          <h3 class="text-lg font-medium flex items-center gap-2">
            <Icon name="lucide:flask-conical" class="h-5 w-5" />
            Volume Management
          </h3>

          <div class="grid grid-cols-1 md:grid-cols-3 gap-4">
            <!--
              Capacity, not batch size (#451). The form used to ask for a
              batch size and a boil size here, which is why this page had
              40 copies of 5 pots: both belong to the recipe.
            -->
            <div>
              <Label for="new-max-volume">Holds up to (L)</Label>
              <Input
                id="new-max-volume"
                v-model.number="form.max_volume"
                type="number"
                step="0.1"
                placeholder="e.g. 70"
              />
              <p class="text-xs text-muted-foreground mt-1">
                How much the vessel holds. Leave it empty if you do not
                know -- the batch size you brew is set on the recipe.
              </p>
            </div>

            <div>
              <Label for="new-tun-volume">Tun Volume (L)</Label>
              <Input
                id="new-tun-volume"
                v-model.number="form.tun_volume"
                type="number"
                step="0.1"
              />
            </div>
          </div>
        </div>

        <Separator />

        <!-- Loss Calculations -->
        <div class="space-y-4">
          <h3 class="text-lg font-medium flex items-center gap-2">
            <Icon name="lucide:droplets" class="h-5 w-5" />
            Loss Calculations
          </h3>

          <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
            <div>
              <Label for="new-trub-loss">Trub/Chiller Loss (L)</Label>
              <Input
                id="new-trub-loss"
                v-model.number="form.trub_chiller_loss"
                type="number"
                step="0.1"
              />
            </div>

            <div>
              <Label for="new-lauter-deadspace">Lauter Deadspace (L)</Label>
              <Input
                id="new-lauter-deadspace"
                v-model.number="form.lauter_deadspace"
                type="number"
                step="0.1"
              />
            </div>

            <div>
              <Label for="new-top-up-water">Top-up Water (L)</Label>
              <Input
                id="new-top-up-water"
                v-model.number="form.top_up_water"
                type="number"
                step="0.1"
              />
            </div>

            <div>
              <Label for="new-top-up-kettle">Top-up Kettle (L)</Label>
              <Input
                id="new-top-up-kettle"
                v-model.number="form.top_up_kettle"
                type="number"
                step="0.1"
              />
            </div>
          </div>
        </div>

        <Separator />

        <!-- Efficiency & Advanced -->
        <div class="space-y-4">
          <h3 class="text-lg font-medium flex items-center gap-2">
            <Icon name="lucide:gauge" class="h-5 w-5" />
            Efficiency & Advanced Settings
          </h3>

          <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
            <div>
              <Label for="new-hop-util">Hop Utilization (%)</Label>
              <Input
                id="new-hop-util"
                v-model.number="form.hop_utilization"
                type="number"
                step="0.1"
              />
            </div>

            <div>
              <Label for="new-evap-rate">Evaporation Rate (%/hr)</Label>
              <Input
                id="new-evap-rate"
                v-model.number="form.evap_rate"
                type="number"
                step="0.1"
              />
            </div>

            <div class="flex items-center space-x-2 pt-6">
              <Checkbox
                id="new-calc-boil"
                v-model:checked="form.calc_boil_volume"
              />
              <Label for="new-calc-boil">Calculate boil volume</Label>
            </div>
          </div>
        </div>
      </div>

      <p
        v-if="error"
        role="alert"
        data-testid="dialog-error"
        class="text-sm text-destructive"
      >
        {{ error }}
      </p>

      <DialogFooter>
        <Button variant="outline" @click="open = false">
          Cancel
        </Button>
        <Button :disabled="!form.name" @click="emit('create')">
          Create Profile
        </Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>
