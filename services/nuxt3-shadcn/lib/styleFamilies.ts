/**
 * How HoppyBrew groups styles: which family a style belongs to, when two
 * guidelines mean the same style, and which styles have a taste.
 *
 * The style tables hold names and numbers, and hardly any grouping: a style's
 * category is empty or as wide as "Ale". So the grouping is made here from the
 * style's name. It is HoppyBrew's own, written for home brewers, and comes
 * from no guideline: no text of one is in this file, only style names.
 *
 * Three tables, each read from the top:
 *
 * - `FAMILY_RULES`: the first rule a name matches is its family. A name that
 *   matches none is in "Other", which a test lists, so a style that arrives
 *   with a new edition is noticed.
 * - `SAME_STYLE` / `WITHIN_STYLE`: names that mean one style, and names that
 *   are one kind of a wider style. A pair that is only similar is left out:
 *   a recipe with no sure match is drawn nowhere.
 * - `TASTES`: the "Find by taste" page, as rules over families and names, so
 *   a style somebody adds is found without editing a list.
 *
 * Nothing here touches Vue or the network.
 */
import { beverageTypeOf } from '@/lib/beverageTypes'
import { tx } from '@/lib/translate'

/** What the groupings read of a style, or of a recipe's style. */
export interface NamedStyle {
  name?: string | null
  beverage_type?: string | null
}

// ── Names ─────────────────────────────────────────────────────────────────────

/** Written alike in two guidelines, but not the same beer. Read before anything is rewritten. */
const NOT_WHAT_IT_SAYS: Record<string, string> = {
  // The BJCP's "Czech Pale Lager" is the light everyday one (3 to 4 %). What
  // the Brewers Association calls "Czech-Style Pale Lager" is its Premium one.
  'czech-style pale lager': 'czech premium pale lager',
}

/** Two spellings of one word. */
const SPELLINGS: [RegExp, string][] = [
  [/\bkoelsch\b/g, 'kolsch'],
  [/\bmaerzen\b/g, 'marzen'],
  [/\b(pilsener|pilsen|pils)\b/g, 'pilsner'],
  [/\bindia pale ale\b/g, 'ipa'],
  [/\bneipa\b/g, 'new england ipa'],
  [/\bbarley wine\b/g, 'barleywine'],
  [/\bwheat wine\b/g, 'wheatwine'],
  [/\bblond\b/g, 'blonde'],
  [/\bhefe weizen\b/g, 'hefeweizen'],
]

/** A name in lower case, without accents, punctuation, "-Style" and spelling differences. */
function plainName(name: string): string {
  let plain = name
    .normalize('NFD')
    .replace(/[\u0300-\u036F]/g, '')
    .toLowerCase()
    .replace(/[-\s]style\b/g, ' ')
    .replace(/[^a-z0-9]+/g, ' ')
    .trim()
  for (const [spelling, word] of SPELLINGS) plain = plain.replace(spelling, word)
  return plain
}

