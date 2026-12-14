/**
 * Keep only the newest reply when a live-updating panel fires overlapping
 * requests.
 *
 * The Tools priming panel and the packaging sheet both recalculate on every
 * keystroke behind a 300 ms debounce. A debounce thins the requests out; it
 * does not order the replies. Type "1", pause, type "9": two requests are in
 * flight, and if the first one is slower than the second the panel ends up
 * showing the answer for 1 L after the answer for 19 L has already been
 * rendered. The same applies when the form goes invalid while a request is
 * out -- the reply lands and refills a panel that should be blank.
 *
 * So each request takes a sequence number, and a reply is applied only if no
 * later reply has been applied already.
 *
 *   const latest = useLatestRequest()
 *   const { value, stale } = await latest.run(() => apiPost(...))
 *   if (stale) return            // a newer answer is already on screen
 *
 * `discardInFlight()` is the other half: call it when the inputs stop being
 * answerable, and every reply still in flight counts as stale.
 *
 * Not a composable in the Vue sense -- no reactive state, nothing to clean up
 * -- but it lives here so both callers share one implementation instead of
 * each growing its own counter.
 */
export interface LatestRequest {
  /**
   * Run `task`, and report whether its answer is still the newest one.
   *
   * `value` is always the task's own result, so a caller that wants to log a
   * discarded reply still can; `stale` is the question worth asking.
   *
   * `latest` answers a different question -- "is anything newer still out?" --
   * and it is the one a loading indicator needs.
   * Replies can arrive out of order, so a reply can be worth applying
   * (`stale: false`) while a newer request it will be overtaken by is still in
   * flight. Clearing a spinner on that reply makes the panel look settled
   * while it is about to change again. Only the request nothing newer has been
   * issued after reports `latest: true`.
   */
  run<T>(
    task: () => Promise<T>
  ): Promise<{ value: T; stale: boolean; latest: boolean }>
  /** Treat every request currently in flight as stale. */
  discardInFlight(): void
}

export function useLatestRequest(): LatestRequest {
  // The number handed to the most recently *issued* request, and the highest
  // number whose reply has been *applied*. A reply is stale exactly when
  // something at least as new has already been applied.
  let issued = 0
  let applied = 0

  return {
    async run<T>(task: () => Promise<T>) {
      const seq = ++issued
      const value = await task()
      const stale = applied >= seq
      if (!stale) applied = seq
      // `issued` can have moved on while this was out; when it has, the
      // request that moved it owns the loading state from here.
      return { value, stale, latest: issued === seq }
    },

    discardInFlight() {
      // Everything issued so far now counts as already answered, so any reply
      // that arrives afterwards fails the `applied >= seq` test.
      applied = issued
    },
  }
}
