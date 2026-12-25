# Changelog

All notable changes to HoppyBrew will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

From 2.1.0 on, numbers in parentheses refer to pull requests in this
repository. In the 2.0.0 section and earlier, such as (#771), they refer to
HoppyBrew's earlier private development history; they are kept as a record
and do not link to issues here.

## [Unreleased]

### Added

- **Say where you live, and see the shops that deliver to you.** Choose **Your country**
  in **Settings → User Preferences**. The shops that deliver there come first on the
  Suppliers page, and Make it mine compares those. Each shop has a **Delivers to** list.
- **Find shops.** The Suppliers page offers a public list of shops for your country, with
  what a parcel costs where that is known. Tick the ones you want. The list is by name,
  and has no products or product prices. See [docs/shop-list.md](docs/shop-list.md).

## [2.17.0] - 2026-12-25

### Added

- **HoppyBrew in Slovak and Czech.** Choose your language in **Settings → Language**.
  The whole app is translated, with the flavour wheel and its cards, and you can
  search the wheel in your language too. Recipes, notes, product names and the notifications on your phone stay in
  the language they were written in. How to help or add a language is in
  [docs/translating.md](docs/translating.md).
- **A yearly record to print.** **Batches → Yearly record** lists what you brewed in a
  year, with the date and the litres of every batch and the total. It uses the litres
  you packaged, else those in the fermenter, else the planned size, which it marks.
  Some countries ask home brewers for such a list; ask your customs office what yours
  has to show.

### Fixed

- **The temperature charts are back on Planning.** The mash and fermentation cards
  showed an empty box where the chart belongs.
- **A new batch takes over the equipment of its recipe**, with its losses and water
  amounts (#127).
- **What you order for a recipe counts as stock for its batch**, also when the shop
  calls it something else: "Pale ale malt 1 kg" for "Pale Malt". Planning kept saying
  it was missing, and brew day did not take it from stock.
- **Make it mine knows caramel malts by their colour**, such as "Caramel 40L" or
  "Caramel malt 100 EBC". It did not find them, or chose a much darker one (#126).
- The time of a hop addition at the start of the boil no longer prints over the
  scale of the boil schedule.
- **The AI chat keeps to your language.** It is now told so right next to your
  question; Mistral had once answered an English question in German.

## [2.16.0] - 2026-12-25

The AI chat can choose the profiles of a batch.

**Database:** a new empty column, `ai_proposals.batch_id`. The upgrade adds it by
itself.

### Added

- **The AI chat can choose the profiles of a batch.** Open the batch and ask for its
  mash, target water or fermentation profile. A card shows which of your profiles it
  suggests and why, and **Apply to this batch** sets them. Nothing changes before
  you press it (#125).

### Fixed

- **Make it mine failed with an error for many recipes**: whenever a yeast without a
  stated attenuation was among the possible replacements, such as for US-05 (#125).

### Internal

- Two frontend tests now also work on Windows (#117). Thanks to @CraftCamp1.

## [2.15.0] - 2026-12-25

Turn a recipe into one you can buy and brew.

**Database:** two new empty columns, `recipes.made_from_recipe_id` and
`scraping_suppliers.delivery`. The upgrade adds them by itself.

### Added

- **Make it mine.** In the menu of a beer recipe: turn it into one you can buy and
  brew. Set your size, and HoppyBrew finds each ingredient in the catalogue of
  your shops or proposes something close. You see how the taste, the figures and
  the price change, compare up to three ways to buy it with delivery, and save it
  as your own recipe, with a link to the original and your shopping list filled
  in. It works without an AI. See
  [docs/make-it-mine.md](docs/make-it-mine.md) (#121).
- **Two beers compared.** The expected flavours of your version next to the
  original: what is gone, weaker, stronger, new and the same. Also in Planning, for
  a batch of a recipe you made this way.
- **Delivery prices of a shop.** Open the shop, press **Edit** and fill in what a
  parcel costs. Austria and Hungary are in the list of countries.
- **The AI chat can convert a recipe** to your size and to what you can buy. It
  hears whether an ingredient is for sale, not where or at what price. A change
  you save as a new recipe now links to the original.

### Changed

- **Ordering in Planning starts from the full amount** the batch needs, whatever
  is in stock. When you have some, **Only what is missing** is one press away.

### Fixed

- A batch of a recipe with only estimated figures, as every recipe written in the
  app has, shows them. Planning showed an OG of 1.064, 6% and an unrounded IBU
  whatever the recipe was, and the ABV on the fermentation chart had no OG to start
  from until one was measured. The dashboard and the brew-day figures compare
  with those estimates too.
- On the dashboard, the FG of a sweetened cider is compared with the plan as it was
  before the sweetener went in.
- The colour of a malt that a shop lists is kept when its catalogue is read.
- **The AI chat's model list** in Settings is a real list: each model once, what we
  recommend first and then the newest, with when it came out. It offered only names
  like the one already in the box, and the same model under many names (#123).
- Settings said that Mistral keeps your data in the EU by default. Mistral does not
  promise where a question sent to its general address is processed, so that is gone.
- Setting up Mistral mentions switching on pay-as-you-go, which it needs besides
  credit.

## [2.14.0] - 2026-12-25

Brewing takes the ingredients out of your stock, and the colours are livelier.
There are no database changes.

### Added

- **Brewing takes the ingredients out of stock.** Until now nothing did, so the
  stock never went down. **Start Brew Day** first shows what comes out of your
  stock: every ingredient ticked, with the full amount and the stock item it is
  taken from. Untick a line to leave it out, or choose **Change** for another
  amount or another stock item. The message afterwards has an **Undo**, and
  nothing is taken twice. If your stock cannot be read, the brew day starts all
  the same and the app tells you (#119).
- **Stock for this batch** in the batch's menu shows what was taken, puts it
  back, and takes the ingredients for a batch that was brewed without it.

### Changed

- **Livelier colours.** The brown and cream of 2.13.0 looked like a screen with a
  night filter on. The dark theme is now a deep blue and the light theme a cool
  light blue, so that gold, copper and hop green stand
  out (#118).
- **Colour in more places.** On the dashboard each phase has the colour of its
  stage, each beer is a glass in its own colour, and temperature has its own
  colour next to gravity. The icons of the menu are coloured too.
- Planning has its own colour, a pale blue, instead of the grey of an archived
  batch.
- Ordering an ingredient from a shop links that product to it for the batch when
  you have none in stock, so the malt is found on brew day under the shop's name.
- The planning page says "Taken" once the batch has taken an ingredient from
  stock.

### Fixed

- **Stock is found by its link before its name.** Malt bought under a shop's name
  counted as missing. The check of a recipe, the planning page and what a brew
  takes now follow the same rule: the product linked to the batch, the stock item
  linked to the recipe, then the exact name.

## [2.13.0] - 2026-12-25

New colours for the app, the website and the recipe site, and Mistral for the AI
chat. There are no database changes.

### Added

- **Mistral for the AI chat**, and it is the one we suggest if you have no
  preference: a European company that keeps your data in the EU by default, with
  one model for the chat and for reading photos. Settings says what to do before
  you make the key: the free plan does not include this, and your data may be
  used to improve their models until you switch that off. The other providers
  work as before.

### Changed

- **New colours: stout and foam.** The dark theme is a warm brown and the light
  theme is cream, with the same care for both. Each stage of a batch, each
  ingredient and each kind of message has one colour that is the same on every
  page, chart and calendar, and they can be told apart if you are colour-blind.
- **Lit by the beer.** A batch fades from the colour of its beer to the colour
  of its stage, and a recipe card glows in the colour of its beer.
- **One beer colour everywhere.** The glass, the style pages, the malt swatches
  and the recipe list used different scales, so the same beer could be lemon on
  one page and gold on another.
- The menu stays dark in the light theme, and "Ready to Drink" in the calendar is
  gold.

### Fixed

- The bar of the installed app was still blue. The bar and the splash screen now
  match the menu (#99).
- The month labels on the Batch Timeline were drawn on top of each other when the
  batches covered more than a year or so (#113).
- An address that does not exist showed a plain white page without the menu. It
  now says so in the app itself, and an error that stops the app has a page of its
  own with a button to reload (#114).

## [2.12.0] - 2026-12-24

Ratings for the shared recipes, a new logo, and a warning for a cider that was
sweetened too early. There are no database changes.

### Added

- **Ratings for shared recipes.** Brewed one? Choose **Rate it** on the recipe,
  or on your copy of it, give it 1 to 5 stars and say how it went. HoppyBrew
  fills in a form on GitHub, which you send under your own name. The list shows
  each recipe's rating and can be sorted by **Best rated**, and a recipe that
  others have brewed no longer says "Not brewed yet". Notes are shown after
  somebody has read them.
- **Trending** in Shared Recipes: the recipes that were rated most in the last
  month first. The choice appears once at least three recipes were rated in the
  last three months (#90).

### Changed

- **A new logo**: a beer mug with a hop cone on it, on dark green, with the
  name in its own lettering. It is on the home-screen icon, in the browser tab,
  in the menu and on the sign-in page. A phone that has HoppyBrew installed may
  take a day or more to change its icon.
- Issues on GitHub are short forms now, instead of long lists of headings
  (#97).

### Fixed

- **A cider sweetened too early is no longer called safe.** Sorbate does not
  stop a yeast that is already working. When the sweetener went in before the
  cider was stabilised, or before the wait was over, the batch and the packaging
  sheet now say so, because bottles could burst (#92).
- Settings tells a brewer or a viewer that an administrator sets up the AI chat.
  Until now the card was simply missing (#91).
- The number tiles above the batch list count the chosen beverage, like the list
  below them (#95).
- The style bars of a recipe were drawn wrong for a style or a recipe outside
  their usual scale. The bar now makes room for them (#96).

## [2.11.0] - 2026-12-23

A Tasting Journal for what you drink elsewhere, with photos and also offline,
and the flavours to expect from your own batches, now and in a few months. It
has three small database migrations (0105 to 0107), which run by themselves at
startup.

### Added

- **Several tastings for a batch**, each with its own date, so you can follow
  how a beer or cider develops. Add, change and delete them on the finished
  batch, and under **Setup** while it conditions. The latest is on top. When
  you pick a flavour you can also say how strong it was: a hint, clear or
  strong. (#83)
- **Expected flavours** for a batch and a recipe: the flavour wheel with the
  flavours the ingredients should give, each a hint, clear or strong, and the
  reason, such as which hop and when it went in. Tap one for its card. After a
  tasting, the same wheel shows what you expected and found, expected and did
  not find, and found without expecting it. It is the new **Flavour** view
  while a batch conditions, and folded on Planning, on a completed batch and on
  a recipe. It knows about 140 hops and the common malts, yeasts, spices, fruit
  and cider ingredients, says which of yours it does not know, and works
  offline and without AI. How it is worked out is in
  [docs/expected-flavours.md](docs/expected-flavours.md). (#82)
- **How the flavours change over time**: a packaged batch has a slider over its
  expected flavours, from the day it was packaged to six months, starting at
  today. The wheel and the list follow it, and it says what has faded, what has
  grown and what may appear, such as wet cardboard, each with a short reason. It
  also says when a beer of this kind is at its best. It counts with the storage
  temperature, kegs or bottles, the hops and the strength, and says which
  temperature it assumed when it does not know it. Your tastings are dots on the
  slider: each one is compared with what was expected on its own day, and next to
  how strong a flavour should be is how strong you said it was. (#84)
- **Tasting Journal** in the Library menu, for the beers and ciders you try
  somewhere else. Take a photo of the bottle, the label or the tap list, and
  add a name, a comment, a rating, flavours and if you would drink it again,
  now or later. It works without a connection: everything waits on the phone
  and uploads when there is one again. Drinks are grouped by trip, each trip has
  a short summary, and you can download it all as a zip. Only you can see your
  journal, and the place where a photo was taken never leaves your phone. Open
  HoppyBrew once with a connection before a trip. Limits and details are in
  [docs/tasting-journal.md](docs/tasting-journal.md). (#85)
- **The AI can read the photos in your Tasting Journal**, when the AI chat is set
  up. It suggests the name, brewery, style, ABV, IBU and hops that are printed on
  a label, next to what you wrote, and you choose what to take. From a tap list
  you tick the drinks you had. After a trip it can read all drinks without a name
  in one go. It says who receives the photo and asks before the first one; each
  photo counts as one question of the daily limit. It needs a model that can
  read pictures. (#86)
- The AI chat can look in your own Tasting Journal, and a trip has a button that
  asks it for a recipe like the drinks you liked. (#86)

### Changed

- On a connection that does not answer, a page opens after four seconds instead
  of staying blank. (#85)
- Deleting an account also deletes its Tasting Journal. (#85)
- The tasting a batch already had is now the first one in its list. Its date
  was never stored, so it says "Date unknown" until you fill it in. (#83)
- The AI chat is told all dated tastings of a batch, up to the latest eight,
  instead of only one. (#83)
- Updated dependencies: SQLAlchemy 2.1, uvicorn 0.58, psycopg 3.3.10,
  python-multipart 0.0.37, pydantic-settings 2.16, pydantic-extra-types 2.11,
  VueUse 15, the icon set and Playwright.
- Expected flavours: an ingredient saved in the wrong list, such as lactose
  among the hops, is now recognised, and so is "coffe" for coffee. (#84)

## [2.10.0] - 2026-12-22

An optional AI chat, a Flavour Wheel for learning to name what you taste, and
two new ways to look through the styles. This release has two small database
migrations (0103 and 0104), which run by themselves at startup: pull the new
image and restart.

### Added

- **AI chat**, optional and off until an administrator connects a provider in
  Settings: Anthropic, OpenAI, or an OpenAI-compatible server such as Ollama on
  your own computer. Ask about your recipes, batches and stock in a panel beside
  the page. It can suggest a beer or cider recipe, or a change to one, with the
  figures worked out by HoppyBrew. Nothing is saved until you accept it. The
  provider bills the owner of the key. What is sent, the costs and the limits
  are in [docs/ai-chat.md](docs/ai-chat.md). (#71)
- **Flavour Wheel** in the Library menu, for learning to name what you taste
  in beer and cider. 86 flavours in everyday words, from fresh bread to soap
  and wet cardboard, as a wheel to zoom into, as a list, through a search that
  knows words like "butter" or "nail polish", or through a few questions when
  you cannot name it. Each flavour says where it comes from and where it
  belongs. For one that should not be there, it says why it happens, whether
  it is safe, whether it goes away, and what to do now and next time. (#73)
- **Pick flavours** for a batch, next to the tasting notes and the rating.
  They show on the batch, and tapping one opens its card. (#73)
- A tasting can be written while the beer is still conditioning, from
  **Setup** on the conditioning page. (#73)
- **Chart view on the Styles page**: every style as a row, grouped by family,
  with the guideline's alcohol and bitterness ranges as bars in the beer's own
  colour. Your recipes and the shared recipes are marked on the bars. It shows
  one guideline at a time; pick another under Source. (#70)
- **Find by taste** on the Styles page: choose a taste (hoppy, roasty, tart,
  apple and pear, ...), then a finer one, and see which styles have it and
  which of your own and the shared recipes are in that style. (#70)
- Shared Recipes can be opened on one style with `?style=` in the address.
  (#70)
- A message when a new version of HoppyBrew is ready, with a Reload button. An
  open or installed app used to stay on the old version, without a word, until
  every HoppyBrew window was closed. (#58)

### Changed

- An open connection can no longer hold up a restart: the container stops
  within a few seconds. (#71)
- **Edit tasting** is no longer shown to viewers, who could not save it.
  (#73)
- Your server now also asks for the list of shared recipes when somebody opens
  the chart or Find by taste, not only on the Shared Recipes page. It still
  sends nothing about your install, and an empty
  `HOPPYBREW_SHARED_RECIPES_URL` still switches it off. (#70)
- Updated dependencies: starlette 1.11, pydantic 2.14, httpx 0.29, redis client
  8, passlib 1.9 (existing passwords keep working), Vue 3.5.48, vue-router 5.7,
  the PWA module 2, jsdom 31 and the Node base image. Removed two frontend
  packages that nothing used (`uuid`, `@tanstack/vue-table`) and turned off a
  developer-only Tailwind viewer that relied on a package with an open
  advisory. (#57, #72)

## [2.9.1] - 2026-12-22

A fix for the dashboard's warnings. No database migration: pull the new image
and restart.

### Fixed

- The dashboard no longer calls a task overdue while it is still running (a
  14-day Conditioning was "overdue" on its second day), nor one the batch has
  moved past, such as Cold Crash and Kegging Day once the beer is in kegs. (#55)

## [2.9.0] - 2026-12-22

Shared Recipes: a public collection of beer and cider recipes, inside the app.
This release has a small database migration (0102), which runs by itself at
startup: pull the new image and restart.

The collection is at <https://hoppybrew.github.io/recipes/>. It starts with 25
beers and 4 ciders written for it; nobody has brewed them yet, and they say
so.

### Added

- **Shared Recipes** in the Library menu: search the collection, filter it by
  beer or cider and by style, and copy a recipe to your own recipes. The copy
  keeps its author, its licence (CC BY 4.0) and a link to the original. (#52)
- **Share** on a recipe of your own: see exactly what will be public, then
  submit it through a form on GitHub. Notes are left out unless you tick them,
  and prices, suppliers, stock and batches are never included. A person reads
  every recipe before it is added. (#52)
- Setting `HOPPYBREW_SHARED_RECIPES_URL`: where the shared recipes come from.
  Leave it empty to switch them off. Your server contacts the address only
  when somebody opens the page, and sends nothing about your install. (#52)

## [2.8.0] - 2026-12-22

Cider styles: a cider recipe can now be compared with 16 cider and perry
styles on OG, FG and ABV. There is no database migration: pull the new image
and restart, then press **Refresh** once on the Styles page to load them.

### Added

- The 16 cider and perry styles of the BJCP 2025 cider guidelines, as OG, FG
  and ABV ranges with a link to each style's description on bjcp.org. They
  come with Load styles or Refresh on the Styles page and need no internet
  access. (#51)
- An All / Beer / Cider filter on the Styles page, shown once the list holds
  both. (#51)
- The styles CSV export has Category, Beverage and Source URL columns, and the
  import reads them. (#51)
- "Try again" on a style refresh that failed. (#51)

### Changed

- "Beer Styles" is now "Styles" in the sidebar and on the page. (#51)
- Cider styles show no IBU or colour. When sorting by a figure, styles without
  it come last. (#51)
- Style gravities are written with three decimals: 1.050-1.060, not 1.05-1.06.
  (#51)
- A style refresh no longer fails as a whole when one guideline site cannot be
  reached. (#51)

### Fixed

- One shopping-list row with an unknown priority, category or status, or with
  no priority, made the shopping list and the Orders page show "Internal
  server error". Such a row now reads as the default. (#50)
- A list's view or type filter was not remembered when it was changed on a
  second visit to the page. (#51)
- A cider style exported to CSV and imported elsewhere became a beer style
  without its category. (#51)

## [2.7.0] - 2026-12-22

Cider is now complete from juice to glass: stabilise it, back-sweeten it, and
see the ABV that is left. There is no database migration: pull the new image
and restart.

An existing install does not get the cider starter ingredients by itself. Add
them with `python -m seeds starter_library`; it only adds names you do not
have.

### Added

- **Stabilise** a cider after fermentation: sorbate and Campden with their
  doses, a 24 hour wait with a countdown, and a task on the Brew Schedule.
  (#46)
- **Back-sweeten** a cider: record what went in, with the gravity before and
  after. A helper works out how much juice reaches the sweetness you want.
  (#46)
- **Fermented and final ABV**: the final figure allows for the litres that
  back-sweetening added, and is stored when you package. (#46)
- **Re-fermentation warning** when a fermentable sweetener goes into a cider
  that was not stabilised, or was stabilised with Campden but no sorbate:
  bottles can burst. It shows on the Back-sweeten card, the packaging sheet
  and the Conditioning page. (#46, #47)
- **Priming notes** on the packaging sheet: priming sugar will not carbonate a
  cider stabilised with sorbate, and over-carbonates one that can ferment
  again. (#47)
- The fermentation trend marks the back-sweetening. The gravity rise it causes
  no longer lowers the ABV on the chart or sets off the gravity-jump alert.
  (#46)
- Dashboard: key figures are split by type, and the "In progress" board marks
  each batch, once you have both beer and cider. (#46, #47)
- Demo data has a cider recipe and a cider batch. (#47)
- README has a Cider section, and `docs/beverage-types.md` describes how it
  works. (#47)
- API: `POST /calculators/back-sweeten`; batches return `finishing`; the
  dashboard summary's batches and the Home Assistant data carry
  `beverage_type`. (#46, #47)

### Changed

- A cider's planning page shows a yeast line in place of the beer pitch-rate
  calculator. (#46)
- The recipe list's average ABV follows the type filter. (#46)

### Known limitations

- The app does not compare when a cider was sweetened with when it was
  stabilised. Stabilise first and wait the 24 hours: sorbate does not stop
  yeast that is already working.

## [2.6.0] - 2026-12-22

A batch in several kegs can now say so, and each keg gets its own carbonation
estimate. This release has a small database migration (0101), which runs by
itself at startup: pull the new image and restart.

### Added

- **Kegs on the packaging record**: list the kegs one by one, each with its
  size and how much went in (typed, or full, three quarters or half), and a
  name if you like. The packaged volume is their sum. Listing kegs is
  optional; without them a single volume works as before. (#44)
- **One estimate per keg on the Conditioning page**: the header draws one keg
  per keg, and the trend one carbonation curve per fill level. A keg with less
  in it carbonates sooner and gets its own ready date. It is still an
  estimate, worked out from the depth of the beer. (#44)
- API: `POST /batches/{id}/package` accepts `kegs`, and batches return them;
  `GET /batches/{id}/conditioning/carbonation` adds `kegs` and `curves`, with
  the existing fields describing the slowest keg. (#44)

## [2.5.0] - 2026-12-22

HoppyBrew can now make cider. A recipe and a batch each say what they make;
everything for beer works as before. This release has two small database
migrations (0099 and 0100), which run by themselves at startup: pull the new
image and restart.

Still to come for cider: stabilising and back-sweetening after fermentation,
with the final ABV that follows from them.

### Added

- **Cider recipes**: the new-recipe form asks what you are making. A cider has
  juice in litres with its gravity (SG or Brix), sugars and sweeteners by
  weight, and additives (nutrient, enzyme, stabiliser, acid, tannin) instead
  of hops and miscs. It has no mash, boil, hops, water, IBU or colour. (#40)
- **Estimated OG, FG and ABV for a cider** from the juice blend and the added
  sugars. The FG assumes the must ferments dry, and a sweetener marked "yeast
  does not ferment it" stays in; a typed target FG takes precedence. (#40)
- **Preservative warning** when a juice is marked as containing preservatives
  (sorbate or benzoate): fermentation may not start. (#40)
- **Cider styles** are tagged as such, and the style picker and style matching
  only offer styles of the recipe's type. (#40)
- **Cider batches**: start a batch from a cider recipe and follow it to the
  keg or bottle. Planning shows juice and sugars, additives, yeast and the
  fermentation profile. (#42)
- **A "Must" phase** in place of the brew day for a cider: prepare the must
  (measured volume and OG), treat it with Campden or pectic enzyme (optional,
  with a 24 hour wait shown as a countdown and as a task on the Brew Schedule
  and calendar), pitch the yeast, clean up. Pitching while the wait is still
  running gives a warning. (#42)
- **Fermentation, packaging and conditioning** work for a cider with cider
  figures, and the batch header shows the type. The new-batch form can narrow
  the recipes by type. (#42)
- **Starter library entries** for juices, apple juice concentrate, honey,
  sweeteners that do not ferment, and the cider additives (Campden, potassium
  sorbate, pectic enzyme, yeast nutrient, acid blend, tannin). New installs
  get them at first start. On an existing install, add them with
  `docker compose exec app python -m seeds starter_library`; it only adds what
  is missing. (#40)
- API: `GET/POST/DELETE /batches/{id}/steps` for recorded process steps;
  `amount_is_weight`, `pasteurised` and `has_preservatives` on recipe
  fermentables; `beverage_type` on styles, with a `beverage_type` filter on
  the style list, suggest and match endpoints. (#40, #42)

### Changed

- BeerXML export is for beer only: exporting a cider recipe answers 409, and
  the bulk export leaves ciders out. (#40)

### Fixed

- The style picker on the new-recipe form and on the recipe page offered only
  the first 100 styles. It now offers all of them. (#41)
- The stock check on the new-batch form no longer lists juice, which is not
  kept in stock, as missing. (#42)

## [2.4.0] - 2026-12-21

The Conditioning page is rebuilt to work like the Fermentation page, and it
now estimates how carbonated the beer is. This release has two small database
migrations (0097 and 0098), which run by themselves at startup: pull the new
image and restart.

### Changed

- **Conditioning page**: one compact header with a view switch (**Trend**,
  **Readings**, **Notes**, **Setup**) replaces the stacked cards; the chosen
  view is remembered per batch. A line under the header shows the target
  temperature and regulator pressure and the latest reading. (#38)
- **The conditioning trend starts at packaging** and shows only what was
  measured there: manual temperature and pressure readings, target lines and
  notes. Device readings, gravity and attenuation no longer appear on this
  page; they stay on the Fermentation page. (#38)
- **Setup** gathers the packaging record, the regulator pressure guide, the
  dates, the notes and the bottle priming record in one place. (#38)
- **Adding a reading while conditioning** asks for temperature and pressure
  first, with gravity and pH tucked away. (#38)

### Added

- **Carbonation estimate** for kegs and bottles: a keg or bottle in the header
  fills as the beer carbonates, with the estimated CO2 volumes against the
  target and an estimated ready date, and the trend draws the estimated curve
  (solid up to now, dashed ahead). It is an estimate, not a measurement, and
  is labelled as one. Setup lets you enter the CO2 already in the beer at
  packaging, for example after spunding. (#38)
- **Beverage type** on recipes and batches, as groundwork for cider. Every
  existing recipe and batch is a beer and nothing changes for beer; cider
  cannot be created in the app yet. The type badge and filter on the recipe
  and batch lists appear only once a list holds more than one type. The design
  is in `docs/beverage-types.md`. (#37)
- API: `GET /batches/{id}/conditioning/carbonation`; `source` and `since`
  filters on `GET /batches/{id}/fermentation/readings`; `packaged_co2_volumes`
  on batches; `beverage_type` on recipes and batches, with a `beverage_type`
  filter on both lists. (#37, #38)

## [2.3.0] - 2026-12-21

Kegging or bottling is now the step from Fermentation into Conditioning: the
beer conditions and carbonates in the keg or the bottle. This release has a
small database migration (0096), which runs by itself at startup: pull the new
image and restart.

### Changed

- **Batch phases** are now Planning, Brewing, Fermentation, Conditioning and
  Complete. **Keg or bottle it** on the Fermentation page records the
  packaging and moves the batch into Conditioning; the separate Packaging page
  is gone. Batches still in the old packaging status are moved to conditioning
  by the migration. (#35)
- **The Conditioning page follows the packaging**: a summary with **Finish**,
  then the carbonation guide for kegs or a bottle-conditioning card for
  bottles (priming record, 18-22 °C for about 2-3 weeks, a test date), then
  the trend. The cold crash and dry hop card and the planned packaging row
  are removed; both steps already show on the Fermentation page from the
  fermentation plan. (#35)
- **One keg temperature**: the conditioning temperature is the keg
  temperature the carbonation guide works from. (#35)
- API: `POST /batches/{id}/package` moves a fermenting batch into conditioning
  and only records on a batch already conditioning; nothing moves into the
  `packaging` status any more, and a complete batch goes back to conditioning.
  Brewfather imports map "packaging" to conditioning. (#35)

### Added

- **How did you package it? Kegs / Bottles**: a batch that was moved to
  Conditioning without a packaging record can record it there, without
  changing its status. (#35)

### Fixed

- Conditioning starts on the packaging date unless you typed a date yourself,
  and packaging writes its status note on the batch timeline. (#35)

### Maintenance

- Dependency updates: beautifulsoup4 4.15.0, eslint-config-prettier 10.2.0 and
  five GitHub Actions. (#2, #4, #5, #6, #9, #11, #15)
- A made-up YouTube key in the tests no longer looks like a Google API key.
  (#34)

## [2.2.1] - 2026-12-21

No database migration: pull the new image and restart.

### Fixed

- **Seed Defaults** on the Brew Schedule card no longer adds a Dry Hop day to
  every batch: it is added only when the batch has a dry-hop addition, and
  dated so the hops come out at the default cold crash. Existing tasks are not
  changed. (#32)

## [2.2.0] - 2026-12-21

Keg conditioning: the Conditioning page now says what temperature and
regulator pressure to use, shows the batch's trend, and takes readings by
hand. No database migration: pull the new image and restart.

### Added

- **Carbonation guide** on the Conditioning page (and the Packaged page while
  it carbonates): the regulator pressure, in psi and bar, and the keg
  temperature for your target CO2 volumes. The target defaults from the batch,
  else from the recipe's style family, and can be saved onto the batch. (#30)
- **Trend on the Conditioning and Packaged pages**: the whole batch's chart,
  with the conditioning part shaded and the packaging date marked. **Add
  reading** takes keg readings by hand (temperature from your controller,
  pressure from the regulator; gravity is optional), listed under the chart.
  (#30)
- **Suggested keg pressure** in the packaging sheet's forced carbonation, with
  a **Use** button that never overwrites what you typed. (#30)

### Changed

- **Packaging a batch unassigns its hydrometers** (e.g. an iSpindel) and
  closes their assignment history, so they stop adding readings to a batch
  that has left the fermenter. The Conditioning page notes when one is still
  assigned. (#30)
- API: `PUT /batches/{id}` accepts `target_co2_volumes` and `carb_temp_c`;
  `POST /batches/{id}/package` returns `unassigned_devices`. (#30)

## [2.1.1] - 2026-12-15

Polish from the first fresh-install tests: clearer recipe pages, a VAT rate
you choose yourself, more currencies, one date format, and documentation that
matches the app. No database migration: pull the new image and restart.

### Added

- **VAT rate setting** under Settings > User Preferences, blank by default.
  The shopping list no longer assumes a fixed 20 %. Each order keeps the rate
  it was placed at, and an install with older orders keeps its numbers: it
  reads as 20 % until you change it. (#27)
- **USD and CHF** as currencies. (#27)

### Changed

- **Recipe pages**: a visible Edit button; the create form asks for the recipe
  type and a target OG and FG, shows units, and no longer asks for ABV, IBU and
  colour (they are worked out from the ingredients); the "Unlinked" badge only
  appears once you have stock items; an empty recipe shows a neutral glass and
  "--" instead of zeros. (#25)
- **Dates and times** use one format everywhere, in your browser's locale, with
  the month written as a word. (#27)
- **Beer Styles**: missing ABV, IBU and colour values are hidden, long names
  wrap, and the refresh status is a plain sentence. (#27)
- Opening `/docs` or `/redoc` in a browser while signed out shows a "Sign in to
  HoppyBrew first" page instead of raw JSON. (#27)
- **Quieter logs**: database migration steps are only listed with
  `LOG_LEVEL=DEBUG`; warnings and errors still show. (#26)

### Fixed

- Dashboard batch tiles no longer repeat the batch number ("#1 #1"). (#27)
- Viewers no longer get a 403 in the browser console on the Beer Styles page.
  (#27)
- The server's fallback exchange rates (used when the ECB cannot be reached)
  now include CHF, DKK, SEK and NOK instead of converting them 1:1. (#27)

### Removed

- The `/debug-api` page, which was a 404 in every release build. (#26)

### Documentation

- The API docs, authentication guide and wiki describe sign-in as it works:
  every API route except sign-in, sign-out, the health checks and device
  ingest needs a token; the roles are viewer, brewer and admin; `/docs` needs
  a sign-in unless `API_DOCS=public`. The Home Assistant guide explains how to
  turn its endpoints on and send a token. (#28)
- The wiki's install, operations, troubleshooting and onboarding pages follow
  the README quick start. (#28)
- ROADMAP.md is now a short public roadmap; ideas are welcome in GitHub
  Discussions. (#28)
- Examples throughout use generic shop names and addresses. (#26)

## [2.1.0] - 2026-12-15

Makes a brand-new install usable on its own: you can now build a recipe from
scratch in the app, and a new database starts with an ingredient library.
Upgrading from 2.0.0 is in place: pull the new image and restart.

### Added

- **Recipe ingredients in the app**: on a recipe's page, brewers choose Edit to
  add, change and remove fermentables, hops, yeasts and other ingredients, with
  suggestions from the ingredient library. IBU and colour update as hops and
  malts change. (#20)
- **Estimated OG, FG and ABV**: worked out from the malts (at the recipe's or
  the equipment's brewhouse efficiency, with the same maths as brew-day
  planning) and the yeast's attenuation, so a recipe built in the app has an
  IBU as soon as it has malts. Estimates are marked "(est.)"; figures you type
  or import are never overwritten. The recipe edit form now takes an OG and
  FG. (#22)
- **Starter ingredient library** on a brand-new database: 24 fermentables,
  20 classic hop varieties, 10 generic yeast types and 6 common additions, all
  with generic names and free to reuse. Existing installs can add it with
  `python -m seeds starter_library`. (#21)
- **Getting started** card on the dashboard of a new install, for brewers and
  admins: change the password, add equipment, create or import a recipe, start
  a batch, plus links to the beer styles and the demo data. (#18)
- The empty **Beer Styles** page explains where styles come from and has a
  **Load styles** button (it downloads the current list and needs internet
  access). (#21)

### Changed

- **The interactive API docs** (`/docs`, `/redoc`, `/openapi.json`) now need a
  sign-in. The new `API_DOCS` setting makes them `public` again or turns them
  `off`; `PRODUCTION=true` still turns them off. (#18)
- The app image is published as `ghcr.io/hoppybrew/hoppybrew`, and
  `docker-compose.example.yml` and the guides now name it.
- Saving a new recipe opens the recipe instead of the dashboard. (#20)
- Colour on the recipe page and in the recipe list follows the EBC/SRM
  setting. (#22)
- Quick start: the download commands use `curl -fsSL`, so a failed download
  stops with an error instead of saving an error page as a file. Step 5 says
  where `http://localhost:3010/` works and how to reach HoppyBrew from other
  devices. SUPPORT.md says how often issues are looked at. (#18)

### Fixed

- Demo data (`HOPPYBREW_DEMO_DATA=true`) is seeded at most once per database:
  after `python -m seeds demo --remove`, a restart no longer brings it back or
  re-creates the demo accounts. (#18)
- Yeast amounts that aren't weights show as packs ("1 pkg") instead of "1.00 g",
  hops and other ingredients without a time no longer show "null min", and the
  stock-link button is visible on touch screens. (#20)

### Removed

- The unused per-service Dockerfiles; the app ships as one image built from
  the root `Dockerfile`. (#19)

## [2.0.0] - 2026-12-14

The first public release of HoppyBrew, and the first release since 1.1.1. It
covers a year of work. Read **Upgrading from 1.1.x** before you move an
existing install: a 1.1.x database is not upgraded in place, which is why
this is a new major version.

**Licence:** HoppyBrew is now licensed under the **GNU AGPL-3.0-or-later**
(it was MIT). You can still run, change and share it freely. If you run a
changed copy as a service for other people, you must offer them your source.
You can support the project on Liberapay (link in the README and under
Settings → About). (#771)

### Added

- **Guided brew day**: phases from setup through mashing, boil and chilling,
  a live session timer, mash and boil graphs with timers, ramp-to-boil,
  a whirlpool/hop-stand step, a sparge-water heating alarm, and a heat profile
  of your kettle that it learns from earlier brews (#66, #192, #196, #199,
  #201, #204, #205, #206, #207, #213, #465)
- **Volumes and efficiency**: record the volume at each brew-day step, see
  where the wort went, plan water from the losses your brews actually had, and
  get a measured brewhouse efficiency with the OG it predicts in planning
  (#495, #506, #525, #534, #543)
- Brew day: spills, liquid left in the kettle, pre-boil gravity and OG, and
  the time of each reading, broken down part by part, with a button to copy
  measured figures into the equipment profile (#728)
- **Water chemistry**: ion radar chart with style-based target ranges, a
  default RO source water on first run, and a mash pH you can predict, measure
  and correct, taking the grist into account (#37, #135, #145, #203, #493)
- **The whole batch lifecycle**: conditioning, a packaging sheet for bottles
  and kegs (priming sugar, CO₂), complete and archive, plus "Back to
  conditioning" from packaging. The calendar uses the real dates (#404, #406,
  #408, #410, #666)
- **Hydrometers**: iSpindel readings are received over your LAN with a token
  per device, calibrated in HoppyBrew from the tilt angle, and can be passed
  on to Brewfather (#394, #395, #466, #469, #470)
- **Fermentation page**: one chart with a colour per fermenter, plan vs
  actual, timeline notes, a readings table, points you can hide, zoom and pan
  that work on a phone, attenuation per fermenter and per batch, and a wort
  card with as-brewed ABV, IBU and colour (#467, #471, #473, #476, #477, #501,
  #513, #703)
- **Dashboard** as a brewery control room: what needs attention, live
  vessels with sparklines, what's next, and colour-coded stat cards (#130,
  #472, #474, #496)
- Optional **push notifications** through your own ntfy server (or ntfy.sh),
  set per user: mash done, heat sparge water, boil additions, boil done,
  hydrometer gone quiet (#468)
- **Several users**: an admin Users page, admin / brewer / viewer roles, and
  recipes, batches and profiles that belong to someone. Existing rows can be
  handed to a user in one step. Settings are stored per user on the server
  (#65, #437, #445, #569, #677)
- Recipes: scale to another batch size, clone, status filters. Batch planning:
  add misc ingredients from the library, correct a batch already in progress,
  and "Start Brew Day". Batch cards show the recipe, style and beer colour
  (#66, #98, #208, #210, #350, #424, #455, #778)
- **Orders and spending**: record past orders from invoices with VAT and
  currency per line, a Spending page, order pages, and a page per supplier
  with its orders and what you spent there (#700, #713, #765, #769, #783)
- **Inventory and shopping**: count the whole stock on a phone and save it in
  one go, jump from a stock item to its batches and orders, table or card
  view on the shopping and supplier lists, and order suggestions in the
  supplier's real pack sizes, with recipe ingredients matched to shop products
  (#128, #342, #343, #490, #526, #533)
- **Product catalogue**: products matched across suppliers, size variants,
  server-side paging, filters and sort, and pictures stored locally (#36, #48,
  #123, #134, #141, #176, #721)
- Products: a category tree, tag filters (fittings, keg systems and so on),
  a grouped view, "goes with" suggestions and the same product at other shops
  (#729, #730, #788)
- **Beer styles**: where each guideline came from, fact-check status, refresh
  from the app, a confidence rating for style matches, and a link to the
  source guideline (#45, #46, #47, #352, #361, #442, #508)
- **Video library**: brewing videos from YouTube with sections, search and
  watch tracking. An admin adds a YouTube Data API key in the app (#571)
- **Brewfather import**: recipes and batches, including packaging, notes and
  tasting, reusing profiles you already have. Also orders, a calendar, batch
  schedule, Gantt timeline and a task list per batch (#38, #50, #137, #151,
  #597, #601, #678)
- Calculators: hop alpha-acid decay, corrected carbonation and priming, yeast
  starter size. The Tools page works in litres, °C, psi and bar (#42, #402,
  #432, #546, #556, #648)
- **Installable app (PWA)** with a sidebar that folds to icons, toast
  messages when something fails, and dark mode throughout (#292, #329, #502,
  #693, #707, #714, #755)
- **Demo data**: `python -m seeds demo` (or `HOPPYBREW_DEMO_DATA=true` on an
  empty database) adds made-up recipes, a batch in each phase and a simulated
  hydrometer. `--remove` takes it all out again (#764)
- **Add-ons**: a plugin folder (`HOPPYBREW_PLUGINS_DIR`) where add-ons can add
  supplier importers, seed data, API routes and background jobs. A broken
  add-on is skipped and never stops the app. Price import for particular shops
  is no longer built in: the app keeps a generic importer for any shop whose
  sitemap lists its product pages, and `examples/plugins` shows how to write
  an add-on for a shop (#753, #780)
- The running version and build are shown in the app and on `/health`
  (`version`, `revision`) (#131, #148, #165, #475)

### Changed

- **One container instead of two**: the app image now serves both the web
  app and the API on one port, next to Postgres. A reverse proxy needs no
  separate `/api` rule (#379)
- **Database migrations** were rebuilt on a fresh baseline and run by
  themselves at startup. A migration that fails now stops the app, with the
  reason in the log. The old automatic schema patching at startup is gone
  (#115, #387, #388, #390, #392)
- The API is served under `/api` only. Request bodies with unknown fields
  are refused, creates answer 201, deletes answer 204, some paths are now
  kebab-case, and lists take `skip`/`limit` (#10, #488, #517, #532, #544,
  #631, #691, #717)
- A sign-in lasts 7 days instead of 30 minutes, and the browser keeps it in
  an HttpOnly cookie instead of local storage (#485, #671)
- On first start with no users, an admin is created with a random password
  that is printed once in the container log. No example password works any
  more (#763)
- Home Assistant endpoints are off unless you set
  `HOPPYBREW_HOME_ASSISTANT=true`. Sign-in and device messages no longer
  assume one particular setup (#754)
- Charts use Apache ECharts and show times in your browser's time zone (they
  showed UTC before) (#773)
- New logo and app icon (#757)
- Colour is stored on one scale and shown in EBC or SRM as you choose, money
  is stored as exact decimals, and every timestamp is time-zone aware (#348,
  #487, #512, #557, #621, #658, #720)
- An equipment profile now describes the kettle, not the batch, and can have
  a picture (#43, #456)
- Phone and tablet pass over every page: nothing scrolls sideways, larger tap
  targets, dialogs that fit in landscape, readable contrast, simpler
  navigation (#122, #328, #338, #340, #353, #529, #633, #641, #674, #696,
  #718, #765, #782)
- Product pages refresh politely (they obey the shop's robots.txt and crawl
  delay), and a shop that is down is reported as unavailable instead of
  failed (#726)
- A new README for people running HoppyBrew at home: screenshots, quick
  start, configuration and upgrading (#775)
- Release images are tagged per version and per commit (`sha-…`), built on
  Debian 13, and ship with an SBOM (#475, #725, #761)

### Fixed

- Deleting a recipe no longer deletes the brew history of its batches.
  Deleting a batch no longer fails on tasks, schedules or yeast harvests.
  Running the seed script no longer wipes a database that has data (#278,
  #332, #334, #500)
- Nothing you type is silently dropped, and bad input gets a clear message
  instead of an error page (#369, #415, #418, #551)
- Recipe pages no longer show values that aren't true, and the New Recipe
  form saves again (#420, #507)
- Hop amounts in grams instead of a ~1000× value, BeerXML units normalised,
  and IBU actually computed, per hop use the way Brewfather does it (#113,
  #116, #121, #160, #570)
- Stock: Record Purchase and Record Usage work again, brewing writes the
  stock ledger, and line costs follow pack sizes (#330, #539, #575, #584,
  #594, #599, #606, #612, #623, #679)
- Planning: saving the batch name no longer moves the brew date a day
  earlier, and malt and hop amounts save (#484, #627)
- The calendar no longer locks up the server, and big lists load faster
  (#337, #339, #347)
- Behind Cloudflare Access: an expired sign-in says so and offers a way back
  in, and phones no longer land on a 404 after signing in (#435, #481, #494)
- Attachments upload to a fresh Docker volume (they failed with a server
  error) (#761)
- A viewer can read the suppliers, so products no longer show their shop as
  "Unknown", and the Products page no longer offers a viewer buttons that
  change something (#781, #789)
- Many smaller fixes across recipes, batches, products, inventory, shopping
  list, suppliers, water, logging and settings (#44, #85, #88, #120, #154, #190,
  #191, #209, #373, #376, #480, #482, #483, #489, #530, #540, #549, #564,
  #565, #572, #573, #578, #588, #592, #603, #605, #617, #651, #652, #655,
  #683, #686, #687, #779)

### Security

- Sign-in is required by default, sign-in and the API are rate-limited, and a
  lost admin password can be reset with `HOPPYBREW_ADMIN_RESET` (#9, #90,
  #102, #106)
- Every endpoint checks the user's role: viewers can only read, and a
  brewer can no longer make itself admin (#282, #437)
- The app refuses to start with the built-in or an example `SECRET_KEY` or
  `DATABASE_PASSWORD`, or an example or too-short `HOPPYBREW_ADMIN_PASSWORD`
  (#257, #759)
- The database is no longer published on your network, and the app port
  listens on 127.0.0.1 by default (#257, #725)
- Cross-site scripting fixed in the Activity Log viewer, only `http(s)`
  addresses become links, and SVG attachments are blocked (#263, #331, #760)
- Supplier URL fetches can't reach your internal network, including through
  DNS rebinding (#268, #553)
- Error responses no longer leak internal details; uploads and request
  bodies have size limits (#275, #335, #531, #576, #583)
- Security headers, a report-only Content Security Policy, and sign-in
  brute-force protection that only trusts proxy headers from
  `TRUSTED_PROXIES` (#582)
- Dependencies updated (Nuxt 4 among them), and CI checks dependencies,
  secrets and licences on every change (#503, #504, #515, #520, #524)
- New guide for running behind a reverse proxy with HTTPS (Caddy, nginx),
  and a current SECURITY.md (#762, #774)

### Removed

- The separate backend and frontend images, and the LibreTranslate container
  from the compose file (translation still works with your own server via
  `LIBRETRANSLATE_URL`) (#379, #475)
- Highcharts (#773)
- The placeholder Library recipe and article pages; `/library` opens Videos
  (#754)
- Settings nothing used: `API_HOST`, `API_PORT`, `API_RELOAD`,
  `HOMEBREWING_API_KEY`, `WEATHER_API_KEY`, `SSL_REDIRECT`, `SMTP_*`,
  `BACKUP_*`, `ALEMBIC_DATABASE_URL`, `SQLALCHEMY_DATABASE_URL` (#763)
- The built-in price importers for particular shops, the four old page
  scrapers and the supplier seed that set them up (#780)
- Old scripts, sample data and documents that no longer applied (#725, #758)

### Upgrading from 1.1.x

- **Back up first**: dump the database and copy your uploads folder.
  `documents/guides/UPGRADE_AND_ROLLBACK.md` has the commands
- **A 1.1.x database is not upgraded in place.** The migration history was
  rebuilt (#387, #388), and 2.0.0 stops at startup on a database it can't
  place. It does not change that database. To bring your recipes over, export
  them as BeerXML from 1.1.x (or use a Brewfather "Export all" file), start
  2.0.0 on a new, empty database, and import them
- **Docker**: run the single app image with Postgres 16, using
  `docker-compose.example.yml` and a copy of `.env.example`. `HOPPYBREW_TAG`
  picks the release and `HOPPYBREW_PORT` the host port (default 3010, on
  127.0.0.1). Uploads live in a volume at `/home/app/uploads`. The app runs
  as uid/gid 1000, so a host folder must be `chown 1000:1000`. `API_URL`,
  `FRONTEND_PUBLIC_API_URL` and `BACKEND_INTERNAL_URL` are no longer needed:
  the browser calls `/api` on the app's own address
- **Required settings**: `SECRET_KEY` (at least 32 characters, e.g.
  `openssl rand -hex 32`) and `DATABASE_PASSWORD`. Without them, or with an
  example value, compose or the app refuses to start
- **First admin**: leave `HOPPYBREW_ADMIN_PASSWORD` blank and read the
  generated password once with `docker compose logs app`, or set your own of
  at least 8 characters
- **New optional settings**: `AUTH_COOKIE_SECURE` (auto/true/false),
  `ACCESS_TOKEN_EXPIRE_MINUTES` (default now 7 days), `PRODUCTION=true` to
  hide the API docs, `LOG_LEVEL`, the `MAX_*` upload limits,
  `REDIS_ENABLED` / `REDIS_URL` for an optional shared cache (#140),
  `HOPPYBREW_HOME_ASSISTANT`, `DEVICE_INGEST_BASE_URL` (the address
  hydrometers should post to), `HOPPYBREW_DEMO_DATA`, `HOPPYBREW_PLUGINS_DIR`,
  and `TRUSTED_PROXIES` / `CSP_MODE` / `LOGIN_THROTTLE_ENABLED`. All are
  listed with their defaults in `.env.example`
- **Scripts and integrations** must call `/api/...` (the old root paths are
  gone), send only the fields an endpoint declares, and expect 201/204 from
  creates and deletes. Home Assistant needs `HOPPYBREW_HOME_ASSISTANT=true`
- **Behind a reverse proxy**: point it at the one app port and set
  `AUTH_COOKIE_SECURE=true` and `PRODUCTION=true` for an install reachable
  from the internet. See `docs/deployment/reverse-proxy.md`

## [1.1.1] - 2025-12-18

### Added
- Semantic-version tagging support for Docker images in CI

### Fixed
- Prioritize DockerHub and make GHCR optional in the image publish flow
- Corrected the inventory API endpoint in `IngredientLinkDialog`
- Fixed unterminated string literals in `products/index.vue`

## [1.1.0] - 2024-12-17

### Added
- **Ledger-based inventory system** with full transaction tracking
  - Stock items with computed balances from transactions
  - Purchase, usage, and adjustment recording
  - Shopping list with wanted→ordered→shipped→received workflow
  - Dashboard with low stock alerts and expiring soon items
  - Cost analytics per item and category
- Backend: SQLAlchemy models for stock_items, stock_transactions, wanted_items
- Backend: Pydantic schemas for all stock ledger entities
- Backend: API endpoints for stock CRUD, transactions, shopping list workflow
- Backend: Alembic migration 0014_add_stock_ledger
- Frontend: `useStockLedger` composable with full API integration
- Frontend: Shopping List page (`/inventory/shopping-list`) with order workflow
- Frontend: Stock Management page (`/inventory/stock`) with dashboard, items, transactions
- Frontend: Navigation buttons to inventory index
- Frontend: "Add to Shopping List" button on product detail page
- `VERSION` file for centralized version tracking
- `VERSIONING.md` documenting SemVer strategy

### Fixed
- Frontend: `useStockLedger` API calls now use `fetch` pattern instead of non-existent `$api` plugin

### Changed
- Reorganized repository structure for better clarity and maintainability
- Moved all CODEX_AGENT_* instruction files to `.agents/` directory
- Archived 40+ historical documentation files to `documents/archive/`
- Enhanced `.gitignore` with better patterns for build artifacts and temporary files
- Updated README with Project Structure section
- Updated SUMMARY.md to reflect cleaner documentation structure

### Removed
- Removed `scripts/` directory (moved outdated orchestration scripts to archive)
- Removed `documents/issues/` directory (moved templates to archive)
- Cleaned up 23+ redundant markdown files from root directory

## [1.0.0] - Initial Release

### Added or Changed
- Added this changelog :)
- Fixed typos in both templates
- Back to top links
- Added more "Built With" frameworks/libraries
- Changed table of contents to start collapsed
- Added checkboxes for major features on roadmap

### Removed

- Some packages/libraries from acknowledgements I no longer use