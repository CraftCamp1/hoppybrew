# backend/api/router.py

from fastapi import APIRouter, Depends
from config import settings
from auth import (
    require_active_user,
    require_admin_if_auth_enabled,
    require_writer,
    require_writer_unless_read,
)
from .endpoints import (
    brewfather_import,
    recipes,
    batches,
    hops,
    miscs,
    yeasts,
    fermentables,
    health,
    logs,
    questions,
    style_guidelines,
    styles,
    beer_styles,
    references,
    mash_profiles,
    water_profiles,
    equipment_profiles,
    fermentation_profiles,
    fermentation_readings,
    fermentation_plan,
    carbonation_estimate,
    batch_annotations,
    batch_steps,
    batch_tastings,
    users,
    trigger_beer_styles_processing,
    homeassistant,
    devices,
    device_ingest,
    reauth,
    calculators,
    currency,
    upload_limits,
    yeast_management,
    ingredient_library,
    suppliers,
    supplier_products,
    supplier_scraper_config,
    product_matching,
    ingredient_substitutes,
    stock_ledger,
    make_it_mine,
    recipe_attachments,
    order_attachments,
    plugins,
    batch_tasks,
    app_settings,
    batch_schedule,
    notifications,
    dashboard,
    video_library,
    video_library_admin,
    shared_recipes,
    shop_directory,
    ai_chat,
    journal,
    ai_admin,
)

# Router-level authorization (issues #217, #309).
#   _READ       -> any authenticated, active user (routers that only read/compute).
#   _READ_WRITE -> any active user may GET/HEAD/OPTIONS; every other method needs
#                  a writer role (brewer/admin). For routers whose reads are
#                  brewing data: recipes, batches, ingredients, inventory, styles,
#                  profiles, fermentation, plus the install's unit preferences
#                  (/settings, #568), the product catalogue (#581) and the
#                  suppliers themselves (#767). This is what lets a viewer --
#                  the default role -- look at the brewery without changing it.
#   _WRITE      -> a writer role for every method, reads included. For routers
#                  whose reads are not for a viewer: devices (calibration, ingest
#                  set-up), notification settings, the scraping and purchasing
#                  side (scraper configuration and types, product matching,
#                  order attachments) and the import/refresh jobs. The product
#                  catalogue is _READ_WRITE since #581, the suppliers since #767.
#   _ADMIN      -> an admin for every method. The application log only: it
#                  holds request paths, usernames and stack traces from every
#                  session, which is not a brewer's to read, let alone a
#                  viewer's.
# A router moves from _WRITE to _READ_WRITE only after its GET handlers have
# been read: one that writes while answering must not do so for a viewer (see
# auth.may_write). None does today: batch annotations and yeast viability,
# the two that did, are read-only since #672.
# tests/test_authz_viewer_reads.py pins which router has which guard.
#
# All four are no-ops unless settings.AUTH_ENABLED is true (see auth.py), so
# they only tighten the token the enforce_authentication middleware already
# requires. Genuinely public routers carry NO guard and are listed explicitly:
#   - health/version (health.router): load-balancer / monitoring probes.
#   - users.router: each endpoint enforces its own role (require_admin, self-only
#     update, etc.), so a blanket router guard would be redundant/incorrect.
_READ = [Depends(require_active_user)]
_READ_WRITE = [Depends(require_writer_unless_read)]
_WRITE = [Depends(require_writer)]
_ADMIN = [Depends(require_admin_if_auth_enabled)]

# create the router and include all the routers from the endpoints folder

