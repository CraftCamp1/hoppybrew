/**
 * Saves that must reach the server in the order they were made (#604).
 *
 * The planning card saves an amount when its box is left and scales the batch
 * when the size box is left, and one can be started before the other has
 * answered: leave a hop box by clicking into the size box, type, press Enter.
 * Sent side by side, the scale could read the hop row before or after the
 * amount landed, and the two answers -- each the whole batch -- could arrive
 * in either order, the older one last. A queue sends them one at a time, so
 * the last answer is the batch as it stands.
 *
 * A job that rejects does not stop the ones behind it.
 */
export function createSaveQueue() {
  let last: Promise<unknown> = Promise.resolve()

  return function enqueue<T>(job: () => Promise<T>): Promise<T> {
    const run = last.then(job, job)
    last = run.catch((): undefined => undefined)
    return run
  }
}
