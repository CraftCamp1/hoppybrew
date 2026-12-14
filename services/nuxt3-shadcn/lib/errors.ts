/**
 * Reading a caught value (#239).
 *
 * `useUnknownInCatchVariables` is on, so `catch (e)` gives `unknown` and
 * `e.message` no longer compiles. The code it replaces was `catch (e: any)`
 * followed by `e.message || 'fallback'`; this reads the same `message` off
 * whatever was thrown -- an `Error`, an `ApiError`, fetch's `TypeError`, or a
 * plain `{ message }` object from a test double -- without the `any`.
 */

/** The thrown value's `message` when it has a non-empty one, else `fallback`. */
export function errorMessage(error: unknown, fallback: string): string {
  if (typeof error === 'object' && error !== null && 'message' in error) {
    const { message } = error
    if (typeof message === 'string' && message) return message
  }
  return fallback
}