router = APIRouter()
router.include_router(recipes.router, tags=["recipes"], dependencies=_READ_WRITE)
# Make it mine: anyone signed in looks at the plan, a writer saves.
router.include_router(make_it_mine.router, tags=["recipes"], dependencies=_READ_WRITE)
router.include_router(batches.router, tags=["batches"], dependencies=_READ_WRITE)
# The public recipe collection: anyone signed in browses, a writer copies.
router.include_router(
    shared_recipes.router, tags=["shared_recipes"], dependencies=_READ_WRITE
)
router.include_router(hops.router, tags=["hops"], dependencies=_READ_WRITE)
router.include_router(miscs.router, tags=["miscs"], dependencies=_READ_WRITE)
router.include_router(yeasts.router, tags=["yeasts"], dependencies=_READ_WRITE)
router.include_router(fermentables.router, tags=["fermentables"], dependencies=_READ_WRITE)
router.include_router(health.router, tags=["health"])  # public: monitoring probes
router.include_router(logs.router, tags=["logs"], dependencies=_ADMIN)
router.include_router(questions.router, tags=["questions"], dependencies=_WRITE)
router.include_router(
    style_guidelines.router, tags=["style_guidelines"], dependencies=_READ_WRITE
)
router.include_router(styles.router, tags=["styles"], dependencies=_READ)
router.include_router(beer_styles.router, tags=["beer_styles"], dependencies=_READ_WRITE)
router.include_router(references.router, tags=["references"], dependencies=_READ_WRITE)
router.include_router(devices.router, tags=["devices"], dependencies=_WRITE)
# Device ingest: NO guard, by design. See the comment above.
router.include_router(device_ingest.router, tags=["ingest"])
# Re-authentication bounce: NO guard, by design (#433). A top-level navigation
# carries no bearer token, and this route's whole job is to be navigated to so
# Cloudflare Access can show its login page. It reads nothing and answers with a
# path the caller already sent. See api/endpoints/reauth.py.
router.include_router(reauth.router, tags=["auth"])

# Profile routers

router.include_router(mash_profiles.router, tags=["mash_profiles"], dependencies=_READ_WRITE)
router.include_router(
    water_profiles.router, tags=["water_profiles"], dependencies=_READ_WRITE
)
router.include_router(
    equipment_profiles.router, tags=["equipment_profiles"], dependencies=_READ_WRITE
)
router.include_router(
    fermentation_profiles.router, tags=["fermentation_profiles"], dependencies=_READ_WRITE
)
router.include_router(
    fermentation_readings.router, tags=["fermentation"], dependencies=_READ_WRITE
)
# The plan only reads; it sits with the readings it is drawn behind and takes
# the same guard, so a viewer sees both.
router.include_router(
    fermentation_plan.router, tags=["fermentation"], dependencies=_READ_WRITE
)
# The carbonation estimate only reads too, from the same readings: the same
# guard, so a viewer sees the conditioning page whole.
router.include_router(
    carbonation_estimate.router, tags=["fermentation"], dependencies=_READ_WRITE
)
# Notes on the fermentation timeline (0076): the same guard as the readings
# they explain. Reading them writes nothing (#672).
router.include_router(
    batch_annotations.router, tags=["fermentation"], dependencies=_READ_WRITE
)
# The process steps a batch records as done (0100): read by anyone who reads
# the batch, written by a writer. Its GET writes nothing.
router.include_router(batch_steps.router, tags=["batches"], dependencies=_READ_WRITE)
router.include_router(batch_tastings.router, tags=["batches"], dependencies=_READ_WRITE)
# The control-room dashboard reads batches, tasks, readings and stock, which a
# viewer may read (#309), so it takes the same guard. Of the routers that stay
# writer-only it shows only this much: the name, type and last-seen time of a
# hydrometer assigned to an ongoing batch (nothing from its calibration or its
# ingest token), and whether the caller's *own* ntfy is configured and enabled
# (never the server, the topic or anybody else's row).
router.include_router(dashboard.router, tags=["dashboard"], dependencies=_READ_WRITE)
# users.router enforces per-endpoint roles itself (see comment above); no blanket guard.
router.include_router(users.router, tags=["user"])

# Include the script router

router.include_router(
    trigger_beer_styles_processing.router,
    tags=["refresh-beer-styles"],
    dependencies=_WRITE,
)

# Include the HomeAssistant integration router (read-only). Off unless
# HOPPYBREW_HOME_ASSISTANT=true: each route answers 404 while off (checked per
# request in the router itself), and the schema leaves them out.

router.include_router(
    homeassistant.router,
    tags=["homeassistant"],
    dependencies=_READ,
    include_in_schema=settings.HOME_ASSISTANT_ENABLED,
)

# Include the calculators router (compute-only; any active user)

router.include_router(calculators.router, tags=["calculators"], dependencies=_READ)

# The request size caps, so an upload screen can refuse an oversized file
# before sending it (#554). Read-only; any active user.

router.include_router(upload_limits.router, tags=["upload_limits"], dependencies=_READ)

