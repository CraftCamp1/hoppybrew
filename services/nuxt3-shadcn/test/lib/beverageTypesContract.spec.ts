/**
 * The frontend's beverage types are the backend's (docs/beverage-types.md).
 *
 * `services/backend/tests/fixtures/beverage_types_contract.json` lists the
 * types, their labels and their process steps. The backend's
 * `test_beverage_types_contract.py` holds its enum, its CHECK constraints, its
 * API `Literal` and its step definitions to that file; this holds
 * `lib/beverageTypes.ts` to the same file. A type or a step added on one side
 * only fails one of the two.
 */
import { labelContrast } from '../theme/classColours'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'

import { BREW_DAY_CLEANING_TASKS, BREW_DAY_PHASES } from '@/composables/brewDay'
import * as recipeEditor from '@/composables/recipeIngredientEditor'
import {
  BEVERAGE_TYPE_DEFINITIONS,
  BEVERAGE_TYPES,
  DEFAULT_BEVERAGE_TYPE,
  FERMENTABLE_TYPES,
  MISC_TYPES,
  MISC_USES,
  YEAST_TYPES,
  beveragePhaseText,
  beverageSteps,
  beverageTypeDefinition,
  beverageTypeOf,
  beverageTypesInUse,
  creatableBeverageTypes,
  isBeverageType,
  isWortBased,
  type BeveragePhase,
} from '@/lib/beverageTypes'

interface ContractStep {
  key: string
  label: string
  phase: string
  optional: boolean
  wait_hours: number | null
}
interface ContractType {
  key: string
  label: string
  wort: boolean
  steps: ContractStep[]
}
interface Contract {
  default: string
  types: ContractType[]
}

const CONTRACT_FILE = resolve(
  __dirname,
  '../../../backend/tests/fixtures/beverage_types_contract.json'
)
const contract = JSON.parse(readFileSync(CONTRACT_FILE, 'utf-8')) as Contract

const PHASES: BeveragePhase[] = ['planning', 'brewing', 'fermenting', 'conditioning', 'complete']

describe('the contract with the backend', () => {
  it('has the same types in the same order', () => {
    expect([...BEVERAGE_TYPES]).toEqual(contract.types.map((type) => type.key))
    expect(Object.keys(BEVERAGE_TYPE_DEFINITIONS)).toEqual(contract.types.map((type) => type.key))
  })

  it('has the same default', () => {
    expect(DEFAULT_BEVERAGE_TYPE).toBe(contract.default)
  })

  it.each(contract.types)('$key has the same label and the same steps', (type) => {
    const definition = beverageTypeDefinition(type.key)

    expect(definition.key).toBe(type.key)
    expect(definition.label).toBe(type.label)
    // Whether a batch of it has an efficiency, a bitterness and a colour.
    expect(definition.wort).toBe(type.wort)
    expect(isWortBased(type.key)).toBe(type.wort)
    expect(
      definition.steps.map((step) => ({
        key: step.key,
        label: step.label,
        phase: step.phase,
        optional: step.optional,
        wait_hours: step.waitHours,
      }))
    ).toEqual(type.steps)
  })
})

describe('every type is fully defined', () => {
  it.each([...BEVERAGE_TYPES])('%s names all five phases', (key) => {
    for (const phase of PHASES) {
      const text = beveragePhaseText(key, phase)
      expect(text.label, `${key}/${phase} label`).not.toBe('')
      expect(text.description, `${key}/${phase} description`).not.toBe('')
    }
  })

  it.each([...BEVERAGE_TYPES])('%s has an icon, a badge and a labelled icon for every step', (key) => {
    const definition = BEVERAGE_TYPE_DEFINITIONS[key]

    expect(definition.icon).toMatch(/^mdi:[a-z0-9-]+$/)
    for (const theme of ['light', 'dark'] as const) {
      expect(labelContrast(definition.badgeClass, theme)).toBeGreaterThanOrEqual(4.5)
    }
    const keys = definition.steps.map((step) => step.key)
    expect(new Set(keys).size).toBe(keys.length)
    for (const step of definition.steps) {
      expect(step.label, step.key).not.toBe('')
      expect(step.icon, step.key).toMatch(/^mdi:[a-z0-9-]+$/)
    }
  })
})

