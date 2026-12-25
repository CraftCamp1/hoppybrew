<script setup lang="ts">
/**
 * The countries a shop delivers to. Until somebody changes it, it shows what
 * the app goes by (`lib/shops.ts`) and stores nothing.
 */
import { computed } from 'vue'
import { Label } from '@/components/ui/label'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { useHomeCountry } from '@/composables/useHomeCountry'
import { countryFlag, countryName, countryOptions } from '@/lib/countries'
import { deliveryCountries, type DeliveringShop } from '@/lib/shops'

const props = defineProps<{ shop: DeliveringShop }>()
const countries = defineModel<string[] | null | undefined>({ required: true })

const { home } = useHomeCountry()
const shown = computed(() => deliveryCountries({ ...props.shop, delivers_to: countries.value }, home.value))
const options = computed(() => countryOptions(home.value).filter(({ value }) => !shown.value.includes(value)))

const add = (code: unknown) => {
  if (typeof code === 'string' && code && !shown.value.includes(code)) countries.value = [...shown.value, code]
}
const remove = (code: string) => {
  countries.value = shown.value.filter((other) => other !== code)
}
</script>

<template>
  <div class="space-y-2" data-testid="supplier-delivers-to">
    <Label for="delivers-to-add">Delivers to</Label>
    <ul v-if="shown.length" class="flex flex-wrap gap-2">
      <li v-for="code in shown" :key="code" class="flex items-center rounded-md border bg-card pl-3 text-sm">
        {{ countryFlag(code) }} {{ countryName(code) }}
        <button
          type="button"
          class="flex h-10 w-10 items-center justify-center rounded-md text-muted-foreground hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          :aria-label="`Remove ${countryName(code)}`" @click="remove(code)">
          <Icon name="lucide:x" class="h-4 w-4" />
        </button>
      </li>
    </ul>
    <p v-else class="text-sm text-muted-foreground">It does not deliver.</p>
    <Select model-value="" @update:model-value="add">
      <SelectTrigger id="delivers-to-add" class="h-10"><SelectValue placeholder="Add a country" /></SelectTrigger>
      <SelectContent>
        <SelectItem v-for="option in options" :key="option.value" :value="option.value">{{ option.label }}</SelectItem>
      </SelectContent>
    </Select>
  </div>
</template>
