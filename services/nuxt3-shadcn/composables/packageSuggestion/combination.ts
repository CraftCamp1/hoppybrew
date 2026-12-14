/**
 * The cheapest set of packages that covers an amount.
 *
 * Internal to `composables/packageSuggestion`, which re-exports what callers
 * use (`EPSILON` is shared with it, and not re-exported). This folder is not
 * auto-imported by Nuxt (only the top level of `composables/` is). Moved out
 * of packageSuggestion.ts unchanged (#66).
 */

// ---------------------------------------------------------------------------
// The cheapest combination
// ---------------------------------------------------------------------------

export interface PackageOption {
  /** One package, in the order's unit. */
  size: number
  /** One package's price; null when unknown. */
  cost: number | null
}

export interface PackageCombination {
  /** How many of each option, in the order the options were given. */
  counts: number[]
  /** What the packages add up to, in the order's unit. */
  total: number
  /** What they cost; null when none of the options has a price. */
  cost: number | null
  /** How many packages. */
  packages: number
}

/** The search gives up after this many steps and keeps the best found. */
export const MAX_COMBINATION_STEPS = 20_000

/** Sizes and amounts closer than this are the same. */
export const EPSILON = 1e-9
const cents = (amount: number) => Math.round(amount * 100)

/**
 * The cheapest set of packages whose sizes add up to at least `need`.
 *
 * Ties on cost (to the cent) go to fewer packages, then to less left over.
 * Options without a price are ignored when any option has one; when none has,
 * the fewest packages win. A depth-first search over the options, largest
 * first, pruned by the best cost so far and bounded by `maxSteps` -- a
 * product comes in a handful of sizes, so it finishes long before that.
 *
 * Null when no option has a usable size. A `need` of 0 or less needs no
 * packages.
 */
export function cheapestCombination(
  options: readonly PackageOption[],
  need: number,
  maxSteps: number = MAX_COMBINATION_STEPS
): PackageCombination | null {
  const zero = options.map(() => 0)
  if (!(need > EPSILON)) return { counts: zero, total: 0, cost: 0, packages: 0 }

  const sized = options
    .map((option, index) => ({ ...option, index }))
    .filter((o) => Number.isFinite(o.size) && o.size > 0)
  if (sized.length === 0) return null

  const priced = sized.filter((o) => o.cost != null && Number.isFinite(o.cost) && o.cost >= 0)
  const hasPrices = priced.length > 0
  const usable = (hasPrices ? priced : sized).sort((a, b) => b.size - a.size)
  const costOf = (o: (typeof usable)[number]) => (hasPrices ? Number(o.cost) : 0)

  let best: { counts: number[]; total: number; cost: number; packages: number } | null = null
  let steps = 0
  const counts = usable.map(() => 0)

  const better = (cost: number, packages: number, total: number) => {
    if (!best) return true
    if (cents(cost) !== cents(best.cost)) return cents(cost) < cents(best.cost)
    if (packages !== best.packages) return packages < best.packages
    return total < best.total - EPSILON
  }

  const search = (i: number, total: number, cost: number, packages: number) => {
    if (steps++ > maxSteps) return
    if (total >= need - EPSILON) {
      if (better(cost, packages, total)) {
        best = { counts: [...counts], total, cost, packages }
      }
      return
    }
    if (i >= usable.length) return
    if (best && cents(cost) > cents(best.cost)) return
    if (best && cents(cost) === cents(best.cost) && packages >= best.packages) return

    const option = usable[i]
    const most = Math.ceil((need - total) / option.size - EPSILON)
    // The smallest size must close the gap by itself; larger ones may be skipped.
    const least = i === usable.length - 1 ? most : 0
    for (let k = most; k >= least; k--) {
      counts[i] = k
      search(i + 1, total + k * option.size, cost + k * costOf(option), packages + k)
    }
    counts[i] = 0
  }
  search(0, 0, 0, 0)

  if (!best) return null
  const found = best as { counts: number[]; total: number; cost: number; packages: number }
  const result = [...zero]
  usable.forEach((o, j) => {
    result[o.index] = found.counts[j]
  })
  return {
    counts: result,
    total: found.total,
    cost: hasPrices ? found.cost : null,
    packages: found.packages,
  }
}
