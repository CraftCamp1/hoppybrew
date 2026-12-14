/**
 * Bulk selection and CSV export on the beer-style list (#66).
 *
 * Extracted from pages/beer-styles/index.vue. The selection is cleared
 * whenever the filtered list changes, so it never holds a style the brewer
 * can no longer see.
 */
import { ref, watch, type Ref } from 'vue'
import { beerStylesCsv, type BeerStyleListRow } from '@/composables/beerStyleList'
import { calendarDay } from '@/composables/calendarDay'

/** Hand the browser a CSV file to save. */
function downloadCsv(csvContent: string, filename: string) {
  const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' })
  const link = document.createElement('a')
  link.href = URL.createObjectURL(blob)
  link.download = filename
  link.click()
}

export function useBeerStyleSelection(
  filteredStyles: Ref<BeerStyleListRow[]>,
  getSourceName: (id: number | null | undefined) => string
) {
  const selectedStyles = ref<Set<number>>(new Set())
  const selectAll = ref(false)
  const exporting = ref(false)

  const toggleSelectAll = () => {
    if (selectAll.value) {
      selectedStyles.value.clear()
      selectAll.value = false
    } else {
      filteredStyles.value.forEach((s) => {
        if (s.id) selectedStyles.value.add(s.id)
      })
      selectAll.value = true
    }
  }

  const toggleStyleSelection = (styleId: number) => {
    if (selectedStyles.value.has(styleId)) {
      selectedStyles.value.delete(styleId)
    } else {
      selectedStyles.value.add(styleId)
    }
    selectAll.value = selectedStyles.value.size === filteredStyles.value.length
  }

  const isStyleSelected = (styleId: number) => selectedStyles.value.has(styleId)

  const clearSelection = () => {
    selectedStyles.value.clear()
    selectAll.value = false
  }

  // Every style on screen.
  const exportToCsv = () => {
    exporting.value = true
    try {
      downloadCsv(
        beerStylesCsv(filteredStyles.value, getSourceName),
        `beer_styles_${calendarDay(new Date())}.csv`
      )
    } finally {
      exporting.value = false
    }
  }

  // Only the ticked ones.
  const exportSelectedToCsv = () => {
    if (selectedStyles.value.size === 0) return
    exporting.value = true
    try {
      const selectedStylesList = filteredStyles.value.filter((s) => s.id && selectedStyles.value.has(s.id))
      downloadCsv(
        beerStylesCsv(selectedStylesList, getSourceName),
        `beer_styles_selected_${calendarDay(new Date())}.csv`
      )
    } finally {
      exporting.value = false
    }
  }

  // Watch for filter changes
  watch(filteredStyles, () => {
    clearSelection()
  })

  return {
    selectedStyles,
    selectAll,
    exporting,
    toggleSelectAll,
    toggleStyleSelection,
    isStyleSelected,
    clearSelection,
    exportToCsv,
    exportSelectedToCsv,
  }
}
