# Shared recipes

A public collection of beer and cider recipes that every HoppyBrew install can
browse and copy from, and that any brewer can add to. The [README](../README.md#shared-recipes)
says how to use it. This page is about how it works.

## Two sides

- **The collection** is the repository
  [hoppybrew/recipes](https://github.com/hoppybrew/recipes): one JSON file per
  recipe, an `index.json` made from them, and scripts that check every change.
  GitHub Pages serves it at `https://hoppybrew.github.io/recipes/`. It is plain
  files, so there is no HoppyBrew server and no account.
- **The app** reads those files. It never writes to the collection: sharing
  opens a form on GitHub that the person submits as themselves, and a maintainer
  accepts it there.

Both sides are held to one contract. The collection's `schema/recipe.schema.json`,
its test samples and a few of its recipes are copied to
`services/backend/tests/fixtures/shared_recipes/`, and
`tests/test_shared_recipe_contract.py` checks that the app and the schema accept
and refuse the same files. When the format changes, change it in the collection
first, then copy the files.

## The file format

The format is the collection's own, version 1, and is documented there in
`docs/format.md`. In short: units are part of the key (`amount_kg`, `amount_g`,
`temperature_c`, `colour_ebc`), `beverage_type` is `beer` or `cider`, `licence`
is `CC-BY-4.0`, `brewed` is `yes` or `not yet`, `based_on` credits the recipe it
was adapted from, and `calculated` holds the OG, FG, ABV, IBU and colour.

`modules/shared_recipe_format.py` is the app's side: it reads a file strictly
(an unknown key, HTML, a hidden character or a number out of range refuses it),
turns it into a recipe and turns a recipe into a file. The figures are always
worked out by the app's own estimate code, never taken from the file, so a
copy's figures are the ones the page showed.

## Reading the collection

`modules/shared_recipes.py` is the only place that contacts the address, and only
when somebody opens the list or a recipe. The chart and "Find by taste" on the
Styles page show shared recipes too, so opening one of those asks for the list;
the cards and the table there do not.

- `HOPPYBREW_SHARED_RECIPES_URL` is the address. Unset means HoppyBrew's own
  collection, empty means off. It must be `https`.
- Requests go through `utils/safe_fetch.py`: https to a public address, and no
  redirect is followed. They time out after a few seconds and have a size limit. They
  carry `HoppyBrew` as the user agent and nothing about the install.
- The index and up to 200 recipes are kept in memory for an hour, then asked for
  again with the `ETag`, which costs GitHub and the install next to nothing when
  nothing changed. A restart empties the cache.
- When the address does not answer, the last copy is used and the page says how
  old it is. Without a copy the page says so. The list endpoint answers 200 in
  every state, with `status` one of `fresh`, `cached`, `unavailable` or `off`.
- An entry of the index that cannot be read is skipped and logged. The others
  are not affected.

## Copying a recipe

A copy is made by the code that creates every recipe, in one transaction, and
belongs to the person who made it. Its style is the installed style of the same
name, in the same guideline where possible, or the one with the same code in that
guideline. Without a match the copy has no style, and its page says which style
it was written for.

The credit goes in `recipes.shared_source` (JSON): author, licence, address, and
the original's description, tags, mash and water, for which a recipe has no
columns. It is not in `brewer` or `notes` alone because the brewer can edit
those, and the licence asks for the credit to stay. It follows the recipe into a
clone and into the snapshot a batch is brewed from. It has nothing to do with
`origin_recipe_id`, which means "the recipe this snapshot was brewed from".

A viewer can look at shared recipes but not copy or share, as everywhere else.

`/library/recipes?style=<name>` opens the list on one style. The Styles page
links to it.

## Sharing a recipe

`POST /recipes/{id}/share` answers with what would be published, word for word,
and sends and stores nothing. The dialog shows that text and can only hand over
the text on screen.

- **Left out always**: the owner, prices, suppliers, stock links, batches,
  pictures and tasting notes. The notes of the recipe and of its ingredients are
  left out unless they are ticked.
- **Somebody else's name** in the recipe's brewer field, or a recipe owned by
  another user, asks "did you write this?" first. Imported recipes often carry
  such a name.
- **A copy that was not changed** is refused, because it is in the collection
  already. A changed copy is shared as the sharer's own version, with the
  original's name, author, licence and address in `based_on`. That is what CC BY
  asks of an adaptation, and it cannot be edited away in the dialog. It needs a
  name of its own first, because the collection takes a name once.
- **A long recipe** does not fit in a web address. The dialog then offers the
  text to copy or save, and says where to paste it.
- A tertiary fermentation stage and the equipment profile have no place in the
  format and are left out.

## Ratings

A rating is a score from 1 to 5 and an optional note, from somebody who brewed
the recipe. There is no server for it: a rating is an issue on the collection's
repository, made with its form `rate-recipe.yml`, and the collection's build
reads all of them. How they are counted and which notes are shown is described
there, in `docs/maintaining.md`.

- **Reading.** `index.json` has a `rating` (`average`, `count`, and `dates`:
  when the last 50 were sent) for each recipe that somebody rated, and `ratings/<slug>.json` has how many gave each score
  and the notes. The second is asked for only when a rated recipe is opened. A
  rating or a note that cannot be read is left out; it never takes the recipe
  with it.
- **Best rated** does not sort by the bare average, or a single 5 would beat
  ten that are nearly all 5. Each recipe starts with three imaginary ratings of
  3.5, and recipes without a rating come last.
- **Trending** puts the recipes with the most ratings in the last 30 days
  first, then those with the most in 90 days, then the best rated. HoppyBrew
  counts them from `dates` when the list is read, so nothing has to run on a
  schedule. The choice appears once at least three recipes were rated in the
  last 90 days (`trending` in the answer); before that it would say little.
- **Rating** happens on GitHub. The app fills in the form (`ratingFormUrl` in
  `lib/sharedRecipe.ts`) from the recipe's own address, so a copy among your
  recipes can be rated too. It sends nothing itself, and does not know who has
  rated what.

## A collection of your own

Any https address that serves an `index.json` and the recipe files in the same
format will do; the scripts in the collection's repository make both. For an
address of the form `https://<owner>.github.io/<repository>/` the Share dialog
opens that repository's form. For any other it offers the text and the file only,
and ratings are shown but cannot be given.

## API at a glance

| Request | Who | What |
|---|---|---|
| `GET /shared-recipes` | everyone signed in | The list: `search`, `beverage_type`, `style`, `sort` |
| `GET /shared-recipes/{slug}` | everyone signed in | One recipe: the file, the recipe a copy of it would be, and its ratings |
| `POST /shared-recipes/{slug}/copy` | brewer, admin | A copy among the caller's recipes |
| `POST /recipes/{id}/share` | brewer, admin | What sharing the recipe would publish |
