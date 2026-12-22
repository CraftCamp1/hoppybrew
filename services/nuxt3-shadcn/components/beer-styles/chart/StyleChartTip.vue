<script setup lang="ts">
/**
 * The chart's one tooltip. It listens on the whole chart and shows the
 * `data-tip` text of whatever the mouse is on, so several hundred bars and
 * marks need no tooltip component each. Mouse only: a finger has the row's
 * details, and everything said here is in them too.
 */
const props = defineProps<{ chart: HTMLElement | null }>()

const tip = ref<{ title: string; more: string; left: number; top: number; below: boolean } | null>(null)
/** Half the widest tooltip, to keep it on the screen. */
const HALF_WIDTH = 130

function show(event: PointerEvent) {
  const mark = event.pointerType === 'mouse' ? (event.target as Element).closest<HTMLElement>('[data-tip]') : null
  if (!mark) {
    tip.value = null
    return
  }
  const box = mark.getBoundingClientRect()
  const middle = box.left + box.width / 2
  const below = box.top < 80
  tip.value = {
    title: mark.dataset.tip ?? '',
    more: mark.dataset.tipMore ?? '',
    left: Math.max(HALF_WIDTH, Math.min(window.innerWidth - HALF_WIDTH, middle)),
    top: below ? box.bottom + 4 : box.top - 4,
    below,
  }
}
const hide = () => {
  tip.value = null
}

watch(
  () => props.chart,
  (chart, before) => {
    before?.removeEventListener('pointerover', show)
    before?.removeEventListener('pointerleave', hide)
    chart?.addEventListener('pointerover', show)
    chart?.addEventListener('pointerleave', hide)
  },
  { immediate: true }
)
onMounted(() => window.addEventListener('scroll', hide, { passive: true }))
onBeforeUnmount(() => window.removeEventListener('scroll', hide))
</script>

<template>
  <div
    v-if="tip"
    class="pointer-events-none fixed z-50 w-max max-w-[260px] -translate-x-1/2 rounded-md border bg-popover px-3 py-1.5 text-sm text-popover-foreground shadow-md"
    :class="tip.below ? '' : '-translate-y-full'"
    :style="{ left: `${tip.left}px`, top: `${tip.top}px` }"
    aria-hidden="true"
    data-testid="style-chart-tip"
  >
    <p class="font-medium">{{ tip.title }}</p>
    <p v-if="tip.more" class="text-xs text-muted-foreground">{{ tip.more }}</p>
  </div>
</template>
