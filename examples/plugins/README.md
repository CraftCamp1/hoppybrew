# Example HoppyBrew plugin

A plugin adds shop scrapers, seeds, API routes or background tasks to
HoppyBrew without changing the app. `example_shop/` is a complete,
runnable one for a made-up shop ("Example Homebrew Shop", `shop.example`);
copy it as the start of your own. The backend's
`tests/test_modules/test_example_shop_plugin.py` runs it.

## Writing one

A plugin is a Python package with a `plugin.py` that defines
`register(registry)`:

```python
def register(registry):
    registry.add_scraper(MyShopScraper, hosts=["myshop.example"])
    registry.add_seed("my_shop", seed_my_shop, description="My shop as a supplier")
    # registry.add_router(router, prefix="/things", access="write")
    # registry.add_background_task(start, stop, name="nightly")
```

- **Scrapers** subclass `Services.Scrapers.catalogue_base.CatalogueScraper`
  (or `GenericSitemapShopScraper` / `SitemapProductPagesScraper` for a shop
  whose sitemap lists its product pages) and yield one dict per product.
  `hosts` are the shop's website hosts: a supplier with that website gets
  the scraper's configuration on its own, and the Configure Scraper list
  shows it. Fetch only through the `PoliteFetcher` you are given (robots.txt,
  the shop's pace, the SSRF guard).
- **Seeds** take a database session; run them with `python -m seeds <name>`.
- **Routers** are served under `/api/plugins/<plugin name><prefix>` behind
  one of the app's guards (`read`, `read_write`, `write`, `admin`).
- A plugin that fails to load is logged and skipped; the app still starts
  and `/health` says `degraded`. `GET /api/plugins` says why.

## Installing one

- **Mount a folder** (no image rebuild): put the package in a folder, mount
  it into the container read-only and point `HOPPYBREW_PLUGINS_DIR` at it.
  The folder can hold several plugin packages.

  ```yaml
  services:
    app:
      environment:
        HOPPYBREW_PLUGINS_DIR: /home/app/plugins
      volumes:
        - ./plugins:/home/app/plugins:ro
  ```

- **pip**: give the package a `pyproject.toml` with the entry point
  `[project.entry-points."hoppybrew.plugins"] my_plugin = "my_plugin.plugin:register"`
  and install it into an image built `FROM` HoppyBrew's.

Plugins are read once, at startup: restart the app after changing one.
