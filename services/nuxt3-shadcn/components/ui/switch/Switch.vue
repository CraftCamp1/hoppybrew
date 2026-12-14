<script setup lang="ts">
import { computed, type HTMLAttributes } from 'vue'
import { SwitchRoot, SwitchThumb } from 'radix-vue'
import { cn } from '@/lib/utils'

/**
 * shadcn-vue Switch on radix-vue (#591). The Active toggles on the suppliers
 * page and the product forms used <Switch> before the component existed, so
 * they rendered nothing.
 *
 * Bind it like radix's SwitchRoot, `v-model:checked` (what every caller
 * uses), or with a plain `v-model`; both events are emitted on a toggle.
 * Neither bound leaves the switch to keep its own state (`defaultChecked`).
 */
const props = withDefaults(
  defineProps<{
    checked?: boolean
    modelValue?: boolean
    defaultChecked?: boolean
    disabled?: boolean
    required?: boolean
    id?: string
    name?: string
    value?: string
    class?: HTMLAttributes['class']
  }>(),
  {
    // Not false: an unbound prop must stay undefined so radix knows whether
    // the switch is controlled.
    checked: undefined,
    modelValue: undefined,
    defaultChecked: false,
    id: undefined,
    name: undefined,
    value: undefined,
    class: undefined,
  }
)

const emit = defineEmits<{
  'update:checked': [value: boolean]
  'update:modelValue': [value: boolean]
}>()

const checked = computed(() => props.checked ?? props.modelValue)

function onToggle(value: boolean) {
  emit('update:checked', value)
  emit('update:modelValue', value)
}
</script>

<template>
  <!--
    On a touch screen the 24px-high track gets an invisible 40px-high hit area
    (#180): an ::after that reaches 8px above and below it. The switch keeps its
    size, so the form around it does not move.
  -->
  <SwitchRoot
    :id="id"
    :checked="checked"
    :default-checked="defaultChecked"
    :disabled="disabled"
    :required="required"
    :name="name"
    :value="value"
    :class="
      cn(
        'peer relative pointer-coarse:after:absolute pointer-coarse:after:-inset-y-2 pointer-coarse:after:inset-x-0 inline-flex h-6 w-11 shrink-0 cursor-pointer items-center rounded-full border-2 border-transparent transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-background disabled:cursor-not-allowed disabled:opacity-50 data-[state=checked]:bg-primary data-[state=unchecked]:bg-input',
        props.class
      )
    "
    @update:checked="onToggle"
  >
    <SwitchThumb
      class="pointer-events-none block h-5 w-5 rounded-full bg-background shadow-lg ring-0 transition-transform data-[state=checked]:translate-x-5 data-[state=unchecked]:translate-x-0"
    />
  </SwitchRoot>
</template>
