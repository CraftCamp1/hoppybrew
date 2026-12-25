<script setup lang="ts">
/**
 * What a shop charges for a parcel, in the shop's own currency. "Make it mine"
 * adds it when it compares shops. Every change goes out as a new value; one
 * that cannot be stored says why and holds the save back (`problem`).
 */
import { computed, reactive, watch } from 'vue'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { deliveryDraft, deliveryOf, deliveryProblem } from '@/lib/makeItMine/delivery'
import type { Delivery } from '@/lib/makeItMine/types'

const props = defineProps<{ currency: string }>()
const delivery = defineModel<Delivery | null | undefined>({ required: true })
const problem = defineModel<string | null>('problem', { default: null })

const draft = reactive(deliveryDraft(delivery.value))
const wrong = computed(() => deliveryProblem(draft))

watch(draft, () => {
  problem.value = wrong.value
  if (!wrong.value) delivery.value = deliveryOf(draft)
})
</script>

<template>
  <fieldset class="space-y-2" data-testid="supplier-delivery">
    <legend class="text-sm font-medium">Delivery to you</legend>
    <p class="text-xs text-muted-foreground">
      What the shop charges for a parcel. One price without a weight is the same for every parcel.
    </p>
    <div v-for="(row, index) in draft.rows" :key="index" class="flex items-center gap-2 text-sm">
      <span class="shrink-0 text-muted-foreground">Up to</span>
      <Input v-model="row.weight" inputmode="decimal" autocomplete="off" class="h-10 min-w-0" placeholder="any" :aria-label="`Weight ${index + 1}, in kg`" />
      <span class="shrink-0 text-muted-foreground">kg</span>
      <Input v-model="row.price" inputmode="decimal" autocomplete="off" class="h-10 min-w-0" :aria-label="`Price ${index + 1}, in ${props.currency}`" />
      <span class="shrink-0 text-muted-foreground">{{ props.currency }}</span>
      <Button
        type="button" variant="ghost" size="icon" class="h-10 w-10 shrink-0" :aria-label="`Remove price ${index + 1}`"
        @click="draft.rows.splice(index, 1)">
        <Icon name="lucide:x" class="h-4 w-4" />
      </Button>
    </div>
    <Button
      type="button" variant="outline" size="sm" class="pointer-coarse:min-h-10" data-testid="supplier-delivery-add"
      @click="draft.rows.push({ weight: '', price: '' })">
      <Icon name="lucide:plus" class="mr-2 h-4 w-4" />
      Add a weight
    </Button>
    <div class="grid grid-cols-2 gap-4 pt-1">
      <div class="space-y-1">
        <Label for="delivery-free-from">Free from ({{ props.currency }})</Label>
        <Input id="delivery-free-from" v-model="draft.freeFrom" inputmode="decimal" autocomplete="off" placeholder="never" />
      </div>
      <div class="space-y-1">
        <Label for="delivery-malt-max">Most malt in a parcel (kg)</Label>
        <Input id="delivery-malt-max" v-model="draft.maltMax" inputmode="decimal" autocomplete="off" placeholder="no limit" />
      </div>
    </div>
    <p v-if="wrong" class="text-sm text-bad" role="alert" data-testid="supplier-delivery-problem">{{ wrong }}</p>
  </fieldset>
</template>
