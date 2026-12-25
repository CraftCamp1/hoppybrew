"""A viewer may read the brewing data and change none of it (#309).

``require_writer`` used to sit on whole routers, so the default role -- viewer
-- got 403 on every recipe, batch and inventory *read*. Those routers now carry
``require_writer_unless_read``: GET/HEAD/OPTIONS need an active user, every
other method needs a writer, as before.

What is proved here:

- **which router has which guard**, by name, so moving one (or adding a router
  with no decision made) fails a test instead of passing review unnoticed;
- **every route** of the readable routers, not a sample: a viewer gets past
  the guard on each GET, is refused (403) on each write, and nobody gets
  anywhere without a token (401);
- **a viewer reads the install's unit preferences** (``/settings``, #568) but
  cannot change them;
- **the routers that stay writer-only are unchanged**: a viewer is refused on
  every route in them, reads included, and so is an anonymous caller;
- **a GET writes nothing**, for a viewer or a brewer: no request in the sweep
  flushes a row. The two handlers that used to write while answering a GET
  (the lazy notes on the fermentation timeline, the stored yeast viability)
  no longer do, for anyone (#672);
- a brewer and an admin still read and write.

The guards are no-ops unless ``AUTH_ENABLED`` is true, which the suite turns
off; ``world`` seeds a batch with auth off and then turns it on.
"""

import re
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from fastapi.routing import APIRoute
from sqlalchemy import event
from sqlalchemy.orm import Session

import config
import Database.Models as models
from api.router import router as api_router
from auth import (
    SAFE_METHODS,
    get_password_hash,
    may_write,
    require_active_user,
    require_admin_if_auth_enabled,
    require_writer,
    require_writer_unless_read,
)
from Database.Models.app_settings import AppSettings
from Database.Models.stock_ledger import WantedItem
from Database.Models.users import Users, UserRole
from tests.test_endpoints.test_fermentation_plan_api import create_batch

PASSWORD = "pw12345678"
PITCH = datetime(2026, 12, 7, 17, 45, 0, tzinfo=timezone.utc)

# ---------------------------------------------------------------------------
# Which router has which guard. Named by endpoint module.
# ---------------------------------------------------------------------------

# Any active user reads; only a writer changes.
READABLE_BY_A_VIEWER = {
    "recipes",
    "make_it_mine",
    "batches",
    "hops",
    "miscs",
    "yeasts",
    "fermentables",
    "style_guidelines",
    "beer_styles",
    "references",
    "mash_profiles",
    "water_profiles",
    "equipment_profiles",
    "fermentation_profiles",
    "fermentation_readings",
    "fermentation_plan",
    "carbonation_estimate",
    "batch_annotations",
    # The process steps a batch has recorded (0100): read with the batch.
    "batch_steps",
    # A batch's dated tastings (0105): read with the batch.
    "batch_tastings",
    "dashboard",
    "yeast_management",
    "ingredient_library",
    "ingredient_substitutes",
    "stock_ledger",
    "recipe_attachments",
    "batch_tasks",
    "batch_schedule",
    # The install's unit preferences (#568): a viewer reads them so their
    # pages start from the install's units; only a writer changes them.
    "app_settings",
    # The product catalogue (#581): the shopping list prices its rows from it.
    "supplier_products",
    # The suppliers (#767): the Products page names each product's shop, and
    # the supplier page shows the shop and its scrapes.
    "suppliers",
    # The Shared Recipes page: a viewer browses; copying and sharing are
    # POSTs, a writer's.
    "shared_recipes",
    "shop_directory",
}

# A writer for every method, reads included. Exactly as before #309.
WRITER_ONLY = {
    "devices",
    "notifications",
    # A supplier's scraper configuration (#767): its request headers may
    # carry a shop's cookie or API key, so not even a viewer's to read.
    "supplier_scraper_config",
    # The scraper types (built-in and from plugins) and the plugin list.
    "plugins",
    "product_matching",
    "order_attachments",
    "brewfather_import",
    "trigger_beer_styles_processing",
    "questions",
}

