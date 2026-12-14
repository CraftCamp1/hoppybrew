<script setup lang="ts">
import { type HTMLAttributes, computed } from 'vue'
import { TabsList, type TabsListProps } from 'radix-vue'
import { cn } from '@/lib/utils'

const props = defineProps<TabsListProps & { class?: HTMLAttributes['class'] }>()

const delegatedProps = computed(() => {
  const { class: _, ...delegated } = props

  return delegated
})
</script>

<template>
  <TabsList
    v-bind="delegatedProps"
    :class="
      cn(
        // min-h-10 rather than h-10, and flex-wrap, because of GitHub #401:
        // ten triggers in a four-column grid is three rows, and a box pinned
        // to 40px drew the other two over the panel underneath it on a phone.
        // A single-row strip is unaffected -- it is already exactly 40px and
        // has nothing to wrap -- so this is the fix for every tab strip in the
        // app rather than only the one that was caught.
        'inline-flex min-h-10 flex-wrap items-center justify-center rounded-md bg-muted p-1 text-muted-foreground',
        props.class
      )
    "
  >
    <slot />
  </TabsList>
</template>
