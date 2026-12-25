<div align="center">
  <img src="documents/images/logo.png" alt="HoppyBrew logo" width="260">

  <h1>HoppyBrew</h1>

  <p>A free, self-hosted home-brewing app: recipes, brew days, fermentation and stock, on your own server.</p>

  <p>
    <a href="LICENSE.txt"><img src="https://img.shields.io/badge/licence-AGPL--3.0--or--later-blue" alt="Licence: AGPL-3.0-or-later"></a>
    <a href="https://liberapay.com/asbjorn"><img src="https://img.shields.io/badge/Liberapay-support-F6C915?logo=liberapay&logoColor=black" alt="Support HoppyBrew on Liberapay"></a>
  </p>
</div>

HoppyBrew runs as one Docker container next to a PostgreSQL database. You open
it in a browser on your computer or phone, and your brewing data stays on your
own machine. There is no account to create anywhere else and no subscription.

## Screenshots

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="documents/images/screenshots/dashboard-dark.webp">
    <img src="documents/images/screenshots/dashboard.webp" alt="Dashboard with the fermenting batch, its gravity and temperature, and the batches in progress" width="100%">
  </picture>
  <br><em>The dashboard: what is fermenting now, what is next, and how your batches compare with the plan.</em>
</p>

<table>
  <tr>
    <td width="50%"><picture><source media="(prefers-color-scheme: dark)" srcset="documents/images/screenshots/recipe-dark.webp"><img src="documents/images/screenshots/recipe.webp" alt="A recipe with its brew parameters, vital statistics and style match"></picture><br><em>A recipe, with calculated OG, FG, ABV, IBU and colour, and how well it fits its style.</em></td>
    <td width="50%"><picture><source media="(prefers-color-scheme: dark)" srcset="documents/images/screenshots/fermentation-dark.webp"><img src="documents/images/screenshots/fermentation.webp" alt="A fermenting batch with the gravity and temperature curve from an iSpindel"></picture><br><em>A batch in fermentation, with readings from an iSpindel and the fermentation plan.</em></td>
  </tr>
  <tr>
    <td width="50%"><picture><source media="(prefers-color-scheme: dark)" srcset="documents/images/screenshots/inventory-dark.webp"><img src="documents/images/screenshots/inventory.webp" alt="Inventory with total stock value, low-stock and expiry warnings, and recent purchases"></picture><br><em>Inventory: stock value, low-stock and expiry warnings, and recent purchases.</em></td>
    <td width="50%" align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="documents/images/screenshots/phone-dashboard-dark.webp"><img src="documents/images/screenshots/phone-dashboard.webp" alt="The dashboard on a phone" width="45%"></picture><br><em>On a phone. HoppyBrew can be installed as an app from the browser.</em></td>
  </tr>
</table>

