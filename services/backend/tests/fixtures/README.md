# Test fixtures

## `ba_styles_2026.html`, `wbc_styles_2026.html`

Trimmed excerpts of two public guideline pages, kept so the parsers in
`Services/style_scrapers/` can be tested against the markup they actually have
to read rather than against markup we wrote ourselves (#438):

- <https://www.brewersassociation.org/edu/brewers-association-beer-style-guidelines/>
- <https://www.worldbeercup.org/compete/beer-styles/>

Saved 2026-10-25. Four styles from the first and eight headings (with their
sub-styles) from the second -- the ones the tests need, not the pages, which are
about 515 KB each. These are third-party texts included here only as test input;
the app does not ship them, and #356 is the issue about getting the rest of the
scraped style data out of this repository.

Rebuild them from a freshly fetched page with:

```bash
curl -o /tmp/ba.html  https://www.brewersassociation.org/edu/brewers-association-beer-style-guidelines/
curl -o /tmp/wbc.html https://www.worldbeercup.org/compete/beer-styles/
python services/backend/tests/fixtures/rebuild_style_fixtures.py /tmp/ba.html /tmp/wbc.html
```

The script picks the styles by anchor and fails loudly if the page no longer has
one of them, which is itself worth knowing.

**The World Beer Cup URL now serves the 2027 edition** (seen 2026-12-07): styles
are renumbered (Other Strong Beer is 21c, not 21a), the ciders are reorganised
and several lines are worded differently ("6.4% or higher", "Alcohol by Volume
(ABV): 3.0%-10.0%"). `wbc_styles_2026.html` is the 2026 edition and the parser
tests expect it, so rebuilding it from the live page will not give the same
file. Heading 21 was added for #443 from the Internet Archive's copy of the 2026
page (snapshot 2026-09-11), which reproduces every block already in the fixture
byte for byte; headings 15 and 32 (alcohol written as "<0.5%" and ">8.0%") were
added from the same snapshot:

```bash
curl -o /tmp/wbc.html.gz 'https://web.archive.org/web/20260911090334id_/https://www.worldbeercup.org/compete/beer-styles/'
gunzip /tmp/wbc.html.gz
```

## `beerxml_required_only.xml`

A BeerXML 1.0 recipe written for #499 with only the elements the standard
requires, in every record type it has (RECIPE, STYLE, HOP, FERMENTABLE, MISC,
YEAST, WATER, MASH, MASH_STEP). No NOTES anywhere. Both importers have to take
it: the backend's (`tests/test_endpoints/test_beerxml_optional_elements.py`)
and the import page's preview in the frontend
(`services/nuxt3-shadcn/test/components/beerxmlPreview.spec.ts`, which reads
this file by relative path).

## `brewfather_export_reimport.json`

A small Brewfather "Export all" file (`Brewfather_Export_User_1`, v3.0.0
shape) written for `tests/test_endpoints/test_brewfather_reimport.py` (#566):
importing it twice must add nothing and leave stock unchanged. Every id in it
is made up (`fx...`, `hx...`, `bx...`); nothing comes from a real account. It
holds the cases a name-based match would get wrong -- two inventory lots both
called "Pilsner Malt" from different maltsters, two batches both called
"Batch" (Brewfather's default name) -- plus an item with a price but no stock,
one with neither, and a batch with no brew date (only `_created`).