# Any active user, every method (read/compute-only routers). As before #309.
# The video library (#560) is here too: its only writes are the caller's own
# watch state (progress, favourites, notes), which a viewer keeps as well.
ANY_ACTIVE_USER = {
    "styles",
    "homeassistant",
    "calculators",
    "video_library",
    "upload_limits",
    # Exchange rates for showing a price in another currency (#639).
    "currency",
    # The AI chat: a viewer asks and reads their own chats. Its one route that
    # changes a recipe, accepting a proposal, asks for a writer itself.
    "ai_chat",
    # The Tasting Journal: only the caller's own entries and photos.
    "journal",
}

# An admin for every method: the application log, which any signed-in user
# could read until it moved here (see tests/test_endpoints/test_logs.py).
# And the video library's API key, channels and "Sync now" (#560), and the AI
# chat's provider, key and limit.
ADMIN_ONLY = {"logs", "video_library_admin", "ai_admin"}

# No router guard: public probes, or each endpoint checks for itself (users).
NO_ROUTER_GUARD = {"health", "users", "device_ingest", "reauth"}

GUARDS = {
    require_writer_unless_read: "read_write",
    require_writer: "write",
    require_active_user: "read",
    require_admin_if_auth_enabled: "admin",
}


def _module(route) -> str:
    return route.endpoint.__module__.rsplit(".", 1)[-1]


def _router_guard(route) -> str:
    """The guard ``api/router.py`` attached to this route's router."""
    found = [
        GUARDS[d.dependency] for d in route.dependencies if d.dependency in GUARDS
    ]
    assert len(found) <= 1, f"{route.path}: more than one router guard: {found}"
    return found[0] if found else "none"


API_ROUTES = [r for r in api_router.routes if isinstance(r, APIRoute)]


def _routes(modules, safe=None):
    """(method, path template) for every route of ``modules``.

    ``safe=True`` keeps only GET/HEAD/OPTIONS, ``safe=False`` only the rest.
    """
    out = []
    for route in API_ROUTES:
        if _module(route) not in modules:
            continue
        for method in sorted(route.methods):
            if safe is None or (method in SAFE_METHODS) == safe:
                out.append((method, route.path))
    return out


def test_every_router_has_the_guard_it_is_listed_with():
    by_guard = {
        "read_write": set(),
        "write": set(),
        "read": set(),
        "admin": set(),
        "none": set(),
    }
    for route in API_ROUTES:
        by_guard[_router_guard(route)].add(_module(route))

    assert by_guard["read_write"] == READABLE_BY_A_VIEWER
    assert by_guard["write"] == WRITER_ONLY
    assert by_guard["read"] == ANY_ACTIVE_USER
    assert by_guard["admin"] == ADMIN_ONLY
    assert by_guard["none"] == NO_ROUTER_GUARD
    # A router is in exactly one list: one guard for all of its routes.
    listed = [
        READABLE_BY_A_VIEWER,
        WRITER_ONLY,
        ANY_ACTIVE_USER,
        ADMIN_ONLY,
        NO_ROUTER_GUARD,
    ]
    assert sum(len(names) for names in listed) == len(set().union(*listed))


def test_the_sweeps_below_have_something_to_sweep():
    """An empty parametrisation passes silently; these must not be empty."""
    assert len(_routes(READABLE_BY_A_VIEWER, safe=True)) > 80
    assert len(_routes(READABLE_BY_A_VIEWER, safe=False)) > 100
    # 37 since the suppliers became readable (#767); the floor only has to
    # catch an emptied list.
    assert len(_routes(WRITER_ONLY)) > 30


# ---------------------------------------------------------------------------
# A seeded install with one account per role, auth on
# ---------------------------------------------------------------------------


