/**
 * The buttons of a list page's view switch (`ListViewToggle`, #122).
 */
export interface ListViewOption<T extends string = string> {
  value: T
  icon: string
  label: string
}

/** The usual pair, table first. */
export const TABLE_AND_CARDS: ListViewOption<'table' | 'cards'>[] = [
  { value: 'table', icon: 'lucide:list', label: 'Table view' },
  { value: 'cards', icon: 'lucide:grid-3x3', label: 'Card view' },
]

/** The style browser's pair, grid first. */
export const GRID_AND_TABLE: ListViewOption<'grid' | 'table'>[] = [
  { value: 'grid', icon: 'lucide:grid-3x3', label: 'Grid view' },
  { value: 'table', icon: 'lucide:list', label: 'Table view' },
]
