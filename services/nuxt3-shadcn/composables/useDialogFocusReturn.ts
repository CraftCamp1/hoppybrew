/**
 * Focus goes back to whatever opened a dialog when it closes (#644).
 *
 * radix-vue returns focus on close only to a `DialogTrigger`. A dialog opened
 * from code -- several buttons open the same step editor, and the mash
 * template picker is mounted by its page -- has none, and radix then sends
 * focus nowhere: a keyboard user is dropped at the top of the page.
 *
 * Call `rememberOpener()` as the dialog opens (while the opening button still
 * has focus) and pass `returnFocus` to `DialogContent`'s `@close-auto-focus`.
 * If the opener has gone from the page meanwhile, focus is left to the
 * browser, as before.
 */
export function useDialogFocusReturn() {
  let opener: HTMLElement | null = null

  const rememberOpener = () => {
    const active = document.activeElement
    opener =
      active instanceof HTMLElement && active !== document.body ? active : null
  }

  const returnFocus = (event: Event) => {
    event.preventDefault()
    const target = opener
    opener = null
    if (target?.isConnected) target.focus()
  }

  return { rememberOpener, returnFocus }
}
