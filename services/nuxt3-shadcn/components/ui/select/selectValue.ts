import type { InjectionKey } from 'vue'

/**
 * Numeric values in the shared Select (#589).
 *
 * radix-vue's Select only knows strings and matches the selected item with
 * `===`. A Select bound to a number (a supplier id, a batch id) passed the
 * number to radix while every SelectItem passed `String(value)`, so `5` never
 * matched `"5"`: the trigger stayed blank after a pick and an edit form opened
 * with its current value hidden.
 *
 * The wrapper therefore hands radix strings on both sides and remembers what
 * each item really was, so a pick is emitted in the item's own type: callers
 * bound to numbers get numbers back, callers bound to strings get strings.
 */
export type SelectOptionValue = string | number

export interface SelectValueRegistry {
  register: (value: SelectOptionValue) => () => void
  lookup: (key: string) => SelectOptionValue | undefined
}

export const SELECT_VALUE_REGISTRY: InjectionKey<SelectValueRegistry> = Symbol('SelectValueRegistry')

/** The string radix sees for a value. */
export const toSelectKey = (value: SelectOptionValue): string => String(value)

export function createSelectValueRegistry(): SelectValueRegistry {
  const values = new Map<string, SelectOptionValue>()
  return {
    register(value) {
      const key = toSelectKey(value)
      values.set(key, value)
      return () => {
        if (values.get(key) === value) values.delete(key)
      }
    },
    lookup: (key) => values.get(key),
  }
}

/**
 * The value to emit for a key radix picked: the item's own value when the
 * item is known, else a number when the Select is bound to a number and the
 * key reads as one, else the key itself.
 */
export function fromSelectKey(
  key: string,
  registry: SelectValueRegistry,
  current: SelectOptionValue | null | undefined
): SelectOptionValue {
  const known = registry.lookup(key)
  if (known !== undefined) return known
  if (typeof current === 'number' && key.trim() !== '' && Number.isFinite(Number(key))) return Number(key)
  return key
}
