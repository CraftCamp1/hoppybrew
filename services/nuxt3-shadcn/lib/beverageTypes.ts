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
 * What reads this: the type badge, the list filter, the recipe pages (which
 * type can be created and brewed, the figures shown, the ingredient options)
 * and the batch page -- its phase labels, which planning cards show, the
 * steps of the brewing phase, the cleaning checklist, the first schedule and
 * the word for the drink in a sentence.
 *
 * The option lists of the ingredient selects live here too, so there is one
 * copy of each: the recipe editor's (`composables/recipeIngredientEditor.ts`
 * re-exports them) and the batch planning card's add-a-misc form
 * (`components/batch/planning/MiscCard.vue`).
 *
 * Nothing here touches Vue or the network.
 */
import { BREW_DAY_CLEANING_TASKS, BREW_DAY_PHASES } from '@/composables/brewDay'
import { tx } from '@/lib/translate'

/**
 * The choices the recipe editor's selects offer for a beer: the BeerXML
 * words, which are what the importers store. A stored value outside a list is
 * offered too (`withCurrent` in the editor), so opening an imported row never
 * changes it behind the brewer's back.
 */
export const FERMENTABLE_TYPES = ['Grain', 'Sugar', 'Extract', 'Dry Extract', 'Adjunct']
export const YEAST_TYPES = ['Ale', 'Lager', 'Wheat', 'Wine', 'Champagne']
export const MISC_TYPES = ['Spice', 'Fining', 'Water Agent', 'Herb', 'Flavor', 'Other']
export const MISC_USES = ['Boil', 'Mash', 'Primary', 'Secondary', 'Bottling']

/**
 * What a beer batch's planning card offers when a forgotten misc is added to
 * the batch (#66). Not the recipe editor's lists: a "Water Agent" lives in
 * the water section of the planning page, so this form calls it "Water
 * Treatment", which keeps the addition on the Miscellaneous card.
 */
export const BATCH_MISC_TYPES = ['Water Treatment', 'Fining', 'Nutrient', 'Herb', 'Spice', 'Flavor', 'Other']
export const BATCH_MISC_USES = ['Mash', 'Boil', 'Primary', 'Secondary', 'Bottling']

/** What a cider's additives are, and when they go in. */
export const CIDER_MISC_TYPES = [
  'Nutrient', 'Enzyme', 'Stabiliser', 'Acid', 'Tannin', 'Fining', 'Spice', 'Herb', 'Flavor', 'Other',
]
export const CIDER_MISC_USES = ['Must', 'Primary', 'Secondary', 'Stabilise', 'Bottling']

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

/** The add-a-misc form of the batch planning page (`planning/MiscCard.vue`). */
export interface BatchMiscOptions {
  /** The card's title and what it says when it is empty. */
  title: string
  emptyText: string
  types: readonly string[]
  uses: readonly string[]
  /** What the form starts on, and what an unknown library word becomes. */
  defaultType: string
  defaultUse: string
  /** Library words (lower case) that mean one of `types` under another name. */
  typeAliases: Readonly<Record<string, string>>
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
  /** The batch planning card's own add-a-misc form. */
  batchMisc: BatchMiscOptions
}

/** The words of the brewing phase that differ by drink. */
export interface BrewDayText {
  /** The day itself: "Brew Day - 06/12/2026", "Back to Brew Day". */
  name: string
  /**
   * How the planning page says a batch has got there, after "This batch is
   * already": "in Brew Day", "on its must day".
   */
  inProgress: string
  /** The planning page's button that starts it. */
  startLabel: string
  /** What the planning page says there is to finalise first. */
  planningHint: string
  /** The card under the steps: who the session is for. */
  sessionText: string
  /** The quick-note box of the phase's log. */
  notePlaceholder: string
}

