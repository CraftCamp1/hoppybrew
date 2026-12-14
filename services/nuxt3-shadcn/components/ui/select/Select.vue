<template>
  <SelectRoot v-bind="$attrs" :model-value="rootValue" @update:model-value="onPick">
    <slot />
  </SelectRoot>
</template>

<script setup lang="ts" generic="T extends SelectOptionValue">
import { computed, provide } from 'vue'
import { SelectRoot } from 'radix-vue'
import {
  SELECT_VALUE_REGISTRY,
  createSelectValueRegistry,
  fromSelectKey,
  toSelectKey,
  type SelectOptionValue,
} from './selectValue'

defineOptions({ inheritAttrs: false })

// The model may be a number (#589): radix gets its string, and a pick comes
// back in the picked item's own type (see selectValue.ts).
const props = defineProps<{
  modelValue?: T | null
}>()

const emit = defineEmits<{
  'update:modelValue': [value: T]
}>()

const registry = createSelectValueRegistry()
provide(SELECT_VALUE_REGISTRY, registry)

// undefined stays undefined so an unbound Select keeps radix's own state;
// null becomes '' (radix shows the placeholder for both).
const rootValue = computed(() => {
  const value = props.modelValue
  if (value === undefined) return undefined
  return value === null ? '' : toSelectKey(value)
})

function onPick(key: string) {
  emit('update:modelValue', fromSelectKey(key, registry, props.modelValue) as T)
}
</script>
