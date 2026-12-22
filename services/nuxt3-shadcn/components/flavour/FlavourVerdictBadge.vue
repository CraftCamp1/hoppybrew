<script setup lang="ts">
/** Is this flavour meant to be there? An icon and words, with colour on top. */
import { Icon } from '#components'
import { VERDICTS, type FlavourVerdict } from '@/lib/flavours'

defineProps<{ verdict: FlavourVerdict }>()

const TONE: Record<FlavourVerdict, string> = {
  welcome: 'border-green-300 bg-green-50 text-green-900 dark:border-green-800 dark:bg-green-900/30 dark:text-green-200',
  depends: 'border-amber-300 bg-amber-50 text-amber-900 dark:border-amber-800 dark:bg-amber-900/30 dark:text-amber-200',
  fault: 'border-red-300 bg-red-50 text-red-900 dark:border-red-800 dark:bg-red-900/30 dark:text-red-200',
}
</script>

<template>
  <span
    class="inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-full border px-2 py-0.5 text-xs font-medium"
    :class="TONE[verdict]"
    data-testid="flavour-verdict"
  >
    <Icon :name="VERDICTS[verdict].icon" class="h-3.5 w-3.5" aria-hidden="true" />
    {{ VERDICTS[verdict].label }}
  </span>
</template>