/** Names that mean one style: the first is the key, the rest are other guidelines' names for it. */
const SAME_STYLE: string[][] = [
  ['american light lager'],
  ['american lager'],
  ['cream ale', 'american cream ale'],
  ['munich helles', 'helles'],
  ['festbier', 'german oktoberfest festbier'],
  ['german helles exportbier', 'dortmunder european export'],
  ['german pilsner'],
  ['german leichtbier'],
  ['kolsch', 'german kolsch'],
  ['altbier', 'german altbier'],
  ['marzen', 'german marzen'],
  ['schwarzbier', 'german schwarzbier'],
  ['rauchbier', 'bamberg marzen rauchbier'],
  ['helles bock', 'german heller bock maibock'],
  ['dunkles bock', 'traditional german bock'],
  ['doppelbock', 'german doppelbock'],
  ['eisbock', 'german eisbock'],
  ['weissbier', 'south german weissbier', 'south german hefeweizen', 'hefeweizen'],
  ['dunkles weissbier', 'south german dunkel weizen'],
  ['weizenbock', 'south german weizenbock'],
  ['kellerbier', 'historical beer kellerbier', 'kellerbier or zwickelbier'],
  ['california common', 'california common beer'],
  ['blonde ale', 'golden or blonde ale'],
  ['american amber ale', 'american amber red ale'],
  ['american ipa'],
  ['hazy ipa', 'juicy or hazy ipa', 'new england ipa'],
  ['west coast ipa', 'west coast india pale'],
  ['double ipa', 'american imperial or double ipa', 'imperial ipa'],
  ['juicy or hazy imperial ipa', 'juicy or hazy imperial or double ipa'],
  ['english ipa', 'british ipa'],
  ['ordinary bitter'],
  ['best bitter', 'special bitter or best bitter'],
  ['strong bitter', 'extra special bitter'],
  ['english pale ale', 'classic english pale ale'],
  ['dark mild', 'english dark mild ale'],
  ['british brown ale', 'english brown ale'],
  ['english porter', 'brown porter'],
  ['scottish light', 'scottish light ale'],
  ['scottish heavy', 'scottish heavy ale'],
  ['scottish export', 'scottish export ale'],
  ['wee heavy', 'scotch ale or wee heavy', 'scotch ale'],
  ['irish stout', 'classic irish dry stout', 'irish dry stout'],
  ['sweet stout', 'sweet stout or cream stout'],
  ['foreign extra stout', 'export stout'],
  ['english barleywine', 'british barleywine ale'],
  ['american barleywine', 'american barleywine ale'],
  ['wheatwine', 'american wheatwine ale'],
  ['witbier', 'belgian witbier'],
  ['saison', 'classic saison', 'classic french belgian saison'],
  ['biere de garde', 'french biere de garde'],
  ['belgian blonde ale'],
  ['belgian pale ale', 'belgian speciale belge'],
  ['belgian golden strong ale', 'belgian strong blonde ale'],
  ['belgian dark strong ale', 'belgian strong dark ale'],
  ['berliner weisse', 'berliner weisse ale'],
  ['gose', 'leipzig gose'],
  ['lambic', 'belgian lambic'],
  ['gueuze', 'traditional belgian gueuze'],
  ['fruit lambic', 'belgian fruit lambic'],
  ['american fruited sour ale', 'fruited american sour ale'],
  ['chocolate beer', 'chocolate or cocoa beer'],
  ['chili beer', 'chili pepper beer'],
  ['fruit cider', 'fruited cider'],
  ['spiced cider', 'botanical or spiced cider'],
]

/** A style that is one kind of a wider one: its key, and the wider style's. */
const WITHIN_STYLE: Record<string, string[]> = {
  'west coast ipa': ['american ipa'],
  'white ipa': ['specialty ipa'],
  'belgian ipa': ['specialty ipa'],
  'juicy or hazy imperial ipa': ['hazy ipa'],
  'american imperial stout': ['imperial stout'],
  'british imperial stout': ['imperial stout'],
  'pumpkin spice beer': ['pumpkin squash or pumpkin spice beer'],
  'pumpkin squash beer': ['pumpkin squash or pumpkin spice beer'],
  'american stout': ['american black ale or american stout'],
  'belgian quadrupel': ['belgian dark strong ale'],
  'flanders red ale': ['belgian flanders oud bruin or oud red ale'],
  'oud bruin': ['belgian flanders oud bruin or oud red ale'],
  'contemporary gose': ['gose'],
  doppelbock: ['german doppelbock or eisbock'],
  eisbock: ['german doppelbock or eisbock'],
  'helles bock': ['german bock or maibock'],
  'dunkles bock': ['german bock or maibock'],
  festbier: ['dortmunder export or german oktoberfest'],
  'german helles exportbier': ['dortmunder export or german oktoberfest'],
  'dark mild': ['english mild or bitter'],
  'ordinary bitter': ['english mild or bitter'],
  'english barleywine': ['barleywine ale'],
  'american barleywine': ['barleywine ale'],
  'old ale': ['old ale strong ale or aged beer'],
}

const KEY_OF = new Map(SAME_STYLE.flatMap(([key, ...names]) => names.map((name) => [name, key as string] as const)))

/** One key for the names that mean one style; '' for no name. */
export function styleKey(name: string | null | undefined): string {
  if (!name) return ''
  const exception = NOT_WHAT_IT_SAYS[name.trim().toLowerCase()]
  if (exception) return exception
  const plain = plainName(name)
  return KEY_OF.get(plain) ?? plain
}

/** The keys of the wider styles a style is one kind of. */
export const widerStyleKeys = (key: string): string[] => WITHIN_STYLE[key] ?? []

