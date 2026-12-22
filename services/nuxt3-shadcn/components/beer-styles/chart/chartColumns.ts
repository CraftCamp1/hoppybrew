/**
 * The columns of the style chart, shared by a family's heading (which holds
 * the scales) and the rows under it, so the two always line up. On a phone the
 * name gets a line of its own and the two scales sit side by side below it.
 */
export const CHART_COLUMNS =
  'relative grid grid-cols-2 items-center gap-x-4 px-3 md:grid-cols-[minmax(9rem,15rem)_minmax(0,1fr)_minmax(0,1fr)_2.25rem]'

/** One figure's cell: the scale, and from a wide screen on its range in words. */
export const CHART_CELL = 'flex min-w-0 items-center gap-3'
export const CHART_VALUE = 'hidden w-[4.5rem] shrink-0 text-xs tabular-nums text-muted-foreground xl:block'

/** The hairlines at a scale's ticks, as the background of the scale. */
export const scaleLines = (ticks: number) => ({
  backgroundImage: 'linear-gradient(to right, hsl(var(--border)) 1px, transparent 1px)',
  backgroundSize: `${100 / (ticks - 1)}% 100%`,
})
