/**
 * The buttons of a list page's view switch (`ListViewToggle`, #122).
 */
import { tx } from '@/lib/translate'
export interface ListViewOption<T extends string = string> {
  value: T
  icon: string
  label: string
}

/** The usual pair, table first. */
export const TABLE_AND_CARDS: ListViewOption<'table' | 'cards'>[] = [
  { value: 'table', icon: 'lucide:list', label: tx('Table view') },
  { value: 'cards', icon: 'lucide:grid-3x3', label: tx('Card view') },
]

/** The style browser's views, grid first. */
export const STYLE_VIEWS: ListViewOption<'grid' | 'table' | 'chart'>[] = [
  { value: 'grid', icon: 'lucide:grid-3x3', label: tx('Grid view') },
  { value: 'table', icon: 'lucide:list', label: tx('Table view') },
  { value: 'chart', icon: 'lucide:chart-gantt', label: tx('Chart view') },
]
