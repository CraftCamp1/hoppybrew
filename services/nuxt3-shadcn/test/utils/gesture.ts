/**
 * Dispatch the document-level gestures the brew-day alarm listens for (#324,
 * review round 4).
 *
 * Shared by `test/composables/useBrewAlarm.spec.ts` and
 * `test/components/BrewDayWorkflowAlarm.spec.ts` because both have to be able
 * to say *which kind* of gesture happened, and that distinction is the whole
 * point of the round-4 fix: the HTML spec gives a page its user activation on
 * `keydown`, `mousedown`, a **mouse** `pointerdown`, a **non-mouse**
 * `pointerup`, and `touchend` (html.spec.whatwg.org, "Tracking user
 * activation"). A finger's `pointerdown` grants nothing, so "a tap happened"
 * and "the page may now play audio" are not the same event.
 *
 * `pointerType` is set with `defineProperty` rather than by constructing a
 * `PointerEvent`: jsdom does not implement that constructor.
 *
 * **What these cannot do** is grant an actual activation -- a dispatched event
 * is untrusted and jsdom has no `navigator.userActivation` at all. So these
 * specs pin *which events the code acts on*, and the activation itself is
 * measured against a real browser (Playwright, `page.touchscreen.tap()`).
 */
export const gesture = (type: string, pointerType?: string): void => {
  const event = new Event(type, { bubbles: true })
  if (pointerType !== undefined) {
    Object.defineProperty(event, 'pointerType', { value: pointerType })
  }
  document.dispatchEvent(event)
}

/**
 * One finger tap, in the order a browser sends it.
 *
 * The first two events carry no activation; `touchend` is the one that does.
 * Dispatching the whole sequence is what makes a spec a test of the brewer's
 * gesture rather than of a mouse's.
 */
export const fingerTap = (): void => {
  gesture('pointerdown', 'touch')
  gesture('pointerup', 'touch')
  gesture('touchend')
  gesture('click')
}
