<script setup lang="ts">
/**
 * The "Create / Edit Water Profile" dialog. Extracted from
 * pages/profiles/water.vue (#66); the form object is the page's, so the
 * inputs write straight into it, and submitting asks the page to save.
 */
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
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { Textarea } from '@/components/ui/textarea'
import type { WaterProfileForm } from '@/composables/waterProfilePage'

const open = defineModel<boolean>('open', { default: false })
defineProps<{
  form: WaterProfileForm
  isEditing: boolean
  saving: boolean
  /** Why the last save was refused, said here rather than in the table's
   *  place (#626). */
  error?: string | null
}>()
const emit = defineEmits<{ save: [] }>()
</script>

<template>
  <!-- Create/Edit Dialog -->
  <Dialog v-model:open="open">
    <DialogContent class="max-w-2xl max-h-[80vh] overflow-y-auto">
      <DialogHeader>
        <DialogTitle
          >{{ isEditing ? 'Edit' : 'Create' }} Water Profile</DialogTitle
        >
        <DialogDescription>
          {{ isEditing ? 'Update' : 'Add' }} water chemistry profile for
          brewing calculations
        </DialogDescription>
      </DialogHeader>

      <form class="space-y-4" @submit.prevent="emit('save')">
        <!-- Basic Information -->
        <div class="space-y-4">
          <div class="grid grid-cols-2 gap-4">
            <div class="space-y-2">
              <Label for="name">Profile Name*</Label>
              <Input id="name" v-model="form.name" required />
            </div>
            <div class="space-y-2">
              <Label for="profile_type">Profile Type*</Label>
              <Select v-model="form.profile_type" required>
                <SelectTrigger>
                  <SelectValue placeholder="Select type" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="source">Source Water</SelectItem>
                  <SelectItem value="target">Target Profile</SelectItem>
                </SelectContent>
              </Select>
            </div>
          </div>
        </div>

        <!-- Ion Concentrations -->
        <div class="space-y-4">
          <!-- Each ion is required: the server keeps a number for every one,
               so an empty box would be refused. 0 is "none". -->
          <h3 class="font-semibold">Ion Concentrations (ppm)</h3>
          <div class="grid grid-cols-2 gap-4">
            <div class="space-y-2">
              <Label for="calcium">Calcium (Ca²⁺)</Label>
              <Input
                id="calcium"
                v-model.number="form.calcium"
                type="number"
                step="0.1"
                min="0"
                required
              />
            </div>
            <div class="space-y-2">
              <Label for="magnesium">Magnesium (Mg²⁺)</Label>
              <Input
                id="magnesium"
                v-model.number="form.magnesium"
                type="number"
                step="0.1"
                min="0"
                required
              />
            </div>
            <div class="space-y-2">
              <Label for="sodium">Sodium (Na⁺)</Label>
              <Input
                id="sodium"
                v-model.number="form.sodium"
                type="number"
                step="0.1"
                min="0"
                required
              />
            </div>
            <div class="space-y-2">
              <Label for="chloride">Chloride (Cl⁻)</Label>
              <Input
                id="chloride"
                v-model.number="form.chloride"
                type="number"
                step="0.1"
                min="0"
                required
              />
            </div>
            <div class="space-y-2">
              <Label for="sulfate">Sulfate (SO₄²⁻)</Label>
              <Input
                id="sulfate"
                v-model.number="form.sulfate"
                type="number"
                step="0.1"
                min="0"
                required
              />
            </div>
            <div class="space-y-2">
              <Label for="bicarbonate">Bicarbonate (HCO₃⁻)</Label>
              <Input
                id="bicarbonate"
                v-model.number="form.bicarbonate"
                type="number"
                step="0.1"
                min="0"
                required
              />
            </div>
          </div>
        </div>

        <!-- Optional Fields -->
        <div class="space-y-4">
          <h3 class="font-semibold">Additional Information</h3>
          <div class="grid grid-cols-2 gap-4">
            <div class="space-y-2">
              <Label for="ph">pH</Label>
              <Input
                id="ph"
                v-model.number="form.ph"
                type="number"
                step="0.1"
                min="0"
              />
            </div>
            <div class="space-y-2">
              <Label for="alkalinity">Alkalinity (ppm as CaCO₃)</Label>
              <Input
                id="alkalinity"
                v-model.number="form.total_alkalinity"
                type="number"
                step="0.1"
                min="0"
              />
            </div>
            <div class="space-y-2">
              <Label for="style_category">Style Category</Label>
              <Input
                id="style_category"
                v-model="form.style_category"
                placeholder="e.g., IPA, Stout"
              />
            </div>
          </div>
        </div>

        <!-- Notes -->
        <div class="space-y-2">
          <Label for="notes">Notes</Label>
          <Textarea
            id="notes"
            v-model="form.notes"
            rows="3"
            placeholder="Brewing notes, recommendations..."
          />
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
          <Button type="button" variant="outline" @click="open = false"
            >Cancel</Button
          >
          <Button type="submit" :disabled="saving">
            <Icon v-if="saving" name="lucide:loader-circle" class="mr-2 h-4 w-4 animate-spin" />
            {{ isEditing ? 'Update' : 'Create' }}
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  </Dialog>
</template>