# Exchange rates against EUR, so the browser converts prices without asking a
# third party itself (#639). Read-only; any active user, as the products and
# inventory pages that convert are readable by a viewer.

router.include_router(currency.router, tags=["currency"], dependencies=_READ)

# Include the yeast management router

router.include_router(
    yeast_management.router, tags=["yeast_management"], dependencies=_READ_WRITE
)

# Include the ingredient library router (master catalog)

router.include_router(
    ingredient_library.router, tags=["Ingredient Library"], dependencies=_READ_WRITE
)

# Include the supplier management routers

# The scraper types this server can run (built-in and from plugins) and which
# plugins loaded. Before the suppliers router: its /suppliers/{supplier_id}
# would answer /suppliers/scraper-types with a 422. Writer-only, like the
# scraper configuration.
router.include_router(plugins.router, tags=["suppliers"], dependencies=_WRITE)
# The suppliers are readable by a viewer (#767): name, country, currency,
# website, contact and scrape logs, which the Products page names each
# product's shop with and the supplier page shows. Its GET handlers write
# nothing. Every change, scrape and import is still a writer's.
router.include_router(suppliers.router, tags=["suppliers"], dependencies=_READ_WRITE)
# The public list of shops to add suppliers from: read only.
router.include_router(shop_directory.router, tags=["suppliers"], dependencies=_READ_WRITE)
# A supplier's scraper configuration stays writer-only, reads included: its
# request headers may carry a shop's cookie or API key (#767).
router.include_router(
    supplier_scraper_config.router, tags=["suppliers"], dependencies=_WRITE
)
# The product catalogue is readable by a viewer (#581): names, prices, pack
# sizes and pictures, which the shopping list prices and illustrates its rows
# with. Its GET handlers write nothing.
router.include_router(
    supplier_products.router, tags=["suppliers"], dependencies=_READ_WRITE
)
router.include_router(product_matching.router, tags=["suppliers"], dependencies=_WRITE)

# Include the ingredient substitutes router

router.include_router(
    ingredient_substitutes.router,
    tags=["Ingredient Substitutes"],
    dependencies=_READ_WRITE,
)

# Include the inventory ledger router (transaction-based inventory)

router.include_router(stock_ledger.router, tags=["Inventory"], dependencies=_READ_WRITE)

# Include the recipe attachments router

router.include_router(
    recipe_attachments.router, tags=["Recipe Attachments"], dependencies=_READ_WRITE
)
router.include_router(
    order_attachments.router, tags=["Order Attachments"], dependencies=_WRITE
)
router.include_router(batch_tasks.router, tags=["Batch Tasks"], dependencies=_READ_WRITE)
# The install's unit/currency preferences: any active user reads them, only a
# writer changes them (#568). Install-wide, not per user, so a viewer's own
# choice stays in their browser (useUserPreferences) instead of being sent.
router.include_router(
    app_settings.router, tags=["Settings"], dependencies=_READ_WRITE
)
router.include_router(
    notifications.router, tags=["Notifications"], dependencies=_WRITE
)
router.include_router(
    batch_schedule.router, tags=["Batch Schedule"], dependencies=_READ_WRITE
)
router.include_router(brewfather_import.router, tags=["imports"], dependencies=_WRITE)
# The video library (#560). Browsing and the caller's *own* watch state
# (progress, favourites, notes) are for any active user, viewers included:
# nothing there changes what anybody else sees. The API key, the channels and
# "Sync now" are an admin's.
router.include_router(video_library.router, tags=["Video Library"], dependencies=_READ)
router.include_router(
    video_library_admin.router, tags=["Video Library"], dependencies=_ADMIN
)
# The AI chat. Asking is for every signed-in user, viewers included: a chat
# changes nothing but the caller's own chats, as with the video library's notes.
# Accepting a proposal saves a recipe, so that route asks for a writer itself.
# Which provider, whose key and what it may cost is an admin's.
router.include_router(ai_chat.router, tags=["AI chat"], dependencies=_READ)
# The Tasting Journal: every row is the caller's own, so a viewer keeps one too.
router.include_router(journal.router, tags=["Tasting Journal"], dependencies=_READ)
router.include_router(ai_admin.router, tags=["AI chat"], dependencies=_ADMIN)
