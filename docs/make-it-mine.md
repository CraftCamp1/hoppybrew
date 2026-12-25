# Make it mine

A recipe from somebody else asks for the malts of their maltster, the hops of
their shop and the size of their pot. **Make it mine** turns it into one you can
buy and brew: your size, ingredients your shops sell, what it costs with
delivery, and how the taste changes. You save it as your own recipe, with a link
to the original and with everything you need on the shopping list.

Open a beer recipe and choose **Make it mine** in its menu. The original is never
changed, and nothing is ordered.

## What you see

1. **How much do you want to brew?** All amounts follow.
2. **What goes in it?** Every ingredient, with what is used for it: the same
   thing, a **close** or a **makeshift** replacement, something from the
   supermarket, or nothing because no shop has it. **Change** opens another
   choice and other amounts.
3. **Will it taste like the original?** The [expected
   flavours](expected-flavours.md) of both beers next to each other: what is
   gone, weaker, stronger, new and the same.
4. **Where do you buy it?** Up to three ways: the closest to the original, all
   from one shop, and the lowest price. Each with delivery.
5. **Save it as your own.** Then plan the brew, or open the shopping list.

**You buy the full amount.** What is on your shelf may be meant for another
brew, so it is only used when you say so: **Use mine** for one ingredient, or
**Use my shelf where I can** for all of them. The order windows in Planning work
the same way: they start from the full amount, and **Only what is missing** is
one press away.

A batch of a recipe you made this way shows the same comparison in Planning,
under **Expected flavours**.

## Your shops

It compares the shops in your own catalogue (**Products and suppliers**), with
the prices from the last time each shop was read. A shop is left out until you
tick it when its prices are more than 60 days old or unknown, or when nobody has
entered what it charges for delivery.

**Enter the delivery prices** once for each shop: open the shop, press **Edit**,
and fill in **Delivery to you**. A price for each weight, or one price without a
weight if every parcel costs the same. Two more boxes are for shops that send
for free above an amount, or that limit the malt in one parcel. Prices are in the
shop's own currency and are shown in euros.

**Say where you live** in **Settings → User Preferences → Your country**. Shops that
do not deliver there are left out until you tick them, and move to **Other shops** on
the Suppliers page. Until you change **Delivers to** on a shop, the app goes by the
shop's own country, and by whether you entered a delivery price.

**Find shops**, on the Suppliers page, offers shops that deliver to your country from
a [public list](shop-list.md), with what a parcel costs where that is known.

It is an estimate. The weight is worked out from the packs, and the shop's own
page has the last word.

## With the AI chat

Everything on the page works without an AI. If you have the [AI
chat](ai-chat.md), **Ask the AI for ideas** opens it with a question that you can
change before you send it. The AI hears which ingredients are for sale and what
can replace the others, never which shop sells them or at what price. If you save
its suggestion as a new recipe, that recipe is linked to the original too.

## For whoever changes it

| Part | Where |
|---|---|
| Which product is which ingredient, and what can replace it | `services/backend/modules/make_it_mine/equivalents.json`, read by `equivalents.py` |
| What the shops sell of it, in packs and euros | `offers.py` |
| The plan of a recipe, the figures of a version, saving it | `service.py`; the routes are in `api/endpoints/make_it_mine.py` |
| Amounts, packs, parcels and the ways to buy | `services/nuxt3-shadcn/lib/makeItMine/` (plain functions) |
| What the brewer chose | `composables/useMakeItMine.ts` |
| The page | `pages/recipes/[id]/make-it-mine.vue`, `components/makeItMine/` |
| Two beers compared | `lib/flavours/compare.ts`, `components/flavour/FlavourComparison.vue` |

The server says once what is possible. Everything the brewer changes after that
is worked out in the browser, so it shows at once. Only the gravity, strength,
bitterness and colour come from the server, from the same code that stores them.

### The table

`equivalents.json` has groups of products that are the same thing from different
makers, with the words shops use for them in several languages, and the swaps
between the groups. It is part of the app: no database, no network. To add a
product, add its name to the `words` or `aliases` of its group, or to its
`members`. A swap has a `fit` (`close` or `makeshift`), a `factor` when it needs
more or less of the other one, and a `note` for the brewer. If you are not sure
that two things are the same, make it a swap.

### The rules

- **Malt and sugar** follow the size and the swap's factor.
- **Hops that boil for 30 minutes or more** are there for bitterness: their weight
  follows the alpha acid of the pack. Later hops are for aroma and keep their
  weight.
- **Yeast** is worked out from the size, not from the original's packs: 0.6 g of
  dry yeast for a litre of ale, 1 g for a cold lager, or one liquid pack for 25
  litres.
- **Packs** are whole, and 3% too little is enough.
- **The way to buy** weighs the price, the delivery and how far the replacements
  are from the original. A replacement counts as extra euros: many in **Closest to
  the original**, few in **Lowest price**. Only the lowest price uses old hops or
  goods past their date.
