# Expected flavours

A batch and a recipe can show which flavours to expect from their ingredients:
the [flavour wheel](flavour-wheel.md) with those flavours lit, and a list with
the reason for each. On a batch, what was tasted is marked on the same wheel.
It is there to learn from: see what to expect, taste, compare.

It is on the Conditioning page as the **Flavour** view, and folded under
**Expected flavours** on Planning, on a completed batch and on a recipe. A
[recipe made from another one](make-it-mine.md) is compared with its original, on
that page and in Planning. A
packaged batch also has a slider from the day it was packaged to six months:
[how the flavours change](#a-forecast-over-time).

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
| What age does to it, and the words for that | `ageing.ts`, `ageWords.ts` |
| Reading a batch or a recipe as the API sends it | `fromRecord.ts` |
| What was tasted, and the comparison | `tasted.ts` |
| The view, for a batch or a recipe | `components/flavour/ExpectedFlavours.vue` |
| The forecast over it, and its slider | `components/flavour/FlavourAge.vue`, `AgeSlider.vue` |
| Two beers compared | `../compare.ts`, `components/flavour/FlavourComparison.vue` |
| The wheel; `expected`, `tasted` and `original` are optional | `components/flavour/FlavourWheel.vue` |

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
Before that, it is looked up in the other lists: lactose saved as a hop is still
lactose. There the whole name has to fit, so a hop called "Cherry Moon" does not
become a cherry.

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
`batchTastings(batch, tastings)` in `tasted.ts` is the only place here that knows
how one is stored. It returns those that name a flavour, the latest first, each
with its day after packaging and its flavours: a `key` and a `strength` (null when
it was not said). Offline it returns the batch's own copy of the latest, which has
no date and no strengths.

A tasting is compared with what was expected **on the day it was tasted**, not
with today: a hop that has faded since was still there then. When the taster said
how strong a flavour was, the list has both: "Expected clear, you said strong".

## A forecast over time

`ageForecast(input, storage)` in `ageing.ts` sits between the two steps above:
`contributionsOf` gives every amount with its `origin` (`hop-aroma`,
`bitterness`, `malt`, `yeast`, `addition`, `fruit`, `body`), the forecast makes
them weaker or adds a little, and `summarise` turns them into the same words.
On the day of packaging it is the same as without a forecast.

**How sure is this?** Of the direction, fairly. Of the days, not very. There is a
well-known drawing of how flavours rise and fall in ageing beer, and the review
that these rules lean on most says it does not fit every beer: a lager, a strong
ale and a dark beer age in different ways. The numbers below are our own choice
within what the sources report. That is why the view has words and no figures,
and says "about", "may" and "can".

### How fast

Two clocks, both in days at 20 °C:

| Clock | Slows to half for every | Used for |
|---|---|---|
| Smells | 12 °C colder | hops, yeast, fruit, spices |
| Going stale | 8 °C colder | bitterness, everything that air does |

Bottles that condition with their own yeast go stale at 0.8 of the speed, because
yeast takes up some oxygen and undoes some of the damage.

The temperature is the newest reading that has one, then the storage temperature
of the batch. Without either, a keg counts as 4 °C and bottles as 20 °C, and the
view says so. One temperature counts for the whole time.

**Oxygen matters more than all of this, and the app cannot measure it.** The view
says that too. The rules are for a beer that was packaged with normal care.

### What fades

| What | Half is left after, at 20 °C | Clock |
|---|---|---|
| Smell of hops | 45 days | smells |
| Smells from fruit, spices, coffee, coconut | 100 days | smells |
| Smells the yeast made (banana, clove, pear, pepper) | 120 days | smells |
| Bitterness | 360 days | stale |

Malt, acid, salt, wood, tannin and body stay. More than one and a half times
"strong" does not count when it fades, so a huge dry hop is not fresh for longer
than a big one. A flavour is only called faded when its word changed and less
than 85 % of it is left: one that was just over the edge does not count.

### What grows

After 20 stale days, slowly, and never more than a good hint. It can make a hint
clear, and it never makes a flavour strong.

| Flavour | In | All of it after |
|---|---|---|
| Caramel | all beers, not sour ones | 90 stale days |
| Raisin and plum | strong and dark beers | 120 stale days |
| Baked apple | cider | 120 stale days |

### What may be there

These are faults, or can be, so they are never among the expected flavours. They
have their own lines, "May still be there for a while" and "May appear".

| Flavour | When |
|---|---|
| Raw yeast | the first 3 weeks, not in a wheat beer |
| Green apple | the first 3 weeks, not in a cider |
| Hot alcohol | the first 60 days, from 8 % |
| Cardboard | from 30 stale days when very hoppy, 80 when dark or sour, 40 otherwise |
| Sherry | from 60 stale days, in place of cardboard, in strong beer and cider |
| Stock cube | bottles, after 120 days at 20 °C or as much as that |

### Best from, to

The first kind that fits, in this order. "Cold" is up to 12 °C.

| Kind | What makes it one | Best from | To, cold | To, warm |
|---|---|---|---|---|
| Cider | the batch is a cider | 1 month | over 6 months | 6 months |
| Sour | clean sourness is clear | 3 weeks | over 6 months | 6 months |
| Very hoppy | one hop smell is strong | 2 weeks | 2 months | 1 month |
| Strong | from 8 % | 2 months | over 6 months | over 6 months |
| Wheat | wheat is 30 % of the grain | 2 weeks | 3 months | 2 months |
| Malty | a malt flavour is clear, and more than the hops | 1 month | 6 months | 3 months |
| Other | the rest | 3 weeks | 4 months | 2 months |

Bottles start at 3 weeks or later: they have to make their bubbles first.

### The slider

- It is there when the batch has a packaging date (or the day conditioning
  started). A plan and a recipe have no slider: nothing to count from yet.
- It starts at today. A batch older than six months starts at "Packaged", and the
  view says that the forecast does not go that far.
- Each day with a tasting has a dot. There, the wheel marks what was tasted and
  the list is in three groups: "Expected and found", "Expected, not found" and
  "Found, not expected". On any other day it is one list, and a link goes to the
  latest tasting. Of two tastings on one day, the latest counts.
- A tasting without a date, or from before packaging, is compared with the day of
  packaging, and one after six months with the end of the slider. Those have no
  dot, and the view says what they are compared with.

## What it does not do

- It does not know the process: oxygen, light, a stressed yeast, old hops, water, or how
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
| Ageing: what falls, what rises, and why no one drawing fits | [Vanderhaegen et al. 2006](https://doi.org/10.1016/j.foodchem.2005.01.006) |
| Ageing: smell of hops, warm and cold | [Technical University of Munich](https://phys.org/news/2019-01-craft-beer-cool-consume-fresh.html) |
| Ageing: temperature | [BYO](https://byo.com/articles/oxidation-rates-creating-the-haze-and-pressure-fermenting-in-a-conical/), [Brewers Association](https://cdn.brewersassociation.org/wp-content/uploads/2019/08/Temperature-Tips-for-Retailers.pdf) |
| Ageing: which beers keep, which do not | [BYO](https://byo.com/articles/brewing-beers-to-cellar/), [Craft Beer & Brewing](https://www.beerandbrewing.com/dont-age-these-beers) |
| Ageing: yeast in the bottle | [BYO](https://byo.com/mr-wizard/scavenging-oxygen/), [Beverages](https://www.mdpi.com/2306-5710/6/3/56) |
| Young beer | [BYO](https://byo.com/articles/asking-the-age-old-question/) |

Less certain, and worth correcting by anybody who knows better: the hops Southern
Passion, Styrian Wolf and Idaho Gem, how much honey and rye it takes to taste
them, and the amounts of the rarer spices. In the forecast: everything about
cider, for which we found little more than the experience of cider makers, and how
fast banana fades, where the sources do not agree.
