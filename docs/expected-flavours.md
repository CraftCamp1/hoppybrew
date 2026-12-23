# Expected flavours

A batch and a recipe can show which flavours to expect from their ingredients:
the [flavour wheel](flavour-wheel.md) with those flavours lit, and a list with
the reason for each. On a batch, what was tasted is marked on the same wheel.
It is there to learn from: see what to expect, taste, compare.

It is on the Conditioning page as the **Flavour** view, and folded under
**Expected flavours** on Planning, on a completed batch and on a recipe.

It is an estimate from the recipe, not a measurement, and it says so. No AI, no
network: the lists below are part of the app. This page is for whoever changes
them.

## Where things are

All of it is in `services/nuxt3-shadcn/`, and the rules are plain functions
without Vue in `lib/flavours/expected/`.

| Part | Where |
|---|---|
| What each hop, malt, yeast and addition gives | `hops.ts`, `fermentables.ts`, `yeasts.ts`, `additions.ts` |
| Finding an ingredient by its name | `match.ts` |
| The rules: how much of it reaches the glass | `contributions.ts` |
| From amounts to "a hint", "clear" and "strong" | `strength.ts` |
| Reading a batch or a recipe as the API sends it | `fromRecord.ts` |
| What was tasted, and the comparison | `tasted.ts` |
| The view, for a batch or a recipe | `components/flavour/ExpectedFlavours.vue` |
| The wheel; `expected` and `tasted` are optional | `components/flavour/FlavourWheel.vue` |

The lists are only downloaded when the view is opened (`defineAsyncComponent`
in each page that has it). Keep it that way.

## How strong

Every ingredient gives an **amount** of a flavour. Amounts of the same flavour
are added, and the sum becomes a word:

| Word | From |
|---|---|
| A hint | 0.6 |
| Clear | 2 |
| Strong | 6 |

Below a hint, nothing is expected. Each word starts at about three times the one
before, because taste works in steps like that: twice the hops is not twice the
flavour. The numbers have no unit and are never shown. A person cannot taste a
percentage, and we do not know one.

| Ingredient | Amount |
|---|---|
| Hops, smell | grams in a litre x what survives x how much the hop gives (1 to 3) |
| Hops, bitterness | both the IBU (from 8, 23, 40) and the IBU for each point of gravity (from 0.15, 0.38, 0.7) must reach a word |
| Malt, sugar, extract | per cent of the grain x how much it gives x the original gravity (1.050 counts as 1, within 0.7 and 1.6) |
| Yeast | by its family, more or less of it in a cool or a warm fermentation |
| Spices, fruit, wood, acid | grams in a litre x how much it gives |
| Alcohol | from 7, 8.5 and 11 % |
| Dry finish, body, sweetness of a beer | from the final gravity, with the bitterness against it |

**What survives of a hop's smell.** All of a dry hop, 0.6 after the boil, and in
the boil 0.6 x e^(-minutes / 15): about half is gone after ten minutes. Nothing
from 45 minutes, or when the recipe gives no time. More than 8 g in a litre does
not count as more. Concentrated pellets ("Cryo") count double, fresh hops a
fifth, extract gives no smell.

**Malts without a name we know** are judged by their colour, and the reason says
so. Caramel malts are always judged by their colour: from light and sweet to
dark and full of dried fruit.

**Cider** has its own rules. The juice gives apple, less of it when the cider is
dry. Sweetness is the sugar left, from the final gravity, plus what was added
after fermentation; sweeteners the yeast cannot eat count by how sweet they are.
Clear sweetness hides the sharpness of the juice.

**An ingredient that is not in the lists gives nothing.** It is named under the
list ("Not known to HoppyBrew, so not counted"). Nothing is guessed from it.

**Faults are never expected.** A flavour whose verdict is `fault` cannot come
out of these rules, whatever a list says, and a test checks the lists.

## Adding an ingredient

1. Find the list and add a line in the same style, with your own judgement
   after reading at least two sources:

   ```ts
   { aliases: ['citra'], gives: { grapefruit: 2, tropical: 2.5 } },
   ```

2. `aliases` are plain lower case letters without accents, as `searchText`
   writes them. They are found as whole words anywhere in a name, so one alias
   covers "Citra 2020", "Citra (US)" and a producer's name in front of it.
3. `gives` uses keys of the wheel and nothing else. Two or three flavours are
   enough: name what people really pick out.
4. **Hops** go by the longest alias, so order does not matter. In the other
   lists the first match wins, so special names go above general ones. A test
   fails when a new name is hidden by one above it.
5. An ingredient with no taste gets an empty `gives`. Then it is known, and is
   not listed as unknown.
6. Run `npx vitest run test/lib/expectedFlavours.spec.ts`. It holds whole beers
   against what a brewer expects of them. If your change moves one, look at
   whether the beer or the test is right.

## What was tasted

