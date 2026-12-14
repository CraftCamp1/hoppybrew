<template>
  <SelectItem
    :value="key"
    :class="
      cn(
        'pointer-coarse:min-h-10 relative flex w-full cursor-default select-none items-center rounded-sm py-1.5 pl-8 pr-2 text-sm outline-none focus:bg-accent focus:text-accent-foreground data-[disabled]:pointer-events-none data-[disabled]:opacity-50',
        className
      )
    "
    v-bind="$attrs"
  >
    <span class="absolute left-2 flex h-3.5 w-3.5 items-center justify-center">
      <SelectItemIndicator>
        <Icon name="lucide:check" class="h-4 w-4" />
      </SelectItemIndicator>
    </span>

    <SelectItemText>
      <slot />
    </SelectItemText>
  </SelectItem>
</template>

<script setup lang="ts">
import { computed, inject, watchEffect } from 'vue'
import { SelectItem, SelectItemIndicator, SelectItemText } from 'radix-vue'
import { cn } from '~/lib/utils'
import { SELECT_VALUE_REGISTRY, toSelectKey } from './selectValue'

interface Props {
  value: string | number
  className?: string
}

const props = defineProps<Props>()

// radix matches strings only; the Select keeps the real value so a pick is
// emitted as a number when this item's value is one (#589).
const key = computed(() => toSelectKey(props.value))

const registry = inject(SELECT_VALUE_REGISTRY, null)
watchEffect((onCleanup) => {
  if (registry) onCleanup(registry.register(props.value))
})
</script>