def _user(db_session, username, role, is_active=True):
    db_session.add(
        Users(
            username=username,
            email=f"{username}@example.com",
            hashed_password=get_password_hash(PASSWORD),
            role=role,
            is_active=is_active,
        )
    )
    db_session.commit()


def _headers(client, username):
    resp = client.post("/auth/token", data={"username": username, "password": PASSWORD})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


@pytest.fixture
def world(client, db_session, monkeypatch):
    """A recipe, a pitched batch and a yeast in stock; then auth goes on."""
    batch = create_batch(client, db_session, name="Viewer Recipe")
    resp = client.put(
        f"/batches/{batch['id']}", json={"fermentation_started_at": PITCH.isoformat()}
    )
    assert resp.status_code == 200, resp.text

    yeast = models.InventoryYeast(
        name="US-05",
        form="Dry",
        manufacture_date=datetime(2026, 6, 1),
        current_viability=96.0,
    )
    db_session.add(yeast)
    db_session.commit()

    _user(db_session, "vera_viewer", UserRole.viewer)
    _user(db_session, "bo_brewer", UserRole.brewer)
    _user(db_session, "ada_admin", UserRole.admin)
    # Signing in may write (last login); do it before anything counts writes.
    headers = {
        "viewer": _headers(client, "vera_viewer"),
        "brewer": _headers(client, "bo_brewer"),
        "admin": _headers(client, "ada_admin"),
    }

    monkeypatch.setattr(config.settings, "AUTH_ENABLED", True)
    return SimpleNamespace(
        client=client,
        headers=headers,
        batch_id=batch["id"],
        recipe_id=batch["recipe_id"],
        yeast_id=yeast.id,
    )


def _fill(path, world) -> str:
    """A concrete URL for a path template: the seeded ids, else 1."""
    known = {
        "batch_id": world.batch_id,
        "recipe_id": world.recipe_id,
        "inventory_id": world.yeast_id,
        "yeast_id": world.yeast_id,
    }
    return re.sub(
        r"\{(\w+)(?::\w+)?\}", lambda m: str(known.get(m.group(1), 1)), path
    )


def _sweep(world, routes, headers=None):
    """Status code of every route, called with no body."""
    return {
        f"{method} {path}": world.client.request(
            method, _fill(path, world), headers=headers
        ).status_code
        for method, path in routes
    }


# ---------------------------------------------------------------------------
# The readable routers: every route
# ---------------------------------------------------------------------------


def test_a_viewer_gets_past_the_guard_on_every_read(world):
    """Not one GET of a readable router answers a viewer 401 or 403.

    404 and 422 are fine (ids that do not exist, a required query parameter
    left out): they come from the handler, which is past the guard.
    """
    statuses = _sweep(
        world, _routes(READABLE_BY_A_VIEWER, safe=True), world.headers["viewer"]
    )
    refused = {route: s for route, s in statuses.items() if s in (401, 403)}
    assert refused == {}
    assert {r: s for r, s in statuses.items() if s >= 500} == {}
    # And it is not all 404s: the lists and the seeded batch really answer.
    assert sum(1 for s in statuses.values() if s == 200) > 50


@pytest.mark.parametrize(
    "path",
    [
        "/recipes",
        "/recipes/{recipe_id}",
        "/batches",
        "/batches/{batch_id}",
        "/batches/{batch_id}/fermentation/readings",
        "/batches/{batch_id}/fermentation/chart-data",
        "/batches/{batch_id}/fermentation/plan",
        "/batches/{batch_id}/conditioning/carbonation",
        "/batches/{batch_id}/annotations",
        "/batches/{batch_id}/steps",
        "/batches/{batch_id}/tastings",
        "/batches/{batch_id}/tasks",
        "/inventory/hops",
        "/inventory/fermentables",
        "/inventory/yeasts",
        "/inventory/miscs",
        "/inventory/items",
        "/inventory/transactions",
        "/beer-styles",
        "/mash",
        "/water-profiles",
        "/equipment-profiles",
        "/fermentation-profiles",
        "/yeast-strains",
        "/library/hops",
        "/dashboard/summary",
        "/inventory/wanted",
        "/supplier-products",
        "/supplier-products/grouped",
    ],
)
def test_a_viewer_reads_the_core_pages(world, path):
    """The acceptance criterion by name: recipes, batches, inventory -- 200."""
    resp = world.client.get(_fill(path, world), headers=world.headers["viewer"])
    assert resp.status_code == 200, resp.text


