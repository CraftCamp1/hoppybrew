/**
 * What a recipe or a batch makes, and what each drink changes on screen
 * (docs/beverage-types.md).
 *
 * A recipe and a batch each carry a `beverage_type`. The batch itself is the
 * same for every drink -- the same five phases, the same fermentation
 * tracking, packaging and conditioning -- and what differs is the process
 * around it and the figures that mean something. That difference is data,
 * here: one entry per type, so a new drink is a new entry and not a new set
 * of `if`s through the pages.
 *
 * The backend has its own, smaller definition (`Database/enums.py` and
 * `modules/beverage_types.py`: the allowed values, the labels and the step
 * keys). `services/backend/tests/fixtures/beverage_types_contract.json` is the
 * one list both are held to, by a test on each side, so a type or a step
 * cannot exist on one side only. `Record<BeverageType, ...>` below does the
 * same job inside this file: a type without a definition does not compile.
 *
 * What reads this today: the type badge, the list filter, the batch page's
 * phase labels, and the recipe pages (which type can be created and brewed,
 * the figures shown, the ingredient options). The step list and the planning
 * cards are each type's answers for the batch screens that become type-aware
 * next; for beer they are what those screens show now.
 *
 * Nothing here touches Vue or the network.
 */
import { BREW_DAY_PHASES } from '@/composables/brewDay'
import {
  FERMENTABLE_TYPES,
  MISC_TYPES,
  MISC_USES,
  YEAST_TYPES,
} from '@/composables/recipeIngredientEditor'

/** The allowed values, in the order lists and filters show them. */
export const BEVERAGE_TYPES = ['beer', 'cider'] as const
export type BeverageType = (typeof BEVERAGE_TYPES)[number]

/** What a recipe or batch is when it does not say: every row was beer before the column. */
export const DEFAULT_BEVERAGE_TYPE: BeverageType = 'beer'

/** The five phases of a batch page (`PHASE_ORDER` in `composables/useBatchPhase.ts`). */
export type BeveragePhase = 'planning' | 'brewing' | 'fermenting' | 'conditioning' | 'complete'

/** The phases a process step can belong to. */
export type BeverageStepPhase = 'brewing' | 'fermenting'

export interface BeveragePhaseText {
  /** The name under the phase's circle on the batch page. */
  label: string
  /** The sentence that says what the phase is. */
  description: string
}

/** One step of making the drink, inside one of the batch's phases. */
export interface BeverageStep {
  key: string
  label: string
  icon: string
  phase: BeverageStepPhase
  /** A step a brewer may leave out. */
  optional: boolean
  /** Hours to wait after the step before going on, or null for no wait. */
  waitHours: number | null
}

/** The cards of the batch planning page, by name. */
export type PlanningCard =
  | 'style'
  | 'equipment'
  | 'waterVolumes'
  | 'fermentables'
  | 'hops'
  | 'miscs'
  | 'waterProfile'
  | 'waterAdditions'
  | 'mashProfile'
  | 'boilSchedule'
  | 'yeast'
  | 'fermentationProfile'

/** The figures a recipe or a batch can show. */
export type BeverageFigure =
  | 'og'
  | 'fg'
  | 'abv'
  | 'ibu'
  | 'colour'
  | 'buGu'
  | 'efficiency'
  | 'fermentedAbv'
  | 'finalAbv'

/** Which of the ingredient library's entries are suggested, by their `type`. */
export interface LibraryTypeFilter {
  /** Only entries of these types. */
  only?: readonly string[]
  /** Every entry but those of these types. */
  except?: readonly string[]
}

export interface BeverageIngredientOptions {
  /** Whether the recipe has a hop list at all. */
  hops: boolean
  /**
   * Whether the fermentables are a must: juice in litres with its gravity,
   * sugar and sweeteners by weight (`lib/must.ts`), instead of a grain bill.
   */
  must: boolean
  fermentableTypes: readonly string[]
  miscTypes: readonly string[]
  miscUses: readonly string[]
  yeastTypes: readonly string[]
  /**
   * What the ingredient editor suggests from the library, per kind. A kind
   * without a filter is offered the whole library.
   */
  library: { fermentable?: LibraryTypeFilter; misc?: LibraryTypeFilter }
  /** What the fermentable and the misc lists are called on the recipe page. */
  fermentablesLabel: string
  miscsLabel: string
}

