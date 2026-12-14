/**
 * The boil schedule: the boil hops and boil miscs with a time, latest first,
 * grouped by minute. Moved out of `useBatchIngredientRows.ts` (#66).
 */
import { computed, type ComputedRef } from 'vue'
import type { BoilScheduleGroup, BoilScheduleItem, HopPlanningRow, MiscPlanningRow } from './types'

export function boilSchedule(
  boilHops: ComputedRef<HopPlanningRow[]>,
  miscs: ComputedRef<MiscPlanningRow[]>
) {
  const boilScheduleItems = computed<BoilScheduleItem[]>(() => {
    const items: BoilScheduleItem[] = []

    boilHops.value.forEach((hop) => {
      if (hop.time == null) return
      items.push({
        kind: 'hop',
        time: Number(hop.time),
        tooltip: `${hop.name} ${hop.amount}g`,
      })
    })

    miscs.value.forEach((misc) => {
      const use = String(misc.use || '').toLowerCase()
      if (use !== 'boil' || misc.time == null) return
      items.push({
        kind: 'misc',
        time: Number(misc.time),
        tooltip: `${misc.name} ${misc.amount}${misc.unit}`,
      })
    })

    return items
      .filter((i) => Number.isFinite(i.time) && i.time >= 0)
      .sort((a, b) => b.time - a.time)
  })

  const boilScheduleGroups = computed<BoilScheduleGroup[]>(() => {
    const groups = new Map<number, BoilScheduleItem[]>()
    for (const item of boilScheduleItems.value) {
      const time = item.time
      const existing = groups.get(time) || []
      existing.push(item)
      groups.set(time, existing)
    }
    return Array.from(groups.entries())
      .sort((a, b) => b[0] - a[0])
      .map(([time, items]) => ({ time, items }))
  })

  return { boilScheduleGroups }
}