describe('beer is what the app already was', () => {
  it('has the guided brew day as its steps', () => {
    expect(
      beverageSteps('beer').map(({ key, label, icon }) => ({ key, label, icon }))
    ).toEqual(BREW_DAY_PHASES)
    expect(beverageSteps('beer', 'brewing')).toHaveLength(BREW_DAY_PHASES.length)
    expect(beverageSteps('beer', 'fermenting')).toEqual([])
  })

  it('keeps the phase names the batch page has always shown', () => {
    expect(PHASES.map((phase) => beveragePhaseText('beer', phase).label)).toEqual([
      'Planning',
      'Brewing',
      'Fermentation',
      'Conditioning',
      'Complete',
    ])
  })

  it('offers the recipe editor its own ingredient lists, and hops', () => {
    const { ingredients } = BEVERAGE_TYPE_DEFINITIONS.beer

    expect(ingredients.hops).toBe(true)
    expect(ingredients.fermentableTypes).toBe(FERMENTABLE_TYPES)
    expect(ingredients.miscTypes).toBe(MISC_TYPES)
    expect(ingredients.miscUses).toBe(MISC_USES)
    expect(ingredients.yeastTypes).toBe(YEAST_TYPES)
  })

  it('holds the one copy of the option lists, which the recipe editor passes on', () => {
    // The lists moved here from the editor; the editor still exports them
    // under the same names, and they are the same arrays -- `optionFor` in
    // the editor tells the misc types apart by identity.
    expect(recipeEditor.FERMENTABLE_TYPES).toBe(FERMENTABLE_TYPES)
    expect(recipeEditor.MISC_TYPES).toBe(MISC_TYPES)
    expect(recipeEditor.MISC_USES).toBe(MISC_USES)
    expect(recipeEditor.YEAST_TYPES).toBe(YEAST_TYPES)
    // What a beer recipe's selects offered before the move, word for word.
    expect(FERMENTABLE_TYPES).toEqual(['Grain', 'Sugar', 'Extract', 'Dry Extract', 'Adjunct'])
    expect(YEAST_TYPES).toEqual(['Ale', 'Lager', 'Wheat', 'Wine', 'Champagne'])
    expect(MISC_TYPES).toEqual(['Spice', 'Fining', 'Water Agent', 'Herb', 'Flavor', 'Other'])
    expect(MISC_USES).toEqual(['Boil', 'Mash', 'Primary', 'Secondary', 'Bottling'])
  })

  it('has every planning card, a brew day and the brew day\'s own cleaning list', () => {
    const beer = BEVERAGE_TYPE_DEFINITIONS.beer
    expect(beer.planningCards).toEqual([
      'style', 'equipment', 'waterVolumes', 'fermentables', 'hops', 'miscs',
      'waterProfile', 'waterAdditions', 'mashProfile', 'boilSchedule', 'yeast', 'fermentationProfile',
    ])
    expect(beer.wort).toBe(true)
    expect(beer.noun).toBe('beer')
    expect(beer.brewDay.name).toBe('Brew Day')
    expect(beer.brewDay.startLabel).toBe('Start Brew Day')
    expect(beer.cleaningTasks).toBe(BREW_DAY_CLEANING_TASKS)
    expect(beer.schedule).toEqual({ skip: [], rename: {} })
  })

  it('can be created', () => {
    expect(BEVERAGE_TYPE_DEFINITIONS.beer.creatable).toBe(true)
  })
})

describe('cider', () => {
  const cider = BEVERAGE_TYPE_DEFINITIONS.cider

  it('calls its second phase Must, and keeps the other four names', () => {
    expect(PHASES.map((phase) => beveragePhaseText('cider', phase).label)).toEqual([
      'Planning',
      'Must',
      'Fermentation',
      'Conditioning',
      'Complete',
    ])
  })

  it('has no mash, boil or hops anywhere in its definition', () => {
    expect(cider.ingredients.hops).toBe(false)
    expect(cider.steps.map((step) => step.key)).not.toEqual(
      expect.arrayContaining(['mashing', 'boil', 'chilling'])
    )
    for (const card of ['hops', 'mashProfile', 'boilSchedule', 'waterProfile'] as const) {
      expect(cider.planningCards).not.toContain(card)
    }
    for (const figure of ['ibu', 'colour', 'buGu', 'efficiency'] as const) {
      expect(cider.figures).not.toContain(figure)
    }
  })

  it('has juice among its fermentables', () => {
    expect(cider.ingredients.fermentableTypes).toContain('Juice')
  })

  it('makes its must on the day, and stabilises and sweetens after fermenting', () => {
    expect(beverageSteps('cider', 'brewing').map((step) => step.key)).toEqual([
      'prepare_must',
      'treat_must',
      'pitch',
      'cleaning',
    ])
    expect(beverageSteps('cider', 'fermenting').map((step) => step.key)).toEqual([
      'stabilise',
      'back_sweeten',
    ])
  })

  it('can be created as a recipe, and brewed', () => {
    expect(cider.creatable).toBe(true)
    expect(creatableBeverageTypes().map((type) => type.key)).toEqual(['beer', 'cider'])
    // Every type's batch screens exist, so nothing is held back with a hint.
    for (const key of BEVERAGE_TYPES) {
      expect(beverageTypeDefinition(key).brewable, key).toBe(true)
      expect(beverageTypeDefinition(key).brewHint, key).toBe('')
    }
  })
})

describe('reading a row', () => {
  it('knows its types', () => {
    expect(isBeverageType('cider')).toBe(true)
    expect(isBeverageType('Cider')).toBe(false)
    expect(isBeverageType(undefined)).toBe(false)
  })

  it.each([undefined, null, '', 'sake', 7])('reads %s as beer', (value) => {
    expect(beverageTypeOf(value)).toBe('beer')
    expect(beverageTypeDefinition(value).label).toBe('Beer')
  })

  it('lists the types a list holds, in definition order', () => {
    expect(beverageTypesInUse([])).toEqual([])
    expect(beverageTypesInUse(null)).toEqual([])
    expect(beverageTypesInUse([{}, { beverage_type: 'beer' }])).toEqual(['beer'])
    expect(beverageTypesInUse([{ beverage_type: 'cider' }, {}])).toEqual(['beer', 'cider'])
    expect(beverageTypesInUse([{ beverage_type: 'cider' }])).toEqual(['cider'])
  })
})