def test_a_viewer_reads_one_shopping_list_item_whatever_its_status(world, db_session):
    """#607: the item page asks for its row by id, as a viewer may the list.

    A received row is not on the default list, so the page behind it must be
    able to read it on its own -- and still not change it.
    """
    row = WantedItem(
        custom_name="Gypsum", category="misc", quantity=1, status="received",
        received_quantity=500,
    )
    db_session.add(row)
    db_session.commit()
    viewer = world.headers["viewer"]

    resp = world.client.get(f"/inventory/wanted/{row.id}", headers=viewer)

    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "received"
    assert world.client.get(f"/inventory/wanted/{row.id}").status_code == 401
    refused = world.client.put(
        f"/inventory/wanted/{row.id}", json={"quantity": 2}, headers=viewer
    )
    assert refused.status_code == 403, refused.text


def test_a_viewer_is_refused_on_every_write(world):
    """POST, PUT, PATCH and DELETE on a readable router: 403, each of them."""
    statuses = _sweep(
        world, _routes(READABLE_BY_A_VIEWER, safe=False), world.headers["viewer"]
    )
    assert {route: s for route, s in statuses.items() if s != 403} == {}


def test_a_refused_write_changed_nothing(world, db_session):
    """Not just the status: the recipe and the batch are still there."""
    for method, path in (
        ("DELETE", f"/batches/{world.batch_id}"),
        ("DELETE", f"/recipes/{world.recipe_id}"),
    ):
        resp = world.client.request(method, path, headers=world.headers["viewer"])
        assert resp.status_code == 403, resp.text
    resp = world.client.put(
        f"/recipes/{world.recipe_id}",
        json={"name": "Renamed by a viewer"},
        headers=world.headers["viewer"],
    )
    assert resp.status_code == 403, resp.text
    resp = world.client.post(
        "/inventory/hops",
        json={"name": "Viewer's hop", "alpha": 5.0, "amount": 1.0},
        headers=world.headers["viewer"],
    )
    assert resp.status_code == 403, resp.text

    assert db_session.get(models.Batches, world.batch_id) is not None
    recipe = db_session.get(models.Recipes, world.recipe_id)
    assert recipe is not None and recipe.name != "Renamed by a viewer"
    assert db_session.query(models.InventoryHop).count() == 0


def test_without_a_token_every_route_is_still_a_401(world):
    """Reads and writes alike, on every router that carries a guard."""
    guarded = READABLE_BY_A_VIEWER | WRITER_ONLY | ANY_ACTIVE_USER | ADMIN_ONLY
    statuses = _sweep(world, _routes(guarded))
    assert {route: s for route, s in statuses.items() if s != 401} == {}


def test_a_token_for_nobody_is_still_a_401_on_a_read(world, db_session):
    """The read half of the guard is ``require_active_user``, all of it."""
    resp = world.client.get("/recipes", headers={"Authorization": "Bearer nonsense"})
    assert resp.status_code == 401

    viewer = db_session.query(Users).filter(Users.username == "vera_viewer").one()
    viewer.is_active = False
    db_session.commit()
    resp = world.client.get("/recipes", headers=world.headers["viewer"])
    assert resp.status_code == 403
    assert resp.json()["detail"] == "Inactive user"


# ---------------------------------------------------------------------------
# The routers that stay writer-only, and the ones that guard themselves
# ---------------------------------------------------------------------------