The screenshots show the built-in demo data (see [Try it with demo data](#try-it-with-demo-data)).

## What it does

- **Recipes**: fermentables, hops, yeast, extras, mash, water and fermentation,
  with OG, FG, ABV, IBU and colour calculated as you edit. Scale a recipe to a
  new batch size, and see how well it matches a beer style.
- **Make it mine**: turn a recipe into one you can buy and brew: your size, what
  your shops sell, the price with delivery, and how the taste changes. See
  [Make it mine](#make-it-mine).
- **Shared recipes**: browse a public collection of beer and cider recipes,
  copy one to your own, and share yours. See [Shared recipes](#shared-recipes).
- **AI chat** (optional, off by default): ask about your recipes, batches and
  stock, and have a recipe or a change suggested, with an AI account of your own
  or a model on your own computer. See [AI chat](#ai-chat).
- **Flavour wheel**: learn to name what you taste, find out where it comes
  from, and what to do if it should not be there. See
  [Flavour wheel](#flavour-wheel).
- **Tasting Journal**: photos and notes of the beers and ciders you try
  somewhere else, also without a connection. Only you can see yours. See
  [Tasting Journal](#tasting-journal).
- **Batches**: follow each batch from planning through brew day and
  fermentation. Keg or bottle it to move it into conditioning, where the page
  follows the kegs or the bottles. Taste it as often as you like and see how it
  develops.
- **Cider**: recipes made from juice in place of a grain bill, and batches
  that go through a Must day in place of a brew day, with optional steps to
  stabilise and back-sweeten. See [Cider](#cider).
- **Brew day**: a guided checklist with a brew timer for the mash, boil
  additions and chilling, and a brew log.
- **Fermentation**: log gravity, temperature and pH by hand or from a
  hydrometer, follow a fermentation plan, and see it all on one chart.
- **Inventory**: stock kept as a ledger of purchases and use, stock counts,
  low-stock warnings, a shopping list, orders and a spending overview.
- **Products and suppliers**: your own product catalogue with prices and price
  history, CSV import and export, and matching of products to ingredients.
- **Profiles**: equipment, mash, fermentation and water profiles to reuse.
- **Styles**: browse beer and cider styles and their typical ranges.
- **Calculators**: ABV, IBU, colour, strike water, priming sugar, yeast
  pitching, dilution, water adjustment, hop schedule and hop decay.
- **Calendar and timeline** of your batches.
- **Users and roles**: admin, brewer and viewer accounts, so others in the
  house can look without changing anything.
- **Light and dark mode**, and a layout that works on a phone.

## Cider

HoppyBrew started as a beer app and can now follow a cider made from juice as
well. A recipe is a beer or a cider from the moment you create it, and a batch
takes the type of its recipe.

- **The recipe** has a must where a beer has a grain bill: juice in litres
  with its gravity (or Brix), plus sugar, honey or concentrate by weight, and
  additives such as yeast nutrient, pectic enzyme and Campden. There is no
  mash, boil or hop list. OG, FG and ABV are estimated from the blend, with
  the FG assuming the must ferments dry. A juice marked as containing
  preservatives gets a warning, because sorbate or benzoate can keep it from
  fermenting.
- **The batch** has a **Must** day where a beer has a brew day: prepare the
  must, optionally treat it with Campden and wait a day, then pitch the yeast.
  Fermentation, packaging and conditioning are the pages a beer uses, with the
  same readings, hydrometers, fermentation plans and chart.
- **After fermentation** two optional steps can be recorded, in the fermenter
  or in the keg: **Stabilise** (sorbate and Campden, with a wait) and
  **Back-sweeten** (juice, sugar or a non-fermentable sweetener, with a helper
  for how much juice reaches a target gravity or ABV). A back-sweetened cider
  shows two figures: the ABV the fermentation made, and the final ABV after
  the juice has thinned it.
- **Warnings**: a fermentable sweetener in a cider that was not stabilised, or
  was stabilised with Campden but no sorbate, can ferment again, and HoppyBrew
  says so on the batch and when you package it. It also says when priming
  sugar will not carbonate a stabilised cider.
- **Lists and the dashboard** show what each recipe and batch makes, and can
  be filtered to beer or cider, once you have both.
- **Cider styles**: the 16 cider and perry styles of the BJCP 2025 guidelines,
  as their OG, FG and ABV ranges with a link to the description on bjcp.org.
  They come with **Load styles** or **Refresh** on the Styles page, and a
  cider recipe is compared with them.

What it does not cover: this is cider from juice. There is nothing for
pressing apples, for mead or for wine, and no pasteurisation step. Export to
BeerXML is for beer only, because the format has no juice.

A new install has generic juices, sugars, sweeteners and cider additives in
its starter ingredient library. An install from before cider was added gets
them with this command, which adds what is missing and changes nothing else:

```bash
docker compose -f docker-compose.example.yml exec app python -m seeds starter_library
```

The design, the API and the calculations are described in
[docs/beverage-types.md](docs/beverage-types.md).

## Flavour wheel

**Library > Flavour Wheel** has 86 flavours of beer and cider in everyday
words. Zoom into the wheel, read the list, search for a word such as "butter"
or "soap", or answer a few questions if you cannot name what you taste. Each
flavour has a card: what it is like, where it comes from, the styles it belongs
in and, if it is a fault, why it happens, whether it is safe, and what to do now
and next time.

When you write down how a batch tasted, **Pick flavours** adds them, and you can
say how strong each one was. A batch can have many tastings, each with its own
date, so you can see how it develops: add them on a finished batch, and while it
conditions under **Setup**.

The advice is general. If a drink may have cleaner in it, has mould on it, or
makes you doubt, do not drink it. How the content is made, and its sources, is
in [docs/flavour-wheel.md](docs/flavour-wheel.md).

A batch and a recipe also show **Expected flavours**: the wheel with what the
ingredients should give, how strong, and why. While a batch conditions, that is
the **Flavour** view. After a tasting it shows what you found, what you did
not, and what you did not expect. Once a batch is packaged, a slider shows how
the flavours change until six months later: what fades, what grows, what may go
wrong, and when it is at its best. Each tasting is compared with its own day.
It is an estimate from the recipe, and
[docs/expected-flavours.md](docs/expected-flavours.md) says how it is made.

## Tasting Journal

**Library > Tasting Journal** is for what you drink somewhere else, such as on a
brewery trip. Take a photo of the bottle, the label or the tap list, and that is
an entry. Add the name, a comment, a rating, flavours, and if you would drink it
again, now or later. Photos you took before with the phone's own camera work
too, and bring their date.

It works without a connection: entries and photos wait on the phone and upload
when there is one again. Before a trip, open HoppyBrew once on the phone with a
connection. Entries can be grouped by trip, with a short summary, and you can
download everything as a zip.

Only you can see your journal. The place where a photo was taken is removed
before it leaves the phone. [docs/tasting-journal.md](docs/tasting-journal.md)
has the limits and the details.

With the [AI chat](#ai-chat) set up, the AI can read the label or the tap list on
a photo and suggest the name, brewery, style and ABV. It asks you before the
first photo leaves your server, and you decide what is filled in.

## Make it mine

A recipe from somewhere else rarely matches what your shops sell. Open a beer
recipe and choose **Make it mine** in its menu. Set your size, and HoppyBrew finds
each ingredient in the catalogue of your own shops, or something close when they
do not have it. You see what each replacement changes in the taste, compare the
ways to buy it with delivery, and change what you like. Then you save it as your
own recipe, with a link to the original and with your shopping list filled in.

You buy the full amount unless you choose to use your own stock. Nothing is
ordered for you, and it all works without an AI. How it decides, and how to enter
the delivery prices of a shop, is in [docs/make-it-mine.md](docs/make-it-mine.md).

## Shared recipes

**Library > Shared Recipes** shows recipes that brewers have shared with
everyone, in a [public collection on GitHub](https://github.com/hoppybrew/recipes).
Search it, filter it by beer, cider or style, look at a recipe in full, and
copy it to your own recipes. The copy is an ordinary recipe that you can change
and brew. It keeps its author's name, its licence and a link to the original.
A recipe marked **Not brewed yet** has not been tried by its author, and nobody
has rated it.

**To share a recipe of your own**, open it, choose **Share** in its menu and
fill in the name to credit and a description. The window shows exactly the text
that will be public. Your account, prices, suppliers, stock, batches and
tasting notes are never in it, and the recipe's notes only if you tick them.
HoppyBrew then opens a form on GitHub with the text filled in. You submit it
there yourself, so you need a GitHub account. A maintainer looks at it before it
is published. Shared recipes are under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/): anyone may use them
if they credit you, so only share what you wrote yourself.

**To rate a recipe you brewed**, choose **Rate it** on the shared recipe or on
your copy of it. Pick 1 to 5 stars, add a note if you like, and send the form
that opens on GitHub. Your rating is public, under your GitHub name.

**What your server sends:** when somebody opens Shared Recipes, or the chart or
Find by taste on the Styles page (which mark the shared recipes), your HoppyBrew
server, not the browser, fetches the list, the recipe and its ratings from
`https://hoppybrew.github.io/recipes/`, which GitHub hosts. GitHub sees your
server's internet address and the name HoppyBrew, and nothing about you, your
recipes or your install. The list is kept for an hour. Nothing is fetched at
startup or in the background.

**To switch it off**, set this in `.env` and restart:

```bash
HOPPYBREW_SHARED_RECIPES_URL=
```

The same setting takes the https address of a collection of your own. The file
format and how it all works are in
[docs/shared-recipes.md](docs/shared-recipes.md).

## AI chat

HoppyBrew can talk to an AI, if you bring one. An administrator connects it
under **Settings > AI chat**: Mistral (recommended), Anthropic (Claude), OpenAI,
or any server with an OpenAI-compatible API, such as Ollama or LM Studio at home.
Until then there is no button and nothing is sent to anyone.

The chat opens beside the page and knows the recipe or batch you are looking at.
It can look things up in your recipes, batches, stock and your own Tasting
Journal, and it can suggest a
new recipe or a change to one, for beer and cider. HoppyBrew works out the
figures, and **nothing is saved until you accept it.**

**What your server sends:** your question, the open recipe or batch, and what
the AI looks up go from your server to the provider you chose. A photo of your
Tasting Journal goes only when you ask to have it read. Names, email
addresses, prices, suppliers and orders do not. The provider bills the owner of
the key. The set-up of each provider, the costs, the limits and how to switch it
off are in [docs/ai-chat.md](docs/ai-chat.md).

## Quick start

You need a machine with Docker and Docker Compose, for example a home server
or a NAS.

1. Get the compose file and the settings template:

   ```bash
   mkdir hoppybrew && cd hoppybrew
   curl -fsSLO https://raw.githubusercontent.com/hoppybrew/hoppybrew/main/docker-compose.example.yml
   curl -fsSL -o .env https://raw.githubusercontent.com/hoppybrew/hoppybrew/main/.env.example
   ```

   `-f` makes `curl` stop with an error if a download fails, instead of
   saving the error page as the file.

2. Open `.env` and fill in the two required values, `SECRET_KEY` and
   `DATABASE_PASSWORD`. Any long random string works; this prints one:

   ```bash
   openssl rand -hex 32
   ```

3. Start HoppyBrew. This pulls the image, `ghcr.io/hoppybrew/hoppybrew`:

   ```bash
   docker compose -f docker-compose.example.yml up -d
   ```

4. Find the admin password. On the first start HoppyBrew creates an `admin`
   account with a random password and prints it **once** in the container log:

   ```bash
   docker compose -f docker-compose.example.yml logs app
   ```

   Look for the box that starts with "HoppyBrew first run". The password is
   not shown again, so sign in and change it under **My Account**. If you
   would rather choose it yourself, set `HOPPYBREW_ADMIN_PASSWORD` (at least 8
   characters) in `.env` before the first start.

5. Open HoppyBrew and sign in as `admin`. In a browser **on the server
   itself**, the address is <http://localhost:3010/> (or the `HOPPYBREW_PORT`
   you set).

   The compose file publishes the port on `127.0.0.1` only, so that address
   does not work from another computer or a phone yet. To reach HoppyBrew
   from other devices, either:

   - put a reverse proxy with HTTPS in front of it, as
     [Running HoppyBrew behind a reverse proxy](docs/deployment/reverse-proxy.md)
     explains; or
   - change the `ports:` line in `docker-compose.example.yml` to
     `"${HOPPYBREW_PORT:-3010}:8000"`, as the comment above it says, run
     `docker compose -f docker-compose.example.yml up -d` again, and open
     `http://<server address>:3010/`.

   HoppyBrew's own sign-in protects every page either way. To look before you
   open the port, an SSH tunnel works too: `ssh -L 3010:localhost:3010
   <you>@<server>`, then open <http://localhost:3010/> on your own computer.

### First steps in the app

While the install is new (no batch yet and fewer than five recipes), the
dashboard shows a brewer or an admin a **Getting started** card with the first
steps; hiding it is remembered in that browser. The full list:

- Change the admin password under **My Account**.
- Under **Users**, add an account for yourself (role brewer) and for anyone who
  should only look (role viewer).
- Add your equipment under **Profiles > Equipment**, so recipes use your
  volumes and efficiency.
- Load the styles: on the empty **Styles** page, click **Load styles** (the
  beer styles need an internet connection; the cider styles come with the
  app).
- A new install starts with a library of common ingredients (malts, hops,
  yeasts and more) to build your recipes from. It is not browsable yet: its
  ingredients appear as suggestions when you add ingredients to a recipe.
- Create a recipe under **Recipes**, as a beer or a cider. It opens on its own
  page, where you choose **Edit** to add malts, hops, yeast and other
  ingredients (for a cider: juice, sugar, additives and yeast); OG, FG, ABV,
  and for a beer IBU and colour, are estimated as you go. Or import your beer
  recipes from Brewfather or BeerXML (see
  [Optional integrations](#optional-integrations)).
- Start a batch from the recipe and follow it through brew day.

### Try it with demo data

To look around first, start a fresh install with `HOPPYBREW_DEMO_DATA=true` in
`.env`. On an empty database HoppyBrew then adds a made-up brewery: ten beer
recipes and a cider recipe, six beer batches (one in each phase) and a cider
conditioning in a keg, a fermenting batch with iSpindel readings, an example
shop with products and orders, and some stock. It also
creates the users `demo-brewer` and `demo-viewer`, whose passwords are printed
once in the log, like the admin's.

The demo is seeded **once** per database. Later starts never add it again,
also not after you have removed it, so once it is in you can set
`HOPPYBREW_DEMO_DATA` back to `false` (leaving it on does no harm).

All demo names start with `[Demo]`. To remove the demo data and keep anything
you added yourself:

```bash
docker compose -f docker-compose.example.yml exec app python -m seeds demo --remove
```

## Configuration

Every setting is listed in [`.env.example`](.env.example), with a short
description and its default. Most people only need these:

| Setting | What it does |
|---|---|
| `SECRET_KEY` | Required. Signs sign-ins. At least 32 characters. |
| `DATABASE_PASSWORD` | Required. Password of the PostgreSQL user. |
| `HOPPYBREW_TAG` | The release to run. Leave it unset for the version the compose file came with. |
| `HOPPYBREW_PORT` | Port on the host, default `3010`. |
| `HOPPYBREW_ADMIN_PASSWORD` | Choose the first admin's password (at least 8 characters) instead of getting a random one. Only used on the very first start. |
| `HOPPYBREW_DEMO_DATA` | `true` adds the demo brewery to an empty database, once. |
| `HOPPYBREW_SHARED_RECIPES_URL` | Where [Shared Recipes](#shared-recipes) and the [list of shops](docs/shop-list.md) come from. Set it to nothing to switch both off. |
| `HOPPYBREW_AI_KEY`, `HOPPYBREW_AI_KEY_FOR` | The [AI chat](#ai-chat)'s key and the provider or address it is for, instead of saving it in the app. |
| `MAX_JOURNAL_STORAGE_PER_USER` | Room for each person's [Tasting Journal](#tasting-journal) photos, in bytes. 1 GB by default. |
| `LOG_LEVEL` | `INFO` by default; `DEBUG` when you are chasing a problem. |

Uploaded pictures and attachments are kept in the `uploads` volume, and the
database in the `postgres_data` volume. Back up both.

## Upgrading

The compose file pins HoppyBrew to a release, so nothing changes until you set
a new `HOPPYBREW_TAG`. Database changes are applied when the app starts.
[Upgrade and roll back](documents/guides/UPGRADE_AND_ROLLBACK.md) explains how
to back up first, upgrade, check the result and go back if needed. Read the
[changelog](CHANGELOG.md) for what each release changes.

## Optional integrations

- **iSpindel hydrometers**: add the device under **Settings > External
  Devices**. HoppyBrew shows a token once; set the iSpindel's HTTP service to
  post to `/api/ingest/ispindel` on your HoppyBrew address with that token.
  Readings go to the batch the device is assigned to. You can calibrate the
  device in HoppyBrew and, if you like, also forward each reading to
  Brewfather. The device must be able to reach HoppyBrew over your network.
- **Brewfather import**: upload Brewfather's "Export all" JSON under **Tools >
  Brewfather Import** to bring in recipes, batches, inventory, profiles and
  stock.
- **BeerXML**: import recipes from a BeerXML file on the `/ImportXML` page.
  Export to BeerXML is available through the API
  (`/api/recipes/{id}/export/beerxml`).
- **ntfy notifications**: under **Settings > Notifications**, point HoppyBrew at
  an [ntfy](https://ntfy.sh) server and topic to get brew-day alarms on your
  phone (mash done, sparge water, boil additions, boil done) and a message when
  a hydrometer stops reporting.
- **Video library**: an admin can add a YouTube API key and brewing channels to
  browse their videos inside HoppyBrew.
- **Home Assistant** (experimental): set `HOPPYBREW_HOME_ASSISTANT=true` to turn
  on read-only REST endpoints under `/api/homeassistant/` with batch status.
  They are off by default, and they need a signed-in user's token.

## Development

The backend is FastAPI with SQLAlchemy and Alembic on PostgreSQL. The frontend
is a Nuxt 4 single-page app with shadcn-vue, built into the same image and
served by the backend on one port. `docker-compose.yml` builds the image from
source.

- [DEVELOPMENT_GUIDE.md](DEVELOPMENT_GUIDE.md): local setup, running the
  backend and the frontend with hot reload, and tests.
- [CONTRIBUTING.md](CONTRIBUTING.md): how to propose a change.
- [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) applies to everyone taking part.

The interactive API docs are at `/docs` on your HoppyBrew address. Sign in to
the app in the same browser first; `API_DOCS` in [`.env.example`](.env.example)
makes them public or turns them off.

Questions and bug reports go to the
[issue tracker](https://github.com/hoppybrew/hoppybrew/issues); see
[SUPPORT.md](SUPPORT.md) first.

## Security

Please report security problems privately, as described in
[SECURITY.md](SECURITY.md), and not in a public issue.

## Licence

Copyright (C) 2026 Asbjorn Bordoy. Licensed under the GNU AGPL v3.0.

HoppyBrew is free software under the GNU Affero General Public License v3.0 or
later (`AGPL-3.0-or-later`); the full text is in [LICENSE.txt](LICENSE.txt).
If you run a modified version on a server that other people use, the AGPL
requires you to offer them the source of your modified version.

Third-party components keep their own licences; see [NOTICE](NOTICE). Each
GitHub Release lists every dependency in CycloneDX SBOMs.

## Support

HoppyBrew is maintained in spare time; issues are usually looked at about once
a week, often at the weekend. Bugs with clear steps to reproduce come first.
See [SUPPORT.md](SUPPORT.md) for where to ask.

HoppyBrew is free and keeps your brewing data on your own server. Donations
help keep it maintained.

[![Support HoppyBrew on Liberapay](https://img.shields.io/badge/Liberapay-Support%20HoppyBrew-F6C915?style=for-the-badge&logo=liberapay&logoColor=black)](https://liberapay.com/asbjorn)

You can give once or regularly: Liberapay lets you pay a single amount in
advance with manual renewal (nothing more is charged unless you renew), or set
up weekly, monthly or yearly support.

## Acknowledgements

HoppyBrew started as a software engineering course project at IU International
University of Applied Sciences, and Brewfather was the inspiration for it.

It is built on FastAPI, SQLAlchemy, Alembic, PostgreSQL, Nuxt, Vue, shadcn-vue
and many other open-source projects; [NOTICE](NOTICE) lists them with their
licences.
