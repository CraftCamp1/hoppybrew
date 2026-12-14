/**
 * Composable for batch status color coding
 * Following Home Assistant design system principles
 */

import type { BatchStatus } from './useBatches'

/**
 * Get Tailwind CSS color class for a batch status badge
 * Colors follow Home Assistant design system:
 * - Slate/Gray: inactive or planning states
 * - Amber/Yellow: warnings or active work in progress
 * - Sky/Blue: informational and active states
 * - Purple: special or unique states
 * - Emerald/Green: success and completed states
 */
export function getBatchStatusColor(status: BatchStatus | string): string {
  // Colors matching Home Assistant design system
  const colors: Record<string, string> = {
    // Updated batch statuses
    planning: 'bg-slate-500', // Gray for planning/inactive
    // Each fill is dark enough for the white label to reach WCAG AA (4.5:1)
    // in both themes: the dark: fills since #180, the light ones since #719
    // (one or two shades darker than before, the same hues; "Fermenting" on
    // sky-500 was 2.8:1).
    brewing: 'bg-amber-700', // Amber for active brewing
    fermenting: 'bg-sky-700', // Blue for fermentation
    conditioning: 'bg-purple-600', // Purple for conditioning
    packaging: 'bg-emerald-700', // Green for packaging
    complete: 'bg-green-700', // Darker green for completion
    archived: 'bg-gray-500 dark:bg-gray-600', // Gray for archived
  }

  return colors[status] || 'bg-slate-500' // Default to slate for unknown statuses
}

export default function useStatusColors() {
  return {
    getBatchStatusColor,
  }
}
