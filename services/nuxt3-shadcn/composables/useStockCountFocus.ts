/**
 * Moving about the stock count's list on a phone (#66): Enter goes to the
 * next count box, a focused box is kept clear of the sticky bars, and a row
 * can be brought into view (and its box focused).
 *
 * Extracted from pages/inventory/count.vue unchanged. The two bars are the
 * page's; it hands in their elements.
 */
import { nextTick, type Ref } from 'vue'

export function useStockCountFocus(filterBar: Ref<HTMLElement | null>, saveBar: Ref<HTMLElement | null>) {
  /** Enter on a count box moves to the next one, like a spreadsheet column. */
  const focusNextCount = (event: KeyboardEvent) => {
    const boxes = Array.from(document.querySelectorAll<HTMLInputElement>('[data-count-input]'))
    const index = boxes.indexOf(event.target as HTMLInputElement)
    const next = index === -1 ? undefined : boxes[index + 1]
    if (next) next.focus()
    else (event.target as HTMLInputElement).blur()
  }

  /**
   * A focused count box is moved clear of the sticky bars. The browser only
   * scrolls a focused element that is off screen, and a box under the save bar
   * is on screen as far as it can tell.
   */
  const keepClearOfBars = (event: FocusEvent) => {
    const box = (event.target as HTMLElement).getBoundingClientRect()
    const gap = 12
    const ceiling = (filterBar.value?.getBoundingClientRect().bottom ?? 0) + gap
    const floor = (saveBar.value?.getBoundingClientRect().top ?? window.innerHeight) - gap
    if (box.bottom > floor) window.scrollBy({ top: box.bottom - floor })
    else if (box.top < ceiling) window.scrollBy({ top: box.top - ceiling })
  }

  const scrollToRow = async (id: number, focus = false) => {
    await nextTick()
    const row = document.getElementById(`count-row-${id}`)
    row?.scrollIntoView({ block: 'center' })
    if (focus) row?.querySelector<HTMLInputElement>('[data-count-input]')?.focus({ preventScroll: true })
  }

  const toTop = () => {
    if (typeof window !== 'undefined') window.scrollTo({ top: 0 })
  }

  return { focusNextCount, keepClearOfBars, scrollToRow, toTop }
}
