/**
 * What malts, grains, sugars and extracts give.
 *
 * `gives` is the amount for one per cent of the grain, on the scale of
 * `strength.ts`: crystal malt at 0.3 is a hint of caramel from 2 %, clear
 * from about 7 % and strong from 20 %. A kind with an empty `gives` is known,
 * and leaves no taste of its own.
 *
 * The first kind that fits the name is taken, so the special ones are above
 * the general ones: "smoked wheat malt" is smoked, "chocolate wheat" is a
 * roasted malt. A grain without a kind is judged by its colour
 * (`kindByColour`); without a colour either, it is unknown.
 */
import { ebcToSrm, lovibondToSrm } from '@/lib/colour'

export type Gives = Readonly<Partial<Record<string, number>>>

export interface FermentableKind {
  aliases: readonly string[]
  gives: Gives | 'caramel by colour'
  /** More than this share (per cent) does not taste stronger. */
  cap?: number
}

// Caramel malts taste of what their colour says: light ones sweet, dark ones
// of dried fruit. In SRM, as colours are stored.
const LIGHT_CARAMEL: Gives = { caramel: 0.25, honey: 0.06 }
const CARAMEL: Gives = { caramel: 0.3, toast: 0.04 }
const DARK_CARAMEL: Gives = { caramel: 0.2, raisin: 0.28, treacle: 0.08 }

export function caramelByColour(srm: number | null): Gives {
  if (srm !== null && srm < 35) return LIGHT_CARAMEL
  return srm !== null && srm > 110 ? DARK_CARAMEL : CARAMEL
}

const STOUT_GRAIN: Gives = { coffee: 0.9, 'burnt-toast': 0.2 }