// ── Families ──────────────────────────────────────────────────────────────────

export type StyleFamilyKey =
  | 'pilsner'
  | 'pale-lager'
  | 'dark-lager'
  | 'bock'
  | 'hybrid'
  | 'wheat'
  | 'pale-ale'
  | 'ipa'
  | 'amber'
  | 'bitter'
  | 'porter'
  | 'stout'
  | 'strong'
  | 'belgian'
  | 'sour'
  | 'flavoured'
  | 'other'
  | 'cider'

export interface StyleFamily {
  key: StyleFamilyKey
  label: string
  /** The `BeerGlass` shape its heading shows. A cider's shows the drink's own icon. */
  glass: string
}

/** In the order the chart shows them: pale to dark, then strong, then the odd ones. */
export const STYLE_FAMILIES: readonly StyleFamily[] = [
  { key: 'pilsner', label: tx('Pilsner'), glass: 'pilsner' },
  { key: 'pale-lager', label: tx('Pale lager'), glass: 'mug' },
  { key: 'dark-lager', label: tx('Amber and dark lager'), glass: 'mug' },
  { key: 'bock', label: tx('Bock'), glass: 'mug' },
  { key: 'hybrid', label: tx('Kölsch, altbier and cream ale'), glass: 'stange' },
  { key: 'wheat', label: tx('Wheat and rye beer'), glass: 'weizen' },
  { key: 'pale-ale', label: tx('Pale and blonde ale'), glass: 'pint' },
  { key: 'ipa', label: 'IPA', glass: 'ipa' },
  { key: 'amber', label: tx('Amber and red ale'), glass: 'pint' },
  { key: 'bitter', label: tx('Bitter, mild and brown ale'), glass: 'pint' },
  { key: 'porter', label: tx('Porter'), glass: 'pint' },
  { key: 'stout', label: tx('Stout'), glass: 'stout' },
  { key: 'strong', label: tx('Barleywine and strong ale'), glass: 'snifter' },
  { key: 'belgian', label: tx('Belgian and French ale'), glass: 'goblet' },
  { key: 'sour', label: tx('Sour and wild'), glass: 'tulip' },
  { key: 'flavoured', label: tx('Fruit, spice, smoke and wood'), glass: 'tulip' },
  { key: 'other', label: tx('Other'), glass: 'pint' },
  { key: 'cider', label: tx('Cider and perry'), glass: 'tulip' },
]

/**
 * Read from the top, over `plainName`. A narrow rule stands above a wide one:
 * a coffee stout is a stout before it is a beer with coffee, and an "India
 * Pale Lager" is a lager, not an IPA.
 */
const FAMILY_RULES: [RegExp, StyleFamilyKey][] = [
  [/\b(cider|perry|applewine)\b/, 'cider'],
  [/\b(sour|berliner|gose|lambic|gueuze|bruin|flanders|brett|wild|spontaneous|spontaneously|mixed (culture|fermentation))\b/, 'sour'],
  [/\bnon alcohol(ic)?\b/, 'other'],
  [/\bstout\b/, 'stout'],
  [/\bporter\b/, 'porter'],
  // The Brewers Association's "Black Ale" is a dark IPA.
  [/\bipa\b|\bindia pale$|\bblack ale\b/, 'ipa'],
  [/\b(smoke|smoked|rauchbier|grodziskie|fruit|fruited|grape|pumpkin|squash|field|chili|herb|spice|spiced|tea|chocolate|cocoa|coffee|honey|dessert|pastry|vegetable|seasonal|wood|barrel)\b/, 'flavoured'],
  [/weizen|\b(weissbier|weisse|witbier|wheat|schoeps|rye|hefe)\b/, 'wheat'],
  [/bock\b/, 'bock'],
  [/\b(belgian|belgo|saison|biere de garde|dubbel|tripel|quadrupel|abbey|trappist)\b/, 'belgian'],
  [/\b(barleywine|wheatwine|adambier|old ale|wee heavy|scotch ale|strong ale|strong beer)\b/, 'strong'],
  [/\b(kolsch|altbier|cream ale|common)\b/, 'hybrid'],
  [/\bpilsner\b|\bczech (premium )?pale lager\b/, 'pilsner'],
  [/\b(vienna|marzen|dunkel|schwarzbier|rotbier)\b|\b(amber|dark) lager\b/, 'dark-lager'],
  [/\b(amber|red) (red )?ale\b/, 'amber'],
  [/\b(bitter|mild|brown ale|scottish|esb)\b/, 'bitter'],
  [/\b(pale ale|blonde|golden|summer ale|sparkling ale)\b/, 'pale-ale'],
  [/\b(lager|helles|exportbier|export|festbier|oktoberfest|leichtbier|kellerbier|malt liquor)\b/, 'pale-lager'],
]