def test_a_viewer_is_refused_on_every_route_of_the_writer_only_routers(world):
    """Devices, notifications, scraper set-up, imports: reads included."""
    statuses = _sweep(world, _routes(WRITER_ONLY), world.headers["viewer"])
    assert {route: s for route, s in statuses.items() if s != 403} == {}


@pytest.mark.parametrize(
    "path",
    [
        "/devices",
        "/devices/1",
        "/devices/1/calibration",
        "/notifications/settings",
        "/suppliers/1/scraper-config",
        "/suppliers/scraper-types",
        "/inventory/orders/ORDER-1/attachments",
        "/refresh-beer-styles/status",
        # users.router guards each endpoint itself: the list and the role
        # probes are admin/brewer only, and another user's row is not a
        # viewer's to read.
        "/users",
        "/admin/test",
        "/brewer/test",
    ],
)
def test_the_sensitive_reads_are_as_closed_as_they_were(world, path):
    """By name, so the list is readable: a viewer 403, nobody 401."""
    assert world.client.get(path, headers=world.headers["viewer"]).status_code == 403
    assert world.client.get(path).status_code == 401


def test_a_viewer_reads_their_own_account_and_nobody_elses(world, db_session):
    me = world.client.get("/auth/me", headers=world.headers["viewer"])
    assert me.status_code == 200 and me.json()["role"] == "viewer"

    brewer = db_session.query(Users).filter(Users.username == "bo_brewer").one()
    other = world.client.get(f"/users/{brewer.id}", headers=world.headers["viewer"])
    assert other.status_code == 403


def test_a_viewer_reads_the_catalogue_and_the_suppliers(world, db_session):
    """#581: the shopping list prices a viewer's rows from the catalogue.

    The products (names, prices, pack sizes, pictures) are readable, and since
    #767 so are the suppliers themselves: the Products page named every
    product's shop "Unknown" for a viewer, whose ``GET /suppliers`` was a 403.
    A supplier's scraper configuration is not readable, and the catalogue and
    the suppliers are still a writer's to change.
    """
    from Database.Models.Suppliers.supplier import ScrapingSupplier, SupplierProduct

    shop = ScrapingSupplier(
        name="Hop Shop", website_url="https://hops.example", country_code="SK",
        currency="EUR", contact_email="owner@hops.example",
    )
    db_session.add(shop)
    db_session.commit()
    product = SupplierProduct(
        supplier_id=shop.id, product_url="https://hops.example/cascade",
        name="Cascade 100g", price=9.90, package_size="100g", package_unit="g",
        product_data={},
    )
    db_session.add(product)
    db_session.commit()
    viewer = world.headers["viewer"]

    listed = world.client.get("/supplier-products", headers=viewer)
    assert listed.status_code == 200, listed.text
    assert [(p["name"], float(p["price"])) for p in listed.json()["products"]] == [
        ("Cascade 100g", 9.90)
    ]
    one = world.client.get(f"/supplier-products/{product.id}", headers=viewer)
    assert one.status_code == 200 and one.json()["package_size"] == "100g"

    shops = world.client.get("/suppliers", headers=viewer)
    assert shops.status_code == 200, shops.text
    assert [(s["id"], s["name"]) for s in shops.json()["suppliers"]] == [(shop.id, "Hop Shop")]
    one_shop = world.client.get(f"/suppliers/{shop.id}", headers=viewer)
    assert one_shop.status_code == 200 and one_shop.json()["country_code"] == "SK"
    logs = world.client.get(f"/suppliers/{shop.id}/logs", headers=viewer)
    assert logs.status_code == 200 and logs.json() == []
    config_read = world.client.get(f"/suppliers/{shop.id}/scraper-config", headers=viewer)
    assert config_read.status_code == 403

    renamed = world.client.put(
        f"/suppliers/{shop.id}", json={"name": "Renamed by a viewer"}, headers=viewer
    )
    assert renamed.status_code == 403
    assert world.client.delete(f"/suppliers/{shop.id}", headers=viewer).status_code == 403
    assert world.client.post(f"/suppliers/{shop.id}/scrape", headers=viewer).status_code == 403
    db_session.refresh(shop)
    assert shop.name == "Hop Shop"

    changed = world.client.put(
        f"/supplier-products/{product.id}", json={"price": 1.0}, headers=viewer
    )
    assert changed.status_code == 403
    db_session.refresh(product)
    assert float(product.price) == 9.90


