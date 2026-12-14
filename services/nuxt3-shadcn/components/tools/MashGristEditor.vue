<script setup lang="ts">
/**
 * The grain bill on the Water Adjust tab, for the mash pH estimate (#429).
 * One weight used to stand in for it; pH is set by what the malts are.
 *
 * Extracted from pages/tools.vue (#66). The malts are edited in place through
 * `v-model:grist` (the same objects as before); adding and removing a malt is
 * the page's useWaterAdjustment, reached through `add` and `remove`.
 */
import { Input } from '~/components/ui/input'
import { Label } from '~/components/ui/label'
import { Button } from '~/components/ui/button'
import type { MashMalt } from '@/composables/useWaterAdjustment'

const grist = defineModel<MashMalt[]>('grist', { required: true })

const emit = defineEmits<{
  add: []
  remove: [index: number]
}>()
</script>

<template>
  <div class="space-y-2" data-testid="mash-grist">
    <p class="text-sm font-medium leading-none">
      Grain bill - for the mash pH estimate
    </p>
    <div
      v-for="(malt, index) in grist"
      :key="index"
      class="grid grid-cols-[1fr_5rem_5rem_auto] items-end gap-2"
    >
      <div class="space-y-1">
        <Label :for="`mashMaltName${index}`" class="text-xs"
          >Malt</Label
        >
        <Input
          :id="`mashMaltName${index}`"
          v-model="malt.name"
          type="text"
          placeholder="e.g. Crystal 150"
        />
      </div>
      <div class="space-y-1">
        <Label :for="`mashMaltWeight${index}`" class="text-xs"
          >kg</Label
        >
        <Input
          :id="`mashMaltWeight${index}`"
          v-model.number="malt.weight_kg"
          type="number"
          step="0.1"
          min="0"
        />
      </div>
      <div class="space-y-1">
        <Label :for="`mashMaltColour${index}`" class="text-xs"
          >EBC</Label
        >
        <Input
          :id="`mashMaltColour${index}`"
          v-model.number="malt.color"
          type="number"
          step="1"
          min="0"
        />
      </div>
      <Button
        type="button"
        variant="ghost"
        size="sm"
        :aria-label="`Remove malt ${index + 1}`"
        data-testid="mash-malt-remove"
        @click="emit('remove', index)"
      >
        Remove
      </Button>
    </div>
    <Button
      type="button"
      variant="outline"
      size="sm"
      data-testid="mash-malt-add"
      @click="emit('add')"
    >
      Add malt
    </Button>
    <p class="text-xs text-muted-foreground">
      The name matters: crystal, roasted, wheat and acidulated
      malts are told apart by it, and by colour when it says
      nothing.
    </p>
  </div>
</template>