export const FERMENTABLES: readonly FermentableKind[] = [
  // --- Smoke, sour and rye first: the word before "malt" decides --------------
  { aliases: ['peated', 'peat smoked', 'heavily peated'], gives: { campfire: 1.2, earth: 0.3 } },
  { aliases: ['smoked', 'rauchmalz', 'rauch', 'beech smoked', 'cherrywood', 'cherry wood', 'mesquite'], gives: { campfire: 0.18, 'fresh-bread': 0.01 }, cap: 36 },
  { aliases: ['acidulated', 'acid malt', 'sour malt', 'sauermalz', 'sauer'], gives: { tart: 0.1 } },
  { aliases: ['rice hulls', 'oat hulls', 'oat husks', 'hulls'], gives: {} },

  // --- Roasted -----------------------------------------------------------------
  { aliases: ['pale chocolate', 'light chocolate'], gives: { chocolate: 0.7, toast: 0.2, nuts: 0.15 } },
  { aliases: ['carafa special', 'dehusked', 'debittered', 'blackprinz', 'midnight wheat', 'black wheat', 'carafa', 'sinamar', 'roasted malt extract'], gives: { chocolate: 0.45, coffee: 0.45 } },
  { aliases: ['chocolate', 'chocolade', 'chocolat', 'schokolade', 'choc'], gives: { chocolate: 0.9, coffee: 0.3 } },
  { aliases: ['roasted barley', 'roast barley', 'barley roasted', 'roasted unmalted barley', 'stout roasted barley', 'black barley', 'rostgerste'], gives: STOUT_GRAIN },
  { aliases: ['black patent', 'black malt', 'patent malt'], gives: { coffee: 0.5, 'burnt-toast': 0.45 } },
  { aliases: ['coffee malt', 'coffe malt', 'kiln coffee', 'coffee', 'coffe'], gives: { coffee: 0.9, nuts: 0.1 } },
  { aliases: ['special b', 'extra special', 'special w', 'special x', 'double roasted crystal', 'drc', 'caraaroma', 'cara aroma', 'simpsons drc'], gives: { raisin: 0.5, caramel: 0.25, treacle: 0.08 } },

  // --- Dark sugars ---------------------------------------------------------------
  { aliases: ['d 180', 'd 240', 'dark candi', 'candi dark', 'dark belgian candi', 'candi sugar dark', 'candi syrup dark', 'dark candy', 'candy dark', 'candi syrup d 180'], gives: { raisin: 0.5, caramel: 0.3, treacle: 0.1 } },
  { aliases: ['d 90', 'd 45', 'amber candi', 'candi amber', 'candi sugar amber', 'candi syrup amber', 'candied syrup', 'candi syrup amber to dark'], gives: { caramel: 0.3, raisin: 0.15 } },
  { aliases: ['molasses', 'treacle', 'melasse', 'blackstrap'], gives: { treacle: 0.8 } },
  { aliases: ['muscovado', 'brown sugar', 'demerara', 'turbinado', 'panela', 'piloncillo', 'jaggery', 'rapadura', 'golden syrup', 'invert no 2', 'invert no 3', 'invert no 4', 'cassonade'], gives: { caramel: 0.12, treacle: 0.12 } },
  { aliases: ['maple syrup', 'maple'], gives: { caramel: 0.1 } },

  // --- Milk sugar, honey, then what the yeast eats without a trace ------------------------------
  { aliases: ['lactose', 'milk sugar'], gives: {} }, // By weight in the beer: `lactose` in contributions.ts.
  { aliases: ['honey malt', 'brumalt', 'gambrinus honey'], gives: { honey: 0.35, caramel: 0.12 } },
  { aliases: ['honey', 'honning', 'honig', 'miel'], gives: { honey: 0.1 } },
  { aliases: ['candi', 'candy', 'dextrose', 'corn sugar', 'glucose', 'sucrose', 'table sugar', 'cane sugar', 'beet sugar', 'white sugar', 'invert sugar', 'sugar', 'rice syrup', 'corn syrup', 'priming sugar', 'fructose'], gives: {} },

  // --- Toasted ------------------------------------------------------------------------
  { aliases: ['amber extract', 'extract amber', 'amber dme', 'amber lme', 'amber malt extract', 'malt extract amber', 'amber dry malt extract', 'dry malt extract amber', 'dme amber', 'lme amber'], gives: { caramel: 0.045, toast: 0.02, 'fresh-bread': 0.012 } },
  { aliases: ['brown malt', 'brown', 'perla negra'], gives: { toast: 0.3, coffee: 0.2, nuts: 0.15 } },
  { aliases: ['melanoidin', 'melano', 'melanoiden'], gives: { toast: 0.18, honey: 0.12, 'fresh-bread': 0.05 } },
  { aliases: ['aromatic', 'abbey', 'aroma malt'], gives: { toast: 0.14, 'fresh-bread': 0.08 } },
  { aliases: ['biscuit', 'victory', 'amber malt', 'amber', 'special roast'], gives: { biscuit: 0.3, toast: 0.2, nuts: 0.12 } },
  // Any other roasted grain, below the names that have "roast" in them.
  { aliases: ['roasted', 'roast'], gives: STOUT_GRAIN },

  // --- Body --------------------------------------------------------------------------
  { aliases: ['maltodextrin', 'malto dextrin'], gives: { full: 0.3 } },
  { aliases: ['carapils', 'cara pils', 'carafoam', 'dextrin malt', 'dextrin', 'dextrine', 'caramel pils', 'carapilsner', 'chit malt', 'chit'], gives: { full: 0.12 } },

  // --- Caramel malts: what they taste of is decided by the colour -------------------------
  {
    aliases: [
      'crystal', 'caramel', 'cara', 'karamell', 'karamel', 'caramalt', 'carahell', 'carared', 'caraamber', 'caramunich', 'caramunch', 'caravienna',
      'caravienne', 'carabelge', 'carabohemian', 'carawheat', 'cararye', 'cararuby', 'caragold', 'carablond', 'carablonde', 'carabrown', 'carastan', 'redx', 'red x',
    ],
    gives: 'caramel by colour',
  },

  // --- Other grains --------------------------------------------------------------------
  { aliases: ['rye', 'roggen', 'roggenmalz'], gives: { rye: 0.14, silky: 0.05 } },
  { aliases: ['oat', 'oats', 'golden naked oats', 'hafer', 'haferflocken', 'oatmeal', 'havre'], gives: { silky: 0.24, porridge: 0.12 } },
  { aliases: ['flaked barley', 'barley flaked', 'barley flakes', 'unmalted barley', 'barley unmalted', 'torrified barley'], gives: { silky: 0.12 } },
  { aliases: ['flaked wheat', 'wheat flaked', 'unmalted wheat', 'wheat unmalted', 'torrified wheat', 'wheat torrified', 'raw wheat', 'wheat flakes'], gives: { silky: 0.09, 'fresh-bread': 0.02 } },
  { aliases: ['wheat', 'weizen', 'weizenmalz', 'hvede', 'froment', 'white wheat'], gives: { 'fresh-bread': 0.032, silky: 0.025 } },
  { aliases: ['spelt', 'dinkel'], gives: { 'fresh-bread': 0.025, nuts: 0.02 } },
  { aliases: ['maize', 'corn', 'grits', 'rice', 'polenta', 'jasmine rice', 'millet', 'sorghum', 'buckwheat'], gives: {} },

  // --- Extract without a better name -----------------------------------------------------
  { aliases: ['extract dark', 'dark extract', 'dark dry malt extract', 'dark dme', 'dark lme', 'dark malt extract', 'malt extract dark', 'dry malt extract dark', 'liquid malt extract dark', 'spraymalt dark', 'dark spraymalt'], gives: { caramel: 0.05, toast: 0.04, raisin: 0.02, 'fresh-bread': 0.01 } },

  // --- Kilned base malts ---------------------------------------------------------------
  { aliases: ['munich', 'munchner', 'muenchner', 'munchener', 'bonlander'], gives: { toast: 0.035, 'fresh-bread': 0.03 } },
  { aliases: ['vienna', 'wiener'], gives: { toast: 0.022, 'fresh-bread': 0.022, biscuit: 0.008 } },
  { aliases: ['mild malt', 'mild'], gives: { toast: 0.02, biscuit: 0.015, nuts: 0.01 } },
  { aliases: ['pilsner', 'pilsen', 'pils', 'pilsener', 'lager malt', 'extra pale premium', 'bohemian', 'barke', 'heidelberg', 'cologne', 'kolsch'], gives: { 'fresh-bread': 0.022, cracker: 0.02 } },
  { aliases: ['extra pale', 'maris otter', 'golden promise', 'pale ale', 'halcyon', 'optic', 'pearl', 'english pale', 'best ale', 'ale malt', 'finest ale', 'simpsons best', 'propino', 'planet'], gives: { biscuit: 0.02, 'fresh-bread': 0.012 } },
  { aliases: ['pale', '2 row', 'two row', '6 row', 'six row', 'base malt', 'brewers malt', 'extract light', 'light extract', 'light', 'extract', 'dme', 'lme', 'spraymalt', 'blond', 'blonde', 'lager'], gives: { 'fresh-bread': 0.016, cracker: 0.008 } },
]

/** A colour in the name, "60L" or "160 EBC", in SRM; for a malt stored without one. */
export function colourInName(name: string): number | null {
  const ebc = /(\d+(?:\.\d+)?)\s*ebc/i.exec(name)
  if (ebc) return ebcToSrm(Number(ebc[1]))
  const lovibond = /(\d+(?:\.\d+)?)\s*°?\s*l(?:ovibond)?\b/i.exec(name)
  return lovibond ? lovibondToSrm(Number(lovibond[1])) : null
}

/**
 * What a grain with a name we do not know gives, by its colour alone. Colour
 * says less than a name, so it counts for less.
 */
export function kindByColour(srm: number): Gives {
  if (srm < 5) return { 'fresh-bread': 0.014 }
  if (srm < 15) return { 'fresh-bread': 0.02, toast: 0.025 }
  if (srm < 140) return { caramel: 0.18 }
  return srm < 260 ? { chocolate: 0.4, coffee: 0.2 } : { coffee: 0.5, chocolate: 0.25 }
}
