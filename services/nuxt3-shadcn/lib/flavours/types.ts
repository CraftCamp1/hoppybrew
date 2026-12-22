/**
 * The shapes of the flavour wheel's content (lib/flavours/data.ts).
 *
 * A flavour that can be unwelcome must say what caused it, whether it is
 * safe, whether it goes away and what to do: `Trouble` is required by the
 * type for every verdict except `welcome`, so a half-written fault does not
 * compile.
 */

/** Is it meant to be there? `depends`: right in some styles, wrong in others. */
export type FlavourVerdict = 'welcome' | 'depends' | 'fault'

/** What to know and do when a flavour is not wanted. */
export interface Trouble {
  /** Why it happens, the most likely cause first. */
  causes: readonly string[]
  /** Is it safe to drink? */
  safe: string
  /** The safety line is a warning: it is shown as one, not as a plain line. */
  danger?: true
  /** Does it go away by itself? */
  fades: string
  /** What to do with this batch, in order. */
  now: readonly string[]
  /** What to do next time. */
  next: readonly string[]
}

/** Another flavour a beginner takes this one for, and how to tell them apart. */
export interface Confusion {
  key: string
  tell: string
}

interface FlavourBase {
  /**
   * Stored on batches (`batches.taste_flavours`): never rename or remove one.
   * The name shown can change freely.
   */
  key: string
  name: string
  /** What the wheel writes when the name is too long for its segment. */
  short?: string
  /** What it smells or tastes like, in things from everyday life. */
  like: string
  /** Where it comes from. */
  from: string
  /** The styles it belongs in, or why it does not belong. */
  belongs: string
  /** Other words people search for, in lower case. */
  synonyms: readonly string[]
  /** The word brewers use for it, explained once. */
  term?: { word: string; meaning: string }
  /** What is different in cider. */
  cider?: string
  confused?: readonly Confusion[]
}

export interface WelcomeFlavour extends FlavourBase {
  verdict: 'welcome'
  trouble?: Trouble
}

export interface TroubleFlavour extends FlavourBase {
  verdict: 'depends' | 'fault'
  trouble: Trouble
}

export type FlavourEntry = WelcomeFlavour | TroubleFlavour

export interface FlavourGroup {
  key: string
  name: string
  /** As in `FlavourBase`. */
  short?: string
  flavours: readonly FlavourEntry[]
}

/** The centre of the wheel: where a flavour comes from. */
export interface FlavourSource {
  key: string
  name: string
  /** As in `FlavourBase`. */
  short?: string
  /** A lucide icon name. */
  icon: string
  /** One line about the ingredient, for somebody who has never brewed. */
  about: string
  groups: readonly FlavourGroup[]
}

/** A flavour with its place on the wheel. */
export type Flavour = FlavourEntry & {
  sourceKey: string
  sourceName: string
  groupKey: string
  groupName: string
}
