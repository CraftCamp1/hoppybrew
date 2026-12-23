# The flavour wheel

**Library > Flavour Wheel** teaches a new brewer to name a flavour, and the
tastings of a batch record the flavours that were found in it. This page is for
whoever changes the content, the drawing or the tastings.

## Where things are

| Part | Where |
|---|---|
| The content: every source, group and flavour | `services/nuxt3-shadcn/lib/flavours/data.ts` |
| Its shape; a fault without causes and advice does not compile | `lib/flavours/types.ts` |
| Search and lookups | `lib/flavours/index.ts` |
| A flavour as it was tasted: key and strength | `lib/flavours/tasted.ts` |
| The questions of "I can't name it" | `lib/flavours/finder.ts` |
| Geometry and colours of the wheel | `lib/flavours/wheel.ts`, `lib/flavours/palette.ts` |
| The page and its components | `pages/library/flavours.vue`, `components/flavour/` |
| The keys the API accepts | `services/backend/Database/flavours.py` |

Nothing is fetched: the content is part of the app and works offline.

A batch and a recipe show the same wheel with the flavours to expect lit. Which
ones, and how strong, is in [expected flavours](expected-flavours.md).

## Adding a flavour

1. Add it to `data.ts` with everything its type asks for. If its name does not
   fit its segment, give it a `short` name; a test says so.
2. Add its key to `FLAVOUR_KEYS` in `Database/flavours.py` and to
   `services/backend/tests/fixtures/flavour_keys_contract.json`. Tests on both
   sides fail until the three agree.

**A key is stored with tastings (`tastings.flavours`), so never rename or
remove one.** The name people see can change freely. A key the app does not know,
for example after going back to an older version, is still shown by its words,
and saving the tasting keeps it.

## The tastings of a batch

(What somebody drank elsewhere is in the same table, without a batch: see the
[Tasting Journal](tasting-journal.md).)

A batch has any number of dated tastings (the table `tastings`, since migration
0105): when, a rating from 1 to 100, notes, and flavours as
`[{"key": "soapy", "strength": 2}]`. The strength is 1 a hint, 2 clear, 3
strong, or null when it was not said.

| Part | Where |
|---|---|
| The only code that writes them | `services/backend/modules/tasting_service.py` |
| `GET`, `POST`, `PUT`, `DELETE /batches/{id}/tastings` | `api/endpoints/batch_tastings.py` |
| Reading them in a page: `useBatchTastings(() => batchId)` | `composables/useBatchTastings.ts` |
| The list and the sheet | `components/batch/BatchTastings.vue`, `BatchTasteSheet.vue` |

- **The latest** is the one with the latest date. One without a date counts as
  the oldest.
- **`batches.taste_notes`, `taste_rating` and `taste_flavours` are a copy of the
  latest tasting**, for older clients and for whatever reads only the batch. Do
  not write them yourself. A `PUT /batches/{id}` that sends them changes the
  latest tasting, or adds the first one.
- **A date can be unknown.** The tasting a batch had before migration 0105, and
  one imported from Brewfather, has no date, because none was stored. A day
  without a time is stored as midnight UTC.
- They are shared like the batch: everyone who may see the batch sees them.

## Writing the content

- Our own words, structure and drawing. Do not copy a published wheel, a fault
  list or a site's text.
- Short, plain English for somebody who has never brewed. A technical word is
  explained once, in `term`.
- Do not claim more than is known. Where the evidence is weak, the text says so.
- `safe` must be right before it is short. Cleaner in a drink, mould and bottles
  under too much pressure are warnings (`danger: true`).

## Sources of the advice

Facts were checked against these in December 2026.

| Subject | Source |
|---|---|
| Soap: fatty acids from old yeast and sludge | [BYO](https://byo.com/articles/oh-that-smell/), [BYO](https://byo.com/articles/beat-yeast-bite/), [ASBC](https://www.asbcnet.org/publications/journal/vol/Abstracts/38-04.htm) |
| Soap: too much or old coriander | [BYO](https://byo.com/articles/witbier-a-hazy-shade-of-summer/), [Craft Beer & Brewing](https://beerandbrewing.com/the-creative-potential-of-coriander) |
| Swallowed cleaner | [MedlinePlus](https://medlineplus.gov/ency/article/002779.htm) |
| Bottles under too much pressure | [Craft Beer & Brewing](https://beerandbrewing.com/safety-first-don-t-get-bottle-bombed) |
| Butter, and the warm rest | [BYO](https://byo.com/articles/diacetyl-rest/), [Escarpment Labs](https://escarpmentlabs.com/blogs/resources/the-forced-diacetyl-test) |
| Green apple | [BeerSmith](https://beersmith.com/blog/2016/07/13/acetaldehyde-in-home-brewed-beer-the-green-apple-off-flavor/) |
| Sweetcorn | [BeerSmith](https://beersmith.com/blog/2012/04/10/dimethyl-sulfides-dms-in-home-brewed-beer/) |
| Old tea bag | [BeerSmith](https://beersmith.com/blog/2015/10/25/astringency-from-grains-oversparging-and-hot-sparging-your-beer/) |
| Old cheese, baby sick | [Brewers Association](https://www.brewersassociation.org/educational-publications/how-to-manage-off-flavors-in-beer-isovaleric-acid/), [ASBC](https://www.asbcnet.org/publications/journal/vol/Abstracts/49-02.htm) |
| Skunk | [Oxford Companion to Beer](https://beerandbrewing.com/dictionary/eIXf22Zwnt/lightstruck/) |
| Plaster, and campden for chlorine | [BYO](https://byo.com/articles/easy-water-adjustments/), [How to Brew](https://howtobrew.com/section-1/chapter-4) |
| Cider faults, mouse cage | [BJCP](https://www.bjcp.org/education-training/education-resources/cider-faults/) |
| Geranium leaf | [WineMaker](https://winemakermag.com/article/less-common-winemaking-pitfalls) |
| Sulphite and asthma | [Cleveland Clinic](https://my.clevelandclinic.org/health/articles/sulfite-sensitivity) |

Sources disagree about beer with mould on it, so the card takes the careful
side: pour it away.
