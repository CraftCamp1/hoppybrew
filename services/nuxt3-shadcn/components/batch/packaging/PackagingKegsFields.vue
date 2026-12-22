<script setup lang="ts">
/**
 * The kegs of a kegged batch, one by one: how big each is and how much went
 * into it (`batch_kegs`). Optional: with none listed the packaged volume is
 * the one typed figure it always was.
 *
 * Listing them matters when they are not equally full. A keg with less in it
 * carbonates sooner, so the conditioning page then follows each keg on its
 * own and the Trend draws one curve per fill level.
 *
 * Holds no state, like the other field groups: the rows live in the sheet
 * (`usePackagingSheet`) and the rules in `composables/packagingSheet.ts`.
 * "Add keg" copies the last keg's size and starts it full, so three equal
 * kegs are three taps; Full, three quarters and half answer "how much?"
 * without typing.
 */
import { Icon } from '#components'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import {
  PACKAGING_KEG_FILLS,
  packagingHasKegs,
  packagingKegFill,
  packagingKegIsFilled,
  packagingKegOverfull,
  packagingKegResize,
  packagingKegsSummary,
  packagingNewKeg,
  type PackagingForm,
  type PackagingKegRow,
  type PackagingNumberInput,
} from '@/composables/packagingSheet'

const props = defineProps<{
  form: PackagingForm
  kegs: PackagingKegRow[]
}>()

// The sheet's own rows, edited in place as the boxes edit `raw`.
function addKeg() {
  props.kegs.push(packagingNewKeg(props.kegs))
}

function removeKeg(index: number) {
  props.kegs.splice(index, 1)
}

function resize(keg: PackagingKegRow, value: string | number) {
  packagingKegResize(keg, value === '' ? '' : (Number(value) as PackagingNumberInput))
}
</script>

<template>
  <div v-if="packagingHasKegs(form.package_type)" class="space-y-2" data-testid="pkg-kegs">
    <div class="flex items-baseline justify-between gap-2">
      <Label as="span">Kegs</Label>
      <span
        v-if="kegs.length"
        class="text-sm tabular-nums text-muted-foreground"
        data-testid="pkg-kegs-total"
      >
        {{ packagingKegsSummary(kegs) }}
      </span>
    </div>

    <ul v-if="kegs.length" class="space-y-2">
      <li
        v-for="(keg, index) in kegs"
        :key="index"
        class="rounded-md border p-2.5 space-y-2"
        :data-testid="`pkg-keg-${index}`"
      >
        <div class="flex items-center gap-2">
          <span class="shrink-0 text-sm font-medium">Keg {{ index + 1 }}</span>
          <Input
            v-model="keg.label"
            type="text"
            maxlength="64"
            class="h-9 min-w-0 flex-1"
            placeholder="Name (optional)"
            :aria-label="`Name of keg ${index + 1}`"
            :data-testid="`pkg-keg-label-${index}`"
          />
          <Button
            type="button"
            variant="ghost"
            size="icon"
            class="size-9 shrink-0 text-muted-foreground"
            :aria-label="`Remove keg ${index + 1}`"
            :data-testid="`pkg-keg-remove-${index}`"
            @click="removeKeg(index)"
          >
            <Icon name="mdi:delete" class="size-4" />
          </Button>
        </div>

        <div class="grid grid-cols-[1fr_1fr_auto] items-end gap-2">
          <div class="space-y-1">
            <Label :for="`pkg-keg-size-${index}`" class="text-xs">Size (L)</Label>
            <Input
              :id="`pkg-keg-size-${index}`"
              :model-value="keg.size_l"
              type="number"
              inputmode="decimal"
              step="0.1"
              min="0"
              class="h-11"
              @update:model-value="resize(keg, $event)"
            />
          </div>
          <div class="space-y-1">
            <Label :for="`pkg-keg-volume-${index}`" class="text-xs">In it (L)</Label>
            <Input
              :id="`pkg-keg-volume-${index}`"
              v-model="keg.volume_l"
              type="number"
              inputmode="decimal"
              step="0.1"
              min="0"
              class="h-11"
            />
          </div>
          <div class="flex gap-1" role="group" :aria-label="`How full keg ${index + 1} is`">
            <Button
              v-for="fill in PACKAGING_KEG_FILLS"
              :key="fill.share"
              type="button"
              size="sm"
              class="h-11 min-w-10 px-2"
              :variant="packagingKegIsFilled(keg, fill.share) ? 'default' : 'outline'"
              :aria-pressed="packagingKegIsFilled(keg, fill.share)"
              :title="fill.title"
              :aria-label="fill.title"
              :data-testid="`pkg-keg-fill-${index}-${fill.share}`"
              @click="keg.volume_l = packagingKegFill(keg.size_l, fill.share)"
            >
              {{ fill.label }}
            </Button>
          </div>
        </div>

        <p
          v-if="packagingKegOverfull(keg)"
          class="text-xs text-destructive"
          :data-testid="`pkg-keg-overfull-${index}`"
        >
          That is more than the keg holds.
        </p>
      </li>
    </ul>

    <Button
      type="button"
      variant="outline"
      class="h-11 w-full"
      data-testid="pkg-keg-add"
      @click="addKeg"
    >
      <Icon name="mdi:plus" class="mr-1 size-4" />
      {{ kegs.length ? 'Add another keg' : 'Add keg' }}
    </Button>

    <p class="text-xs text-muted-foreground">
      <template v-if="kegs.length">
        A keg with less in it carbonates sooner, so each keg gets its own
        estimate on the conditioning page.
      </template>
      <template v-else>
        Optional. List the kegs one by one when they are not equally full:
        each then gets its own carbonation estimate.
      </template>
    </p>
  </div>
</template>
