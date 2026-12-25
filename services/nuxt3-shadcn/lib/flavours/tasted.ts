/**
 * A flavour as somebody tasted it: its key on the wheel, and how strong.
 * No Vue, no network.
 */
import { tx } from '@/lib/translate'
import { flavourName } from './index'

/** 1 a hint, 2 clear, 3 strong. */
export type FlavourStrength = 1 | 2 | 3

export interface TastedFlavour {
  /** On the wheel (`FLAVOURS`), or a key this version does not know. */
  key: string
  /** Null when the taster did not say. */
  strength: FlavourStrength | null
}

export const FLAVOUR_STRENGTHS: readonly { value: FlavourStrength; label: string }[] = [
  { value: 1, label: tx('Hint') },
  { value: 2, label: tx('Clear##strength') },
  { value: 3, label: tx('Strong') },
]

/** "strong", or null when it was not said. */
export const strengthWord = (strength: FlavourStrength | null): string | null =>
  FLAVOUR_STRENGTHS.find(({ value }) => value === strength)?.label.toLowerCase() ?? null

/** "Soap (strong)", or "Soap". */
export function tastedText({ key, strength }: TastedFlavour): string {
  const word = strengthWord(strength)
  return word ? `${flavourName(key)} (${word})` : flavourName(key)
}

/**
 * The flavours of a stored tasting, as far as they can be read: each key once,
 * in their order. A bare key, as in the batch's own `taste_flavours`, has no
 * strength. Anything else in the list is left out, never an error.
 */
export function readTastedFlavours(value: unknown): TastedFlavour[] {
  if (!Array.isArray(value)) return []
  const found = new Map<string, TastedFlavour>()
  for (const item of value) {
    const { key, strength } = (typeof item === 'string' ? { key: item } : item ?? {}) as Partial<TastedFlavour>
    if (typeof key !== 'string' || !key || found.has(key)) continue
    const known = FLAVOUR_STRENGTHS.some(({ value: one }) => one === strength)
    found.set(key, { key, strength: known ? strength! : null })
  }
  return [...found.values()]
}
