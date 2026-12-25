# The list of shops

**Find shops** on the Suppliers page shows shops that sell brewing ingredients
and deliver to the brewer's country. The brewer ticks the ones they want, and each
becomes a supplier, with where it delivers and what a parcel costs.

- **Always by name.** Nobody can be listed higher.
- **No products and no prices of products.** A new shop starts empty: enter,
  import or read its products as for every other supplier.
- **Nothing is sent.** The app asks for one file, with nothing about the install.

## Where it comes from

`shops.json`, beside the [shared recipes](shared-recipes.md), read by the same code
with the same limits: https only, no redirects, kept for an hour, and off when
`HOPPYBREW_SHARED_RECIPES_URL` is empty. `GET /shop-directory` serves it to everyone
signed in; `modules/shop_directory.py` reads it.

```json
{
  "format_version": 1,
  "shops": [
    {
      "name": "Example Brew Shop",
      "website_url": "https://shop.example",
      "country_code": "SK",
      "currency": "EUR",
      "delivers_to": ["SK", "CZ"],
      "delivery": {
        "SK": { "tiers": [{ "up_to_kg": 10, "price": 5.4 }, { "up_to_kg": 30, "price": 7.5 }] }
      },
      "checked": "2026-12-25"
    }
  ]
}
```

- Countries are codes of two letters. `delivers_to` lists every one of them: "EU"
  is not a code.
- Prices are in the shop's own currency, with VAT. A tier without `up_to_kg` is for
  any heavier parcel. `free_from` and `malt_max_kg` can stand next to `tiers`.
- A country without a price is shown as "Delivery price not known". Leave it out
  rather than guess.
- `checked` is the day somebody last read it on the shop's own pages.
- The app leaves out an entry it cannot read and ignores keys it does not know.
