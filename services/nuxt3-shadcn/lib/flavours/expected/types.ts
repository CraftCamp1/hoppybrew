/**
 * The shapes of "which flavours to expect" (docs/expected-flavours.md).
 *
 * Two steps, kept apart on purpose:
 *
 * 1. every ingredient and figure gives `Contribution`s: a flavour, how much,
 *    where it comes from and why (`contributions.ts`);
 * 2. contributions to the same flavour are added up and turned into one of
 *    three words (`strength.ts`).
 *
 * The forecast over time sits between the two (`ageing.ts`): it changes the
 * amounts by their `origin` (hop aroma fades first) and leaves both alone.
 */

/** How strong a flavour should be. Words, never a figure. */
export type FlavourStrength = 'hint' | 'clear' | 'strong'

/** What a contribution is made of, for whatever has to treat them apart. */
export type FlavourOrigin = 'hop-aroma' | 'bitterness' | 'malt' | 'yeast' | 'addition' | 'fruit' | 'body'

export interface Contribution {
  /** A key of the flavour wheel. */
  key: string
  /** On the scale of `strength.ts`. Never shown. */
  amount: number
  origin: FlavourOrigin
  /** One plain sentence without its full stop. */
  reason: string
}

export interface ExpectedFlavour {
  key: string
  strength: FlavourStrength
  /** Why, the most important reason first. */
  reasons: string[]
}

export interface FlavourExpectation {
  /** The strongest first. */
  expected: ExpectedFlavour[]
  /** Flavours a clean yeast does not make, which would be a surprise. */
  notExpected: string[]
  /** The yeast `notExpected` is about. */
  cleanYeast: string | null
  /** Ingredients HoppyBrew does not know. They count for nothing. */
  unknown: string[]
}

// --- What it is worked out from ------------------------------------------------

export interface FermentableInput {
  name: string
  type?: string | null
  /** Kilograms, or litres when `litres` is set (a juice). */
  amount: number
  litres?: boolean
  /** SRM, as malt colours are stored (lib/colour.ts). */
  colour?: number | null
  /** It went in after fermentation, to sweeten. */
  afterFermentation?: boolean
}

export interface HopInput {
  name: string
  grams: number
  form?: string | null
  /** Boil, First Wort, Whirlpool, Dry Hop, ... */
  use?: string | null
  /** Minutes in the boil. Not read for a dry hop. */
  minutes?: number | null
}

export interface YeastInput {
  name: string
  laboratory?: string | null
  productId?: string | null
}

export interface AdditionInput {
  name: string
  type?: string | null
  use?: string | null
  /** Null when the record does not say, or not in a weight. */
  grams?: number | null
  /** Minutes in the boil, as on a hop. Only read when it is one. */
  minutes?: number | null
}

/** Where and how long a packaged batch has been kept. */
export interface BatchAge {
  /** Whole days since it was packaged. */
  today: number
  celsius: number
  /** Where the temperature is from; nothing recorded is assumed. */
  source: 'reading' | 'batch' | 'assumed'
  bottles: boolean
}

/** A batch or a recipe, with only what a flavour can be worked out from. */
export interface FlavourInput {
  beverageType?: string | null
  litres?: number | null
  og?: number | null
  fg?: number | null
  /** `fg` was taken before the sweetening that is in the list, so it does not show it. */
  fgBeforeSweetening?: boolean
  abv?: number | null
  ibu?: number | null
  /** Degrees Celsius while the yeast makes most of its flavour. */
  fermentationTemperature?: number | null
  fermentables: FermentableInput[]
  hops: HopInput[]
  yeasts: YeastInput[]
  additions: AdditionInput[]
}