# ---------------------------------------------------------------------------
# The install's preferences: a viewer reads them, only a writer changes them
# ---------------------------------------------------------------------------


def test_a_viewer_reads_the_install_preferences_and_cannot_change_them(
    world, db_session
):
    """#568: GET /settings is 200 for a viewer, PUT is 403 and changes nothing."""
    prefs = {"unitSystem": "metric", "currency": "DKK", "gravityUnit": "plato"}
    put = world.client.put("/settings", json=prefs, headers=world.headers["brewer"])
    assert put.status_code == 200, put.text

    seen = world.client.get("/settings", headers=world.headers["viewer"])
    assert seen.status_code == 200, seen.text
    assert seen.json() == prefs

    refused = world.client.put(
        "/settings",
        json={"unitSystem": "imperial", "currency": "GBP"},
        headers=world.headers["viewer"],
    )
    assert refused.status_code == 403
    db_session.expire_all()
    assert db_session.get(AppSettings, 1).preferences == prefs
    assert world.client.get("/settings").status_code == 401


def test_a_viewer_reading_preferences_never_set_creates_no_row(
    world, db_session, flushed
):
    """GET /settings used to create the singleton row; now only a PUT does."""
    resp = world.client.get("/settings", headers=world.headers["viewer"])
    assert resp.status_code == 200 and resp.json() == {}
    assert flushed == []
    assert db_session.get(AppSettings, 1) is None


# ---------------------------------------------------------------------------
# A viewer's GET writes nothing
# ---------------------------------------------------------------------------


@pytest.fixture
def flushed():
    """Every row any session inserts, changes or deletes while this is on."""
    seen = []

    def record(session, _context, _instances=None):
        for row in list(session.new) + list(session.deleted):
            seen.append(type(row).__name__)
        for row in session.dirty:
            if session.is_modified(row):
                seen.append(type(row).__name__)

    event.listen(Session, "before_flush", record)
    yield seen
    event.remove(Session, "before_flush", record)


def test_no_read_by_a_viewer_writes_a_row(world, flushed):
    """The whole read sweep, with the ORM watched: nothing is flushed.

    The seeded batch has a pitch time and the seeded yeast a stored
    viability, so the two handlers that wrote on a GET before #672 would have
    something to write here.
    """
    statuses = _sweep(
        world, _routes(READABLE_BY_A_VIEWER, safe=True), world.headers["viewer"]
    )
    assert statuses["GET /batches/{batch_id}/annotations"] == 200
    assert statuses["GET /inventory/yeasts/{yeast_id}/viability"] == 200
    assert flushed == []


def test_no_read_by_a_brewer_writes_a_row_either(world, flushed):
    """#672: the same sweep as a brewer. A GET is read-only for everyone, so a
    link another site navigates to (the session cookie is ``SameSite=Lax``,
    #671) cannot make HoppyBrew write anything."""
    statuses = _sweep(
        world, _routes(READABLE_BY_A_VIEWER, safe=True), world.headers["brewer"]
    )
    assert statuses["GET /batches/{batch_id}/annotations"] == 200
    assert statuses["GET /inventory/yeasts/{yeast_id}/viability"] == 200
    assert flushed == []


def test_the_listener_does_see_a_brewers_write(world, flushed):
    """The control for the two tests above: a real write is flushed."""
    resp = world.client.post(
        f"/batches/{world.batch_id}/annotations",
        json={"starts_at": PITCH.isoformat(), "title": "Heat belt on"},
        headers=world.headers["brewer"],
    )
    assert resp.status_code == 201, resp.text
    assert "BatchAnnotation" in flushed


