/**
 * The colour of a batch's stage: one for the list, the calendar, the timeline
 * and the batch itself (docs/colours.md).
 */

import type { BatchStatus } from './useBatches'
import { tx } from '@/lib/translate'

const NEUTRAL = 'bg-neutral text-neutral-foreground hover:bg-neutral/90'

/** Fill and label together: the label is dark on one stage and white on another. */
const STATUS_CLASSES: Record<string, string> = {
  planning: 'bg-stage-planning text-stage-planning-foreground hover:bg-stage-planning/90',
  brewing: 'bg-stage-brewing text-stage-brewing-foreground hover:bg-stage-brewing/90',
  fermenting: 'bg-stage-fermenting text-stage-fermenting-foreground hover:bg-stage-fermenting/90',
  conditioning: 'bg-stage-conditioning text-stage-conditioning-foreground hover:bg-stage-conditioning/90',
  packaging: 'bg-stage-packaging text-stage-packaging-foreground hover:bg-stage-packaging/90',
  complete: 'bg-stage-complete text-stage-complete-foreground hover:bg-stage-complete/90',
  archived: NEUTRAL,
}

const STATUS_WORDS: Record<string, string> = {
  planning: tx('planning'),
  brewing: tx('brewing'),
  fermenting: tx('fermenting'),
  conditioning: tx('conditioning'),
  packaging: tx('packaging'),
  complete: tx('complete'),
  archived: tx('archived'),
}

/** A stage as its badge names it: "conditioning". */
export function batchStatusWord(status: string): string {
  return STATUS_WORDS[status] ?? status.replace(/_/g, ' ')
}

/** Tailwind classes for a solid status badge, label colour included. */
export function getBatchStatusColor(status: BatchStatus | string): string {
  return STATUS_CLASSES[status] || NEUTRAL
}

export default function useStatusColors() {
  return {
    getBatchStatusColor,
  }
}