/** The family of a style, by its name; "Other" when no rule knows it. */
export function styleFamilyOf(style: NamedStyle): StyleFamilyKey {
  if (beverageTypeOf(style.beverage_type) === 'cider') return 'cider'
  const plain = plainName(style.name ?? '')
  return FAMILY_RULES.find(([rule]) => rule.test(plain))?.[1] ?? 'other'
}

// ── Tastes ────────────────────────────────────────────────────────────────────

/** Styles of these families; with `name`, only those whose key matches it, and with `not`, none that matches that. */
interface TasteRule {
  families: StyleFamilyKey[]
  name?: RegExp
  not?: RegExp
}

export interface TasteChoice {
  /** In the address, so it stays as it is once published. */
  key: string
  label: string
  /** One line about what to expect in the glass. */
  hint: string
  rules: TasteRule[]
}

export interface Taste {
  key: string
  label: string
  icon: string
  choices: TasteChoice[]
}

export const TASTES: readonly Taste[] = [
  {
    key: 'hoppy',
    label: tx('Hoppy'),
    icon: 'lucide:hop',
    choices: [
      {
        key: 'crisp',
        label: tx('Crisp, clean, bitter'),
        hint: tx('Pale lagers where the hops do the talking.'),
        rules: [{ families: ['pilsner'] }, { families: ['pale-lager'], name: /hoppy|india pale/ }],
      },
      {
        key: 'light',
        label: tx('Light, easy, floral'),
        hint: tx('Pale ales for more than one glass.'),
        rules: [
          { families: ['pale-ale'], not: /hazy|strong|belgian/ },
          { families: ['ipa'], name: /session/ },
          { families: ['hybrid'], name: /kolsch/ },
        ],
      },
      {
        key: 'dry',
        label: tx('Citrus and pine, dry'),
        hint: tx('Clear and firmly bitter.'),
        rules: [
          { families: ['ipa'], not: /hazy|double|imperial|session|belgian|english|white|experimental/ },
          { families: ['pale-ale'], name: /american (strong )?pale/ },
        ],
      },
      {
        key: 'juicy',
        label: tx('Juicy, soft, hazy'),
        hint: tx('Tropical fruit from the hops, little bite.'),
        rules: [{ families: ['ipa', 'pale-ale'], name: /hazy/ }],
      },
      {
        key: 'earthy',
        label: tx('Earthy, biscuity'),
        hint: tx('The British way: hops with a malt base.'),
        rules: [
          { families: ['bitter'], name: /bitter/ },
          { families: ['ipa', 'pale-ale'], name: /english|british/ },
        ],
      },
      {
        key: 'big',
        label: tx('Big, strong, bitter'),
        hint: tx('A lot of hops and a lot of alcohol.'),
        rules: [
          { families: ['ipa'], name: /double|imperial/ },
          { families: ['amber'], name: /double|imperial|strong/ },
          { families: ['strong'], name: /^american/ },
        ],
      },
    ],
  },
  {
    key: 'malty',
    label: tx('Sweet and malty'),
    icon: 'lucide:wheat',
    choices: [
      {
        key: 'bready',
        label: tx('Bready, light, soft'),
        hint: tx('Fresh bread and a gentle finish.'),
        rules: [
          { families: ['pale-lager'], not: /hoppy|india pale|liquor/ },
          { families: ['hybrid'], name: /cream ale/ },
          { families: ['wheat'], name: /american wheat/ },
        ],
      },
      {
        key: 'toasty',
        label: tx('Toasted, nutty'),
        hint: tx('Bread crust and nuts, not too sweet.'),
        rules: [
          { families: ['dark-lager'], name: /amber|vienna|marzen|rotbier|munich dunkel/ },
          { families: ['hybrid'], name: /altbier|common/ },
          { families: ['bitter'], name: /brown|pale mild/ },
        ],
      },
      {
        key: 'caramel',
        label: tx('Caramel, toffee'),
        hint: tx('Rounder and sweeter, still easy to drink.'),
        rules: [{ families: ['amber'], not: /double|imperial|strong/ }, { families: ['bitter'], name: /scottish/ }],
      },
      {
        key: 'rich',
        label: tx('Rich, warming'),
        hint: tx('Strong malt with raisins and plums. To sip.'),
        rules: [{ families: ['bock'] }, { families: ['strong'] }],
      },
      {
        key: 'oak',
        label: tx('Vanilla, oak'),
        hint: tx('Aged on wood or in a barrel.'),
        rules: [{ families: ['flavoured', 'stout'], name: /wood|barrel/ }],
      },
    ],
  },
  {
    key: 'roasty',
    label: tx('Roasty'),
    icon: 'lucide:coffee',
    choices: [
      {
        key: 'smooth',
        label: tx('Smooth, light body'),
        hint: tx('Dark to look at, easy to drink.'),
        rules: [
          { families: ['dark-lager'], name: /dark|dunkel|schwarzbier/ },
          { families: ['bitter'], name: /dark mild/ },
        ],
      },
      {
        key: 'chocolate',
        label: tx('Chocolate, mild coffee'),
        hint: tx('Softer roast, medium body.'),
        rules: [
          { families: ['porter'], not: /baltic|imperial|strong/ },
          { families: ['flavoured'], name: /chocolate|coffee/ },
          { families: ['stout'], name: /coffee/ },
        ],
      },
      {
        key: 'dry',
        label: tx('Dry, bitter'),
        hint: tx('Black coffee without the sugar.'),
        rules: [
          { families: ['stout'], name: /irish|foreign|american stout/, not: /imperial/ },
          { families: ['ipa'], name: /black ale/ },
        ],
      },
      {
        key: 'creamy',
        label: tx('Creamy, sweet'),
        hint: tx('Coffee with milk, or dessert in a glass.'),
        rules: [
          { families: ['stout'], name: /sweet|oatmeal|tropical/ },
          { families: ['flavoured'], name: /dessert|pastry/ },
        ],
      },
      {
        key: 'intense',
        label: tx('Intense, strong'),
        hint: tx('Thick, dark and high in alcohol.'),
        rules: [
          { families: ['stout'], name: /imperial|strong/ },
          { families: ['porter'], name: /baltic|imperial|strong/ },
        ],
      },
    ],
  },
  {
    key: 'fruity',
    label: tx('Fruity'),
    icon: 'lucide:cherry',
    choices: [
      {
        key: 'banana',
        label: tx('Banana and clove'),
        hint: tx('Wheat beers whose yeast makes the fruit.'),
        rules: [{ families: ['wheat'], name: /weissbier|weizen|weisse/ }],
      },
      {
        key: 'golden',
        label: tx('Pear and orange, golden'),
        hint: tx('Belgian yeast in a pale beer, often strong.'),
        rules: [{ families: ['belgian'], name: /blonde|golden|tripel|single|pale ale|table|session|belgo|specialty ale/ }, { families: ['ipa'], name: /belgian/ }],
      },
      {
        key: 'dried',
        label: tx('Plum and raisin, dark'),
        hint: tx('Belgian yeast in a dark, strong beer.'),
        rules: [{ families: ['belgian'], name: /dubbel|quadrupel|dark strong/ }],
      },
      {
        key: 'real',
        label: tx('Made with fruit'),
        hint: tx('Fruit goes into the fermenter.'),
        rules: [{ families: ['flavoured'], name: /fruit|grape|field/ }],
      },
      {
        key: 'sour',
        label: tx('Fruit and sour'),
        hint: tx('Sharp, like berries.'),
        rules: [{ families: ['sour'], name: /fruit/ }],
      },
      {
        key: 'cider',
        label: tx('Fruit in a cider'),
        hint: tx('Apples with another fruit.'),
        rules: [{ families: ['cider'], name: /fruit/ }],
      },
    ],
  },
  {
    key: 'spicy',
    label: tx('Spicy'),
    icon: 'lucide:flame',
    choices: [
      {
        key: 'peppery',
        label: tx('Peppery, dry'),
        hint: tx('The spice comes from the yeast.'),
        rules: [{ families: ['belgian'], name: /saison|tripel|golden strong|biere de garde/ }],
      },
      {
        key: 'citrus',
        label: tx('Coriander and orange peel'),
        hint: tx('Light, cloudy and fresh.'),
        rules: [
          { families: ['wheat'], name: /witbier/ },
          { families: ['ipa'], name: /white/ },
          { families: ['sour'], name: /gose/ },
        ],
      },
      {
        key: 'rye',
        label: tx('Rye bread'),
        hint: tx('A dry, grainy bite.'),
        rules: [{ families: ['wheat'], name: /rye/ }],
      },
      {
        key: 'added',
        label: tx('Spices, herbs, chili'),
        hint: tx('The brewer adds them.'),
        rules: [{ families: ['flavoured'], name: /spice|herb|chili|pumpkin|squash|tea|seasonal/ }],
      },
      {
        key: 'smoky',
        label: tx('Smoky'),
        hint: tx('Campfire and smoked meat.'),
        rules: [{ families: ['flavoured', 'porter'], name: /smoke|rauchbier|grodziskie/ }],
      },
      {
        key: 'cider',
        label: tx('Spices in a cider'),
        hint: tx('Apples with ginger, cinnamon or hops.'),
        rules: [{ families: ['cider'], name: /spiced/ }],
      },
    ],
  },
  {
    key: 'tart',
    label: tx('Tart'),
    icon: 'lucide:citrus',
    choices: [
      {
        key: 'light',
        label: tx('Light, lemony'),
        hint: tx('Low in alcohol and very fresh.'),
        rules: [{ families: ['sour'], name: /berliner|gose|straight sour|sour ale/, not: /fruit|flanders|spontaneous/ }],
      },
      {
        key: 'fruit',
        label: tx('With fruit'),
        hint: tx('Sharp, like berries.'),
        rules: [{ families: ['sour'], name: /fruit/ }],
      },
      {
        key: 'funky',
        label: tx('Funky, dry'),
        hint: tx('Wild yeast: hay, leather, old barrels.'),
        rules: [{ families: ['sour'], name: /lambic|gueuze|brett|wild|spontaneous|mixed|barrel/, not: /fruit/ }],
      },
      {
        key: 'vinous',
        label: tx('Sour cherry, malty'),
        hint: tx('Red-brown, close to red wine.'),
        rules: [{ families: ['sour'], name: /flanders|bruin/ }],
      },
    ],
  },
  {
    key: 'apple',
    label: tx('Apple and pear'),
    icon: 'lucide:apple',
    choices: [
      {
        key: 'fresh',
        label: tx('Fresh, crisp apple'),
        hint: tx('Clean and light, dry to medium.'),
        rules: [{ families: ['cider'], name: /common cider|low tannin|varietal|apple cider/ }],
      },
      {
        key: 'tannic',
        label: tx('Dry, tannic'),
        hint: tx('Cider apples that grip like red wine or strong tea.'),
        rules: [{ families: ['cider'], name: /heirloom cider|english|french|^tannic/ }],
      },
      {
        key: 'sharp',
        label: tx('Sharp, sour'),
        hint: tx('Farmhouse ciders with a vinegar edge.'),
        rules: [{ families: ['cider'], name: /spanish/ }],
      },
      {
        key: 'strong',
        label: tx('Sweet or strong'),
        hint: tx('More alcohol, for a small glass.'),
        rules: [{ families: ['cider'], name: /ice|fire|applewine|new england/, not: /spiced/ }],
      },
      {
        key: 'flavoured',
        label: tx('With fruit, spice or oak'),
        hint: tx('Apples and something more.'),
        rules: [{ families: ['cider'], name: /fruit|spiced|experimental/, not: /perry/ }],
      },
      {
        key: 'pear',
        label: tx('Pear'),
        hint: tx('Perry: made from pears, softer than cider.'),
        rules: [{ families: ['cider'], name: /perry/ }],
      },
    ],
  },
]

/** Whether a style belongs to a finer taste choice. */
export function styleHasTaste(style: NamedStyle, choice: TasteChoice): boolean {
  const family = styleFamilyOf(style)
  const key = styleKey(style.name)
  return choice.rules.some(
    (rule) => rule.families.includes(family) && (!rule.name || rule.name.test(key)) && !rule.not?.test(key)
  )
}