export interface BeverageTypeDefinition {
  key: BeverageType
  label: string
  icon: string
  /** The badge's colours, light and dark. */
  badgeClass: string
  /**
   * Whether the app offers this type when a recipe is created. A type can be
   * defined, and accepted by the API, before its screens exist.
   */
  creatable: boolean
  /**
   * Whether a batch can be started from a recipe of this type in the app.
   * False while the type's batch screens do not exist yet; `brewHint` then
   * says so beside the disabled control.
   */
  brewable: boolean
  brewHint: string
  /** The recipe's brewing-method `type` (All Grain, Extract, ...) applies. */
  hasMethod: boolean
  phases: Record<BeveragePhase, BeveragePhaseText>
  steps: readonly BeverageStep[]
  planningCards: readonly PlanningCard[]
  figures: readonly BeverageFigure[]
  ingredients: BeverageIngredientOptions
}

const step = (
  key: string,
  label: string,
  icon: string,
  phase: BeverageStepPhase,
  options: { optional?: boolean; waitHours?: number } = {}
): BeverageStep => ({
  key,
  label,
  icon,
  phase,
  optional: options.optional ?? false,
  waitHours: options.waitHours ?? null,
})

export const BEVERAGE_TYPE_DEFINITIONS: Record<BeverageType, BeverageTypeDefinition> = {
  beer: {
    key: 'beer',
    label: 'Beer',
    icon: 'mdi:beer',
    badgeClass:
      'border-amber-300 bg-amber-50 text-amber-800 dark:border-amber-700 dark:bg-amber-950/40 dark:text-amber-300',
    creatable: true,
    brewable: true,
    brewHint: '',
    hasMethod: true,
    phases: {
      planning: {
        label: 'Planning',
        description:
          'Recipe planning and preparation phase. Review ingredients and prepare for brew day.',
      },
      brewing: {
        label: 'Brewing',
        description: 'Active brewing process. Mashing, boiling, and wort preparation.',
      },
      fermenting: {
        label: 'Fermentation',
        description: 'Primary fermentation phase. Yeast converts sugars to alcohol and CO2.',
      },
      conditioning: {
        label: 'Conditioning',
        description:
          'Kegged or bottled. The beer conditions and carbonates in the keg or the bottle.',
      },
      complete: {
        label: 'Complete',
        description: 'Brewing process completed. Ready for consumption.',
      },
    },
    // The guided brew day's own cards, so there is one list of them.
    steps: BREW_DAY_PHASES.map((phase) => step(phase.key, phase.label, phase.icon, 'brewing')),
    planningCards: [
      'style',
      'equipment',
      'waterVolumes',
      'fermentables',
      'hops',
      'miscs',
      'waterProfile',
      'waterAdditions',
      'mashProfile',
      'boilSchedule',
      'yeast',
      'fermentationProfile',
    ],
    figures: ['og', 'fg', 'abv', 'ibu', 'colour', 'buGu', 'efficiency'],
    // The recipe editor's own lists, so there is one copy of each.
    ingredients: {
      hops: true,
      must: false,
      fermentableTypes: FERMENTABLE_TYPES,
      miscTypes: MISC_TYPES,
      miscUses: MISC_USES,
      yeastTypes: YEAST_TYPES,
      // A juice is measured in litres, which a grain bill cannot hold.
      library: { fermentable: { except: ['Juice'] } },
      fermentablesLabel: 'Fermentables',
      miscsLabel: 'Miscellaneous',
    },
  },
  cider: {
    key: 'cider',
    label: 'Cider',
    icon: 'mdi:food-apple',
    badgeClass:
      'border-lime-300 bg-lime-50 text-lime-800 dark:border-lime-700 dark:bg-lime-950/40 dark:text-lime-300',
    creatable: true,
    // Until the cider batch screens exist (the Must workflow).
    brewable: false,
    brewHint: 'Brewing a cider recipe is coming in the next release.',
    hasMethod: false,
    phases: {
      planning: {
        label: 'Planning',
        description:
          'Recipe planning and preparation phase. Review the juice, the additives and the yeast.',
      },
      brewing: {
        label: 'Must',
        description: 'Prepare the must, treat it if needed, and pitch the yeast.',
      },
      fermenting: {
        label: 'Fermentation',
        description: 'Primary fermentation phase. Yeast converts sugars to alcohol and CO2.',
      },
      conditioning: {
        label: 'Conditioning',
        description:
          'Kegged or bottled. The cider conditions and carbonates in the keg or the bottle.',
      },
      complete: {
        label: 'Complete',
        description: 'The cider is finished. Ready for consumption.',
      },
    },
    steps: [
      step('prepare_must', 'Prepare must', 'mdi:cup-water', 'brewing'),
      step('treat_must', 'Treat must', 'mdi:pill', 'brewing', { optional: true, waitHours: 24 }),
      step('pitch', 'Pitch yeast', 'mdi:flask', 'brewing'),
      step('cleaning', 'Cleaning', 'mdi:broom', 'brewing'),
      step('stabilise', 'Stabilise', 'mdi:shield-check', 'fermenting', {
        optional: true,
        waitHours: 24,
      }),
      step('back_sweeten', 'Back-sweeten', 'mdi:spoon-sugar', 'fermenting', { optional: true }),
    ],
    planningCards: ['style', 'equipment', 'fermentables', 'miscs', 'yeast', 'fermentationProfile'],
    figures: ['og', 'fg', 'abv', 'fermentedAbv', 'finalAbv'],
    ingredients: {
      hops: false,
      must: true,
      // Juice in litres with its gravity; honey, concentrate and sweeteners
      // are weighed like sugar (a sweetener is one the yeast leaves alone).
      fermentableTypes: ['Juice', 'Sugar'],
      miscTypes: [
        'Nutrient', 'Enzyme', 'Stabiliser', 'Acid', 'Tannin', 'Fining', 'Spice', 'Herb', 'Flavor', 'Other',
      ],
      miscUses: ['Must', 'Primary', 'Secondary', 'Stabilise', 'Bottling'],
      yeastTypes: ['Wine', 'Champagne', 'Ale'],
      library: {
        fermentable: { only: ['Juice', 'Sugar'] },
        misc: {
          only: [
            'Nutrient', 'Enzyme', 'Stabiliser', 'Acid', 'Tannin', 'Fining', 'Spice', 'Herb', 'Flavor', 'Other',
          ],
        },
      },
      fermentablesLabel: 'Juice and sugars',
      miscsLabel: 'Additives',
    },
  },
}

