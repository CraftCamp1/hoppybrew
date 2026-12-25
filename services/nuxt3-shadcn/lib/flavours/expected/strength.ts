/**
 * From amounts to words.
 *
 * Taste and smell work in steps: it takes a few times more of something to
 * taste clearly stronger. So the amounts of several ingredients are added,
 * and each word starts at about three times the one before. The unit itself
 * means nothing outside this folder and is never shown.
 */
import type { Contribution, ExpectedFlavour, FlavourStrength } from './types'
import { tx } from '@/lib/translate'

/** The least amount for each word; under `hint`, nothing is expected. */
export const STRENGTH_FROM: Readonly<Record<FlavourStrength, number>> = { hint: 0.6, clear: 2, strong: 6 }

/** Weakest first. */
export const STRENGTHS: readonly FlavourStrength[] = ['hint', 'clear', 'strong']

/** 1, 2 or 3: how many bars, how far out. 0 when it is not there. */
export const strengthLevel = (strength: FlavourStrength | null): number => (strength ? STRENGTHS.indexOf(strength) + 1 : 0)

export const STRENGTH_LABEL: Readonly<Record<FlavourStrength, string>> = { hint: tx('A hint'), clear: tx('Clear##strength'), strong: tx('Strong') }

export function strengthOf(amount: number): FlavourStrength | null {
  // The sum of 0.2 and 0.4 is a hair over 0.6 or under it by chance.
  const rounded = Math.round(amount * 1000) / 1000
  for (const strength of [...STRENGTHS].reverse()) if (rounded >= STRENGTH_FROM[strength]) return strength
  return null
}

/** At most this many reasons for one flavour, and none that hardly counts. */
const MOST_REASONS = 3
const REASON_SHARE = 0.12

/** Add up what every ingredient gives, strongest flavour first. */
export function summarise(contributions: readonly Contribution[]): ExpectedFlavour[] {
  const byKey = new Map<string, Contribution[]>()
  for (const entry of contributions) byKey.set(entry.key, [...(byKey.get(entry.key) ?? []), entry])
  return [...byKey]
    .flatMap(([key, parts]) => {
      const total = parts.reduce((sum, part) => sum + part.amount, 0)
      const strength = strengthOf(total)
      if (!strength) return []
      const giving = parts.filter((part) => part.amount > 0).sort((a, b) => b.amount - a.amount)
      const reasons = [...new Set(giving.filter((part, i) => i === 0 || part.amount >= total * REASON_SHARE).map((part) => part.reason))]
      return [{ key, strength, reasons: reasons.slice(0, MOST_REASONS), total }]
    })
    .sort((a, b) => b.total - a.total)
    .map(({ key, strength, reasons }) => ({ key, strength, reasons }))
}