A batch has any number of [dated tastings](flavour-wheel.md#the-tastings-of-a-batch).
The view compares with the latest one. `tastedFlavours(batch, latest)` in
`tasted.ts` is the only place here that knows how a tasting is stored: it returns
`TastedFlavour[]`, a `key` and a `strength` (null when it was not said), and
everything else takes that. Until the tastings are read, and offline, it uses the
batch's own copy of the latest, which has no strengths.

## A forecast over time

Not built yet. `contributionsOf` returns every amount with its `origin`
(`hop-aroma`, `bitterness`, `malt`, `yeast`, `addition`, `fruit`, `body`) before
`summarise` adds them up. A forecast can scale the amounts by origin, age and
temperature between those two steps, and leave the lists and the view as they are.

## What it does not do

- It does not know the process: oxygen, a stressed yeast, old hops, water, or how
  well the mash went. The view says a beer can taste different.
- It does not know that flavours hide each other, except bitterness against
  sweetness and sweetness against the acid of a cider.
- Yeasts are grouped in families. Two strains of one family can differ.
- `library_*` tables have `flavor_*` columns for a hop's or a malt's own profile.
  They are not used: nothing in HoppyBrew fills them, so they are empty, and one
  number for "citrus" says less than the lists here.

## Sources

Facts were checked against these in December 2026. The wording, the grouping
into families and all amounts are our own. Where sources disagreed, we took what
most of them say.

| Subject | Source |
|---|---|
| Hops: what they smell of | [BYO hop chart](https://byo.com/charts-calculators/comparing-and-selecting-hops/), [Wikipedia](https://en.wikipedia.org/wiki/List_of_hop_varieties), [Hopsteiner](https://www.hopsteiner.com/), [BarthHaas](https://www.barthhaas.com/hops-and-products/hop-varieties-overview), [British Hop Association](https://www.britishhops.org.uk/varieties/), [Hop Products Australia](https://www.hops.com.au/), [Beer Maverick](https://beermaverick.com/hops/) |
| Hop oils lost in the boil | [BYO](https://byo.com/article/save-hops-post-boil/), [BeerSmith](https://beersmith.com/blog/2013/01/21/late-hop-additions-and-hop-oils-in-beer-brewing/) |
| Dry hops: little gain above 4 to 8 g/L | [Lafontaine and Shellhammer](https://doi.org/10.1002/jib.517), [Brulosophy](https://brulosophy.com/2019/02/21/the-surprising-science-of-dry-hopping-lessons-from-tom-shellhammer/) |
| Bitterness against gravity | [BeerSmith](https://beersmith.com/blog/2009/09/26/balancing-your-beer-with-the-bitterness-ratio/) |
| Crystal and other special malts | [BYO](https://byo.com/articles/crystal-malts-tips-from-the-pros/), [BYO](https://byo.com/articles/specialty-malts-techniques/) |
| Smoked malt | [BYO](https://byo.com/articles/rauchbier/), [Brulosophy](https://brulosophy.com/2025/04/07/exbeeriment-smoked-malt-44-vs-63-usage-rate-in-a-rauchbier/) |
| Oats, milk sugar | [BYO](https://byo.com/articles/oatmeal-stout-tips-pros/), [BYO](https://byo.com/articles/sweet-stout/) |
| Yeasts | [Fermentis](https://fermentis.com/en/yeast-range/safale), [Wyeast](https://wyeastlab.com/product/london-ale-iii), [Escarpment Labs](https://escarpmentlabs.com/products/vermont-ale), [Milk the Funk](http://www.milkthefunk.com/wiki/Brettanomyces) |
| Kveik | [Craft Beer & Brewing](https://beerandbrewing.com/brewing-with-kveik-what-have-we-learned-so-far) |
| Wheat beer yeast and temperature | [Brulosophy](https://brulosophy.com/2017/08/21/fermentation-temperature-pt-9-wlp300-hefeweizen-ale-yeast/) |
| Cider yeasts | [BYO](https://byo.com/articles/yeast-selection-for-cider/), [Fermentis](https://fermentis.com/en/knowledge-center/expert-insights/cider/exploring-cider-profiles/), [Fermentation](https://www.mdpi.com/2311-5637/8/9/455) |
| Dry, medium and sweet cider | [BJCP](https://www.bjcp.org/style/2015/cider/) |
| Fruit | [American Homebrewers Association](https://homebrewersassociation.org/how-to-brew/how-to-add-fruit-to-beer/) |
| Oak, coconut | [MoreBeer](https://www.morebeer.com/articles/using-oak-in-beer), [BYO](https://byo.com/articles/oak-alternatives/), [BYO](https://byo.com/articles/coconut/) |
| Salt and acid in a gose | [BYO](https://byo.com/articles/gose/) |

Less certain, and worth correcting by anybody who knows better: the hops Southern
Passion, Styrian Wolf and Idaho Gem, how much honey and rye it takes to taste
them, and the amounts of the rarer spices.