/** Whether `value` is one of the known types. */
export function isBeverageType(value: unknown): value is BeverageType {
  return typeof value === 'string' && (BEVERAGE_TYPES as readonly string[]).includes(value)
}

/**
 * The type of a recipe or batch as the API sent it. Nothing, or a value this
 * build does not know, is the default type: a row from before the column is a
 * beer, and an unknown word must not blank the page.
 */
export function beverageTypeOf(value: unknown): BeverageType {
  return isBeverageType(value) ? value : DEFAULT_BEVERAGE_TYPE
}

/** The definition for a recipe's or batch's `beverage_type`. */
export function beverageTypeDefinition(value: unknown): BeverageTypeDefinition {
  return BEVERAGE_TYPE_DEFINITIONS[beverageTypeOf(value)]
}

/** Whether a recipe or batch of this type has the figure (IBU, colour, ...). */
export function beverageHasFigure(value: unknown, figure: BeverageFigure): boolean {
  return beverageTypeDefinition(value).figures.includes(figure)
}

/**
 * The library entries the ingredient editor suggests for this type and kind
 * (`ingredients.library`). The type is compared without case; an entry with
 * no type is always offered.
 */
export function suggestedLibraryEntries<T extends { type?: string | null }>(
  value: unknown,
  kind: string,
  entries: readonly T[]
): T[] {
  const library = beverageTypeDefinition(value).ingredients.library
  const filter = kind === 'fermentable' ? library.fermentable : kind === 'misc' ? library.misc : undefined
  if (!filter) return [...entries]
  const has = (list: readonly string[] | undefined, type: string) =>
    !!list && list.some((word) => word.toLowerCase() === type)
  return entries.filter((entry) => {
    const type = (entry.type ?? '').trim().toLowerCase()
    if (!type) return true
    if (filter.only) return has(filter.only, type)
    return !has(filter.except, type)
  })
}

/** The types the app offers when creating a recipe, in order. */
export function creatableBeverageTypes(): BeverageTypeDefinition[] {
  return BEVERAGE_TYPES.map((key) => BEVERAGE_TYPE_DEFINITIONS[key]).filter(
    (definition) => definition.creatable
  )
}

/** The name and the description of one phase of a batch of this type. */
export function beveragePhaseText(value: unknown, phase: BeveragePhase): BeveragePhaseText {
  return beverageTypeDefinition(value).phases[phase]
}

/** The steps of one phase for this type, in order. */
export function beverageSteps(value: unknown, phase?: BeverageStepPhase): BeverageStep[] {
  const steps = beverageTypeDefinition(value).steps
  return phase ? steps.filter((s) => s.phase === phase) : [...steps]
}

/**
 * The types a list of recipes or batches holds, in definition order.
 *
 * What the list pages build their filter and decide their badges from: with
 * one type in use there is nothing to tell apart, so neither shows.
 */
export function beverageTypesInUse(
  items: readonly { beverage_type?: unknown }[] | null | undefined
): BeverageType[] {
  const seen = new Set<BeverageType>()
  for (const item of items ?? []) seen.add(beverageTypeOf(item.beverage_type))
  return BEVERAGE_TYPES.filter((key) => seen.has(key))
}
