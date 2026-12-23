/**
 * What spices, fruit, wood and the rest give.
 *
 * `gives` is the amount for one gram in a litre, on the scale of
 * `strength.ts`: coriander at 4 is clear from half a gram in a litre, which
 * is about what a witbier takes. Special names are above general ones. An
 * empty `gives` is known and has no taste to look for: finings, nutrients,
 * salts for the water.
 */
import type { FlavourOrigin } from './types'

export interface AdditionKind {
  aliases: readonly string[]
  gives: Readonly<Partial<Record<string, number>>>
  origin?: FlavourOrigin
  /** Grams each, for an amount given in pieces ("2 each"). */
  piece?: number
}

const PLAIN_FRUIT = 0.02
const LOUD_FRUIT = 0.035

export const ADDITIONS: readonly AdditionKind[] = [
  // --- Nothing to taste -------------------------------------------------------------
  {
    aliases: [
      'irish moss', 'whirlfloc', 'protafloc', 'carrageenan', 'gelatin', 'gelatine', 'isinglass', 'biofine', 'kieselsol', 'chitosan', 'bentonite', 'pvpp', 'polyclar', 'finings', 'super kleer', 'clarity ferm', 'brewers clarex', 'pectic enzyme', 'pectolase', 'pectinase', 'amylase', 'glucoamylase', 'enzyme',
      'nutrient', 'fermaid', 'servomyces', 'dap', 'diammonium phosphate', 'yeast energizer', 'go ferm', 'zinc',
      'gypsum', 'calcium sulfate', 'calcium sulphate', 'calcium chloride', 'epsom', 'magnesium sulfate', 'magnesium sulphate', 'magnesium chloride', 'baking soda', 'sodium bicarbonate', 'chalk', 'calcium carbonate', 'slaked lime', 'pickling lime', 'calcium hydroxide',
      'phosphoric acid', 'ascorbic acid', 'vitamin c', 'campden', 'metabisulphite', 'metabisulfite', 'sorbate', 'sulphite', 'sulfite', 'ph 5 2', 'antifoam', 'fermcap', 'brewtan', 'rice hulls', 'priming sugar', 'dextrose', 'corn sugar', 'table sugar', 'sugar', 'xanthan', 'carbonation drops', 'activated carbon',
    ],
    gives: {},
  },

  // --- Sour and salt -----------------------------------------------------------------
  { aliases: ['lactobacillus', 'lacto', 'souring culture', 'sour pitch', 'yoghurt', 'yogurt'], gives: { tart: 0 } }, // A culture grows: `contributions.ts` counts it whole.
  { aliases: ['lactic acid', 'lactic', 'laktol', 'milchsaure'], gives: { tart: 0.7 } },
  { aliases: ['malic acid', 'acid blend'], gives: { 'sharp-apple': 1.2 } },
  { aliases: ['citric acid', 'tartaric acid'], gives: { tart: 0.8 } },
  { aliases: ['tannin', 'tannins'], gives: { 'apple-skin': 7 } },
  { aliases: ['salt', 'sea salt', 'table salt', 'sodium chloride', 'kosher salt'], gives: { salty: 1.5 } },

  // --- Wood and spirits ------------------------------------------------------------------
  { aliases: ['bourbon', 'whisky', 'whiskey', 'rum', 'cognac', 'brandy', 'spirit', 'spirits', 'barrel'], gives: { spirits: 0.5, oak: 0.5, vanilla: 0.25 } },
  { aliases: ['american oak'], gives: { oak: 0.9, vanilla: 0.5, coconut: 0.3 } },
  { aliases: ['oak', 'oak chips', 'oak cubes', 'oak spiral', 'eiche', 'wood chips'], gives: { oak: 0.9, vanilla: 0.35 } },
  { aliases: ['liquid smoke'], gives: { campfire: 20 } },

  // --- Spices and herbs ------------------------------------------------------------------
  { aliases: ['coriander', 'cilantro', 'koriander'], gives: { coriander: 4 } },
  { aliases: ['orange peel', 'sweet orange', 'bitter orange', 'orange zest', 'curacao', 'orange', 'tangerine', 'mandarin', 'clementine', 'blood orange'], gives: { orange: 2.6 } },
  { aliases: ['grapefruit', 'pomelo'], gives: { grapefruit: 2.6 } },
  { aliases: ['lemongrass', 'lemon grass'], gives: { lemon: 1.4 } },
  { aliases: ['lemon', 'lime', 'yuzu', 'citron', 'bergamot'], gives: { lemon: 2.6 } },
  { aliases: ['fresh ginger', 'ginger root', 'ginger fresh', 'gingerroot'], gives: { 'baking-spice': 0.5 } },
  { aliases: ['cinnamon', 'cassia', 'nutmeg', 'allspice', 'cardamom', 'mace', 'pumpkin spice', 'pumpkin pie spice', 'gingerbread', 'mulling spices', 'mixed spice', 'ginger'], gives: { 'baking-spice': 5 }, piece: 3 },
  { aliases: ['clove', 'cloves'], gives: { clove: 12 } },
  { aliases: ['star anise', 'anise', 'aniseed', 'licorice', 'liquorice', 'fennel'], gives: { treacle: 4 }, piece: 1 },
  { aliases: ['peppercorn', 'peppercorns', 'black pepper', 'pink pepper', 'sichuan pepper', 'szechuan pepper', 'grains of paradise', 'paradise seed'], gives: { pepper: 6 } },
  { aliases: ['vanilla', 'vanilla bean', 'vanilla beans', 'vanilla extract', 'vanilla pod', 'vanilla pods', 'tonka'], gives: { vanilla: 9 }, piece: 3 },
  { aliases: ['juniper', 'juniper berries', 'spruce', 'spruce tips', 'pine needles', 'fir tips'], gives: { pine: 1.6 } },
  { aliases: ['elderflower', 'elder flower', 'elderflowers', 'lavender', 'rose', 'rose petals', 'chamomile', 'camomile', 'heather', 'jasmine', 'honeysuckle'], gives: { flowers: 2.2 } },
  { aliases: ['hibiscus'], gives: { flowers: 0.8, tart: 0.6 } },
  { aliases: ['mint', 'thyme', 'basil', 'sage', 'rosemary', 'yarrow', 'woodruff', 'sweet gale', 'bog myrtle', 'tea', 'green tea', 'earl grey'], gives: { herbs: 1.6 } },

  // --- Dark and sweet ---------------------------------------------------------------------
  { aliases: ['coffee', 'coffe', 'espresso', 'cold brew'], gives: { coffee: 0.7 } },
  { aliases: ['cocoa', 'cacao', 'cocoa nibs', 'cacao nibs', 'chocolate'], gives: { chocolate: 0.4 } },
  { aliases: ['coconut'], gives: { coconut: 0.13 } },
  { aliases: ['almond', 'almonds', 'hazelnut', 'hazelnuts', 'pecan', 'pecans', 'walnut', 'walnuts', 'peanut', 'peanuts', 'peanut butter'], gives: { nuts: 0.1 } },
  { aliases: ['molasses', 'treacle'], gives: { treacle: 0.4 } },
  { aliases: ['caramel', 'toffee', 'dulce de leche'], gives: { caramel: 0.1 } },
  { aliases: ['honey'], gives: { honey: 0.05 } },
  { aliases: ['maltodextrin'], gives: { full: 0.12 } },

  // --- Fruit ---------------------------------------------------------------------------------
  { aliases: ['raspberry', 'raspberries', 'framboise'], gives: { 'red-fruit': LOUD_FRUIT }, origin: 'fruit' },
  { aliases: ['cherry', 'cherries', 'sour cherry', 'sour cherries', 'morello', 'kriek', 'redcurrant', 'redcurrants', 'red currant', 'red currants', 'cranberry', 'cranberries', 'pomegranate', 'lingonberry'], gives: { 'red-fruit': 0.025 }, origin: 'fruit' },
  { aliases: ['strawberry', 'strawberries', 'blueberry', 'blueberries', 'blackberry', 'blackberries', 'elderberry', 'elderberries', 'gooseberry', 'gooseberries'], gives: { berries: PLAIN_FRUIT }, origin: 'fruit' },
  { aliases: ['blackcurrant', 'blackcurrants', 'black currant', 'black currants', 'cassis'], gives: { berries: LOUD_FRUIT }, origin: 'fruit' },
  { aliases: ['mango', 'pineapple', 'passion fruit', 'passionfruit', 'guava', 'papaya', 'lychee', 'kiwi', 'tropical fruit'], gives: { tropical: 0.03 }, origin: 'fruit' },
  { aliases: ['peach', 'peaches', 'apricot', 'apricots', 'nectarine', 'nectarines'], gives: { peach: PLAIN_FRUIT }, origin: 'fruit' },
  { aliases: ['raisin', 'raisins', 'plum', 'plums', 'prune', 'prunes', 'fig', 'figs', 'date', 'dates'], gives: { raisin: 0.06 }, origin: 'fruit' },
  { aliases: ['apple', 'apples'], gives: { 'fresh-apple': PLAIN_FRUIT }, origin: 'fruit' },
  { aliases: ['pear', 'pears'], gives: { 'ripe-apple': PLAIN_FRUIT }, origin: 'fruit' },
  { aliases: ['banana', 'bananas'], gives: { banana: PLAIN_FRUIT }, origin: 'fruit' },
  { aliases: ['rhubarb'], gives: { tart: 0.025 }, origin: 'fruit' },
]

/** Kinds of addition that never have a taste of their own, whatever they are called. */
export const TASTELESS_TYPES: ReadonlySet<string> = new Set(['fining', 'water agent', 'water treatment', 'nutrient', 'enzyme', 'stabiliser'])