/** One line of the light cleaning checklist that ends the brewing phase. */
export interface CleaningTask {
  key: string
  label: string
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
  /**
   * The drink starts as wort: mashed (or dissolved) and boiled. Such a batch
   * has a mash and a brewhouse efficiency, kettle volumes, a bitterness and a
   * colour. Juice has none of them. The backend's definition says the same
   * (`wort` in `modules/beverage_types.py`), and the contract holds both.
   */
  wort: boolean
  /** The drink inside a sentence: "this beer", "the cider". */
  noun: string
  phases: Record<BeveragePhase, BeveragePhaseText>
  brewDay: BrewDayText
  /**
   * The planning page's Yeast card: whether it shows the pitch-rate
   * calculator (cells per millilitre and degree Plato, and the packs that
   * makes), and the line it shows instead. The calculator's rates are a
   * brewer's, for wort; a cider or wine yeast is sold by the sachet for a
   * volume of juice, and the calculator's answer for a must is wrong.
   */
  pitching: { calculator: boolean; note: string | null }
  steps: readonly BeverageStep[]
  cleaningTasks: readonly CleaningTask[]
  /**
   * What this drink changes in the first schedule (`BATCH_SEED_TASKS` in
   * `composables/batchSchedule.ts`), by task title: the tasks it has no use
   * for, and the ones it calls something else.
   */
  schedule: { skip: readonly string[]; rename: Readonly<Record<string, string>> }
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
    label: tx('Beer'),
    icon: 'mdi:beer',
    badgeClass:
      'border-malt/40 bg-malt/10 text-foreground',
    creatable: true,
    brewable: true,
    brewHint: '',
    hasMethod: true,
    wort: true,
    noun: 'beer',
    phases: {
      planning: {
        label: tx('Planning'),
        description:
          tx('Recipe planning and preparation phase. Review ingredients and prepare for brew day.'),
      },
      brewing: {
        label: tx('Brewing'),
        description: tx('Active brewing process. Mashing, boiling, and wort preparation.'),
      },
      fermenting: {
        label: tx('Fermentation'),
        description: tx('Primary fermentation phase. Yeast converts sugars to alcohol and CO2.'),
      },
      conditioning: {
        label: tx('Conditioning'),
        description:
          tx('Kegged or bottled. The beer conditions and carbonates in the keg or the bottle.'),
      },
      complete: {
        label: tx('Complete'),
        description: tx('Brewing process completed. Ready for consumption.'),
      },
    },
    brewDay: {
      name: tx('Brew Day'),
      inProgress: tx('in Brew Day'),
      startLabel: tx('Start Brew Day'),
      planningHint:
        tx('Finalise the recipe, equipment, water and schedule — then start brew day to advance the batch.'),
      sessionText: tx('Active brewing session for'),
      notePlaceholder: tx('Add brew day notes...'),
    },
    pitching: { calculator: true, note: null },
    // The guided brew day's own cards, so there is one list of them.
    steps: BREW_DAY_PHASES.map((phase) => step(phase.key, phase.label, phase.icon, 'brewing')),
    cleaningTasks: BREW_DAY_CLEANING_TASKS,
    schedule: { skip: [], rename: {} },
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
      fermentablesLabel: tx('Fermentables'),
      miscsLabel: tx('Miscellaneous'),
      batchMisc: {
        title: tx('Miscellaneous'),
        emptyText: tx('No miscellaneous additions'),
        types: BATCH_MISC_TYPES,
        uses: BATCH_MISC_USES,
        defaultType: 'Other',
        defaultUse: 'Boil',
        typeAliases: { 'water agent': 'Water Treatment' },
      },
    },
  },
  cider: {
    key: 'cider',
    label: tx('Cider'),
    icon: 'mdi:food-apple',
    badgeClass:
      'border-hop/40 bg-hop/10 text-foreground',
    creatable: true,
    brewable: true,
    brewHint: '',
    hasMethod: false,
    wort: false,
    noun: 'cider',
    phases: {
      planning: {
        label: tx('Planning'),
        description:
          tx('Recipe planning and preparation phase. Review the juice, the additives and the yeast.'),
      },
      brewing: {
        label: tx('Must'),
        description: tx('Prepare the must, treat it if needed, and pitch the yeast.'),
      },
      fermenting: {
        label: tx('Fermentation'),
        description: tx('Primary fermentation phase. Yeast converts sugars to alcohol and CO2.'),
      },
      conditioning: {
        label: tx('Conditioning'),
        description:
          tx('Kegged or bottled. The cider conditions and carbonates in the keg or the bottle.'),
      },
      complete: {
        label: tx('Complete'),
        description: tx('The cider is finished. Ready for consumption.'),
      },
    },
    brewDay: {
      name: tx('Must day'),
      inProgress: tx('on its must day'),
      startLabel: tx('Start must day'),
      planningHint:
        tx('Finalise the juice, additives, yeast and schedule — then start must day to advance the batch.'),
      sessionText: tx('Preparing the must for'),
      notePlaceholder: tx('Add must day notes...'),
    },
    pitching: {
      calculator: false,
      note:
        tx('One sachet of cider or wine yeast is made for up to about 23 L of juice: sprinkle it on, no starter needed. Use two for more than that, or for a must above 1.080. Juice is low in nutrients, so yeast nutrient helps it finish clean.'),
    },
    steps: [
      step('prepare_must', tx('Prepare must'), 'mdi:cup-water', 'brewing'),
      step('treat_must', tx('Treat must'), 'mdi:pill', 'brewing', { optional: true, waitHours: 24 }),
      step('pitch', tx('Pitch yeast'), 'mdi:flask', 'brewing'),
      step('cleaning', tx('Cleaning'), 'mdi:broom', 'brewing'),
      step('stabilise', tx('Stabilise'), 'mdi:shield-check', 'fermenting', {
        optional: true,
        waitHours: 24,
      }),
      step('back_sweeten', tx('Back-sweeten'), 'mdi:spoon-sugar', 'fermenting', { optional: true }),
    ],
    cleaningTasks: [
      { key: 'press', label: tx('Rinse the press, juicer or buckets before the juice dries on') },
      { key: 'tools', label: tx('Rinse the funnel, spoon, jug and hydrometer') },
      { key: 'spills', label: tx('Wipe up spilled juice (it turns sticky, and it draws fruit flies)') },
      { key: 'tomorrow', label: tx('Leave the deep clean for tomorrow') },
    ],
    // No water to collect, and the brew day is this drink's must day.
    schedule: { skip: ['Water Collection'], rename: { 'Brew Day': 'Must Day' } },
    // No equipment card: what it shows is the brewhouse (efficiency, boil-off,
    // trub loss), and a cider has none of them.
    planningCards: ['style', 'fermentables', 'miscs', 'yeast', 'fermentationProfile'],
    figures: ['og', 'fg', 'abv', 'fermentedAbv', 'finalAbv'],
    ingredients: {
      hops: false,
      must: true,
      // Juice in litres with its gravity; honey, concentrate and sweeteners
      // are weighed like sugar (a sweetener is one the yeast leaves alone).
      fermentableTypes: ['Juice', 'Sugar'],
      miscTypes: CIDER_MISC_TYPES,
      miscUses: CIDER_MISC_USES,
      yeastTypes: ['Wine', 'Champagne', 'Ale'],
      library: {
        fermentable: { only: ['Juice', 'Sugar'] },
        misc: { only: CIDER_MISC_TYPES },
      },
      fermentablesLabel: tx('Juice and sugars'),
      miscsLabel: tx('Additives'),
      // The same words as the recipe: an additive added on the batch reads
      // like one that came with the recipe.
      batchMisc: {
        title: tx('Additives'),
        emptyText: tx('No additives'),
        types: CIDER_MISC_TYPES,
        uses: CIDER_MISC_USES,
        defaultType: 'Other',
        defaultUse: 'Must',
        typeAliases: {},
      },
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

/** Whether the batch planning page shows this card for a batch of this type. */
export function beverageHasPlanningCard(value: unknown, card: PlanningCard): boolean {
  return beverageTypeDefinition(value).planningCards.includes(card)
}

/** Whether a batch of this type starts as wort (`wort` above). */
export function isWortBased(value: unknown): boolean {
  return beverageTypeDefinition(value).wort
}

/** The drink inside a sentence: "beer", "cider". */
export function beverageNoun(value: unknown): string {
  return beverageTypeDefinition(value).noun
}

/**
 * A library misc's `type` as one of the batch form's options: the option of
 * that name, an alias of it, or the form's default.
 */
export function batchMiscTypeFor(value: unknown, libraryType?: string | null): string {
  const options = beverageTypeDefinition(value).ingredients.batchMisc
  const word = String(libraryType || '').toLowerCase().trim()
  const aliased = options.typeAliases[word]
  if (aliased) return aliased
  return options.types.find((option) => option.toLowerCase() === word) || options.defaultType
}

/** A library misc's `use` as one of the batch form's options, or its default. */
export function batchMiscUseFor(value: unknown, libraryUse?: string | null): string {
  const options = beverageTypeDefinition(value).ingredients.batchMisc
  const word = String(libraryUse || '').toLowerCase().trim()
  return options.uses.find((option) => option.toLowerCase() === word) || options.defaultUse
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
