<script setup lang="ts">
/** Is this flavour meant to be there? An icon and words, with colour on top. */
import { Icon } from '#components'
import { VERDICTS, type FlavourVerdict } from '@/lib/flavours'

defineProps<{ verdict: FlavourVerdict }>()

const TONE: Record<FlavourVerdict, string> = {
  welcome: 'border-good/40 bg-good/10 text-foreground',
  depends: 'border-warn/40 bg-warn/10 text-foreground',
  fault: 'border-bad/40 bg-bad/10 text-foreground',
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