def test_a_viewer_and_a_brewer_read_the_same_notes(world, db_session):
    """The pitch note was written by the PUT that set the pitch time (#672),
    so a viewer sees it without a brewer having opened the batch first."""
    url = f"/batches/{world.batch_id}/annotations"
    count = db_session.query(models.BatchAnnotation).count()

    seen = world.client.get(url, headers=world.headers["viewer"]).json()
    assert [n["system_key"] for n in seen] == ["pitch"]

    as_brewer = world.client.get(url, headers=world.headers["brewer"]).json()
    assert [n["id"] for n in as_brewer] == [n["id"] for n in seen]
    assert db_session.query(models.BatchAnnotation).count() == count


def test_the_viability_is_answered_and_the_row_is_left_alone(world, db_session):
    url = f"/inventory/yeasts/{world.yeast_id}/viability"

    as_viewer = world.client.get(url, headers=world.headers["viewer"])
    assert as_viewer.status_code == 200, as_viewer.text
    as_brewer = world.client.get(url, headers=world.headers["brewer"])
    assert as_brewer.json() == as_viewer.json()
    # Asking again gives the same answer: the stored figure it starts from is
    # not replaced by the decayed one (which used to compound on every read).
    again = world.client.get(url, headers=world.headers["brewer"])
    assert again.json() == as_brewer.json()

    yeast = db_session.get(models.InventoryYeast, world.yeast_id)
    db_session.refresh(yeast)
    assert yeast.last_viability_check is None
    assert yeast.current_viability == 96.0


# ---------------------------------------------------------------------------
# Writers still write
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("role", ["brewer", "admin"])
def test_a_writer_still_reads_and_writes(world, role):
    headers = world.headers[role]
    assert world.client.get("/recipes", headers=headers).status_code == 200
    assert world.client.get("/devices", headers=headers).status_code == 200
    assert world.client.get("/settings", headers=headers).status_code == 200

    created = world.client.post(
        "/recipes",
        json={
            "name": f"{role}'s recipe",
            "version": 1,
            "type": "Ale",
            "brewer": role,
            "batch_size": 20.0,
            "boil_size": 25.0,
            "boil_time": 60,
        },
        headers=headers,
    )
    assert created.status_code == 201, created.text
    recipe_id = created.json()["id"]

    renamed = world.client.put(
        f"/recipes/{recipe_id}", json={"name": "Renamed"}, headers=headers
    )
    assert renamed.status_code == 200, renamed.text
    deleted = world.client.delete(f"/recipes/{recipe_id}", headers=headers)
    assert deleted.status_code == 204, deleted.text
    assert world.client.get(f"/recipes/{recipe_id}", headers=headers).status_code == 404


# ---------------------------------------------------------------------------
# The helper the handlers ask
# ---------------------------------------------------------------------------


def test_may_write():
    assert may_write(None) is True  # auth off: the guards returned no user
    assert may_write(SimpleNamespace(role=UserRole.admin)) is True
    assert may_write(SimpleNamespace(role=UserRole.brewer)) is True
    assert may_write(SimpleNamespace(role="brewer")) is True
    assert may_write(SimpleNamespace(role=UserRole.viewer)) is False
    assert may_write(SimpleNamespace(role="viewer")) is False
    assert may_write(SimpleNamespace(role="something new")) is False


def test_with_auth_off_the_notes_are_there(client, db_session):
    """An install without auth: the PUT that set the pitch time wrote the note."""
    assert config.settings.AUTH_ENABLED is False
    batch = create_batch(client, db_session, name="Auth Off Recipe")
    client.put(
        f"/batches/{batch['id']}", json={"fermentation_started_at": PITCH.isoformat()}
    )
    notes = client.get(f"/batches/{batch['id']}/annotations").json()
    assert [n["system_key"] for n in notes] == ["pitch"]
