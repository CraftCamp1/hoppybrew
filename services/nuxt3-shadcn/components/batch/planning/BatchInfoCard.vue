<script setup lang="ts">
/**
 * The "Batch Information" card at the top of the planning phase: name,
 * number, brewer, the recipe the batch was made from, and the target size.
 *
 * Extracted from BatchPlanningPhase.vue (#66). Presentational: each edited
 * field is a `v-model`, and the parent decides when to write (`save-info` on
 * blur, `apply-scaling` / `reset-scaling` for the size).
 *
 * The size (#604): while a new size is typed the parent previews the amounts
 * at `scaleFactor`; leaving the box, or Enter, emits `apply-scaling`, which
 * saves the scaled amounts with the size. The button beside it cancels the
 * typed size instead.
 */
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'

defineProps<{
  /** The frozen recipe copy's name; empty when none is recorded. */
  recipeName: string
  /** The recipe copy's id, for the link out; absent hides the link. */
  recipeId?: number | string | null
  /** The selected equipment's capacity in litres, if any. */
  maxVolume?: number | null
  scaleFactor: number
  /** A scale is being saved: the size waits for the answer. */
  busy?: boolean
  /** A viewer: the size is shown, not edited (the API refuses the write). */
  readOnly?: boolean
}>()

/** Enter leaves the box, and leaving the box is the one thing that applies. */
const leaveBox = (event: Event) => {
  ;(event.target as HTMLInputElement | null)?.blur()
}

const batchName = defineModel<string>('batchName')
const batchNumber = defineModel<number>('batchNumber')
const brewer = defineModel<string>('brewer')
const targetBatchSize = defineModel<number>('targetBatchSize')

const emit = defineEmits<{
  'save-info': []
  'apply-scaling': []
  'reset-scaling': []
}>()
</script>

<template>
  <div>
    <Card>
    <CardHeader class="pb-3">
      <CardTitle class="flex items-center gap-2 text-base">
        <Icon name="lucide:info" class="h-4 w-4 text-muted-foreground" />
        Batch Information
      </CardTitle>
    </CardHeader>
    <CardContent class="pt-0">
      <div class="grid grid-cols-2 md:grid-cols-4 gap-4">
        <!-- Batch Name -->
        <div class="space-y-1">
          <Label for="batch_name" class="text-xs">Batch Name</Label>
          <Input
            id="batch_name"
            v-model="batchName"
            placeholder="Name"
            class="h-8 text-sm"
            @blur="emit('save-info')"
          />
        </div>

        <!-- Batch Number -->
        <div class="space-y-1">
          <Label for="batch_number" class="text-xs">Batch #</Label>
          <Input
            id="batch_number"
            v-model.number="batchNumber"
            type="number"
            min="1"
            placeholder="#"
            class="h-8 text-sm"
            @blur="emit('save-info')"
          />
        </div>

        <!-- Brewer -->
        <div class="space-y-1">
          <Label for="brewer" class="text-xs">Brewer</Label>
          <Input
            id="brewer"
            v-model="brewer"
            placeholder="Brewer"
            class="h-8 text-sm"
            @blur="emit('save-info')"
          />
        </div>

        <!--
          Recipe - spans 2 columns on mobile.

          Shown, not chosen (#403, T8). This was a dropdown of every recipe
          that emitted `recipe_id` on change, and `BatchUpdate` has never
          declared that key -- so picking a different recipe here returned
          200 and changed nothing at all.

          It is not a key to declare, either. A batch does not reference the
          recipe it was made from: `create_batch` freezes an `is_batch` copy
          of it, copies the ingredients into the four inventory tables and
          points the batch at the copy. Re-pointing `recipe_id` would leave
          the copy orphaned -- the bug the rest of this release exists to
          stop -- and leave the batch carrying another recipe's ingredients.
          Swapping the recipe under a batch would mean re-copying both, which
          is a feature and not a wiring; until someone asks for it, deleting
          the batch and making a new one is the honest route.

          So the control reads instead of pretending to write, and the link
          out to the recipe stays.
        -->
        <div class="space-y-1 col-span-2">
          <Label class="text-xs">Recipe</Label>
          <div class="flex items-center gap-2">
            <p
              data-testid="batch-recipe-name"
              class="flex-1 h-8 flex items-center text-sm truncate"
              :title="recipeName || undefined"
            >
              {{ recipeName || 'Not recorded' }}
            </p>
            <Button
              v-if="recipeId"
              variant="ghost"
              size="icon"
              class="h-8 w-8"
              as-child
            >
              <NuxtLink :to="`/recipes/${recipeId}`" target="_blank" title="View Recipe">
                <Icon name="lucide:external-link" class="h-4 w-4" />
              </NuxtLink>
            </Button>
          </div>
        </div>

        <!-- Batch Size & Scaling -->
        <div class="space-y-1 col-span-2">
          <Label class="text-xs flex items-center gap-1">
            Target Batch Size
            <Icon name="mdi:information-outline" class="h-3.5 w-3.5 text-muted-foreground/70" title="The volume you want to brew. Changing it scales the malt, hop and misc amounts and saves them with the size." />
          </Label>
          <div class="flex items-center gap-2">
            <div class="relative flex-1">
              <Input
                v-model.number="targetBatchSize"
                type="number"
                min="5"
                :max="maxVolume || 100"
                step="1"
                data-testid="target-batch-size"
                aria-label="Target batch size in litres"
                :disabled="busy || readOnly"
                class="h-8 text-sm pr-8"
                @blur="emit('apply-scaling')"
                @keydown.enter="leaveBox"
              />
              <span class="absolute right-2 top-1/2 -translate-y-1/2 text-xs text-muted-foreground">L</span>
            </div>
            <Badge v-if="scaleFactor !== 1" :variant="scaleFactor > 1 ? 'default' : 'secondary'" class="text-xs whitespace-nowrap">
              {{ scaleFactor > 1 ? '↑' : '↓' }} {{ (scaleFactor * 100).toFixed(0) }}%
            </Badge>
            <!-- `mousedown.prevent`: a press on a button takes the focus out
                 of the size box, and leaving the box applies the size. The
                 press is swallowed so the click can cancel instead. -->
            <Button
              v-if="scaleFactor !== 1"
              variant="outline"
              size="sm"
              class="h-8 text-xs"
              data-testid="cancel-scaling"
              title="Cancel: back to the saved size"
              aria-label="Cancel: back to the saved size"
              @mousedown.prevent
              @click="emit('reset-scaling')"
            >
              <Icon name="mdi:refresh" class="h-4 w-4" />
            </Button>
          </div>
          <p
            v-if="scaleFactor !== 1"
            data-testid="scale-preview-note"
            class="text-xs text-muted-foreground"
          >
            A preview. Leave the box or press Enter to save the malt, hop and misc amounts at this size.
          </p>
        </div>
      </div>
    </CardContent>
    </Card>
  </div>
</template>
